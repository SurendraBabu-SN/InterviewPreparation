using System.Text;
using System.Text.Json;
using Microsoft.Extensions.Hosting;
using Microsoft.Extensions.Logging;
using Microsoft.Extensions.Options;
using RabbitMQ.Client;
using RabbitMQ.Client.Events;

namespace WebAPIPreparation.Messaging;

// Declares this service's topology, then consumes. Declarations are idempotent, so services
// can start in any order.
//
// STAGES 4 AND 5. Each service now owns THREE queues, not one:
//
//   <queue>          the main queue. Dead-letters to orders.dlx when a handler rejects.
//   <queue>.retry    a queue with a TTL and NO CONSUMER. It is a timer. When the TTL
//                    expires the broker dead-letters the message again, this time straight
//                    back to the main queue, and the handler gets another go.
//   <queue>.parked   poison. Messages that used up every attempt, kept for a human.
//
// The retry queue sends the message back to the MAIN QUEUE via the default exchange, not
// back to orders.events. That matters: order.paid is bound to two queues, so republishing
// to the exchange would redeliver it to Ordering as well - a retry for one consumer must
// not become a duplicate for every other consumer.
public abstract class EventConsumerBase(
    RabbitMqConnection connection,
    IOptions<RabbitMqOptions> options,
    ProcessedMessages processed,
    ILogger logger) : BackgroundService
{
    private readonly RabbitMqOptions settings = options.Value;

    protected abstract string QueueName { get; }
    protected abstract string[] BindingKeys { get; }

    private string RetryQueueName => $"{QueueName}.retry";
    private string ParkedQueueName => $"{QueueName}.parked";

    // The key the main queue dead-letters under. Per-queue, so each service gets its own
    // retry lane on the shared DLX instead of picking up another service's failures.
    private string RetryKey => $"retry.{QueueName}";

    // Return true to ACK. Return false to reject for a DELAYED retry via the dead-letter
    // exchange. Throwing does the same, and logs the exception.
    protected abstract Task<bool> HandleAsync(string routingKey, string payload, CancellationToken cancellationToken);

    protected static T Read<T>(string payload) =>
        JsonSerializer.Deserialize<T>(payload) ?? throw new InvalidOperationException($"Could not read {typeof(T).Name}.");

    protected override async Task ExecuteAsync(CancellationToken stoppingToken)
    {
        while (!stoppingToken.IsCancellationRequested)
        {
            try
            {
                var current = await connection.GetAsync(stoppingToken);
                await using var channel = await current.CreateChannelAsync(cancellationToken: stoppingToken);

                await DeclareTopologyAsync(channel, stoppingToken);
                await channel.BasicQosAsync(0, settings.Prefetch, global: false, cancellationToken: stoppingToken);

                var consumer = new AsyncEventingBasicConsumer(channel);
                consumer.ReceivedAsync += async (_, args) => await DispatchAsync(channel, args, stoppingToken);
                await channel.BasicConsumeAsync(QueueName, autoAck: false, consumer, stoppingToken);

                logger.LogInformation("Consuming {Queue} <- [{Keys}] on {Exchange} (retry {Delay}ms, max {Max} attempts)",
                    QueueName, string.Join(", ", BindingKeys), settings.Exchange, settings.RetryDelayMs, settings.MaxAttempts);
                await Task.Delay(Timeout.Infinite, stoppingToken);
            }
            catch (OperationCanceledException) when (stoppingToken.IsCancellationRequested) { }
            catch (Exception exception)
            {
                // One line, not a stack trace: four services retrying every 3s would otherwise
                // bury the message flow you are here to watch. Full detail at Debug level.
                logger.LogWarning("RabbitMQ unavailable for {Queue} ({Reason}); retrying in 3s",
                    QueueName, exception.GetBaseException().Message);
                logger.LogDebug(exception, "Connection attempt for {Queue} failed", QueueName);
                await Task.Delay(TimeSpan.FromSeconds(3), stoppingToken);
            }
        }
    }

    private async Task DeclareTopologyAsync(IChannel channel, CancellationToken cancellationToken)
    {
        await channel.ExchangeDeclareAsync(settings.Exchange, ExchangeType.Topic, durable: true,
            autoDelete: false, cancellationToken: cancellationToken);

        // Direct, not topic: dead-lettered messages are routed by an exact per-queue key,
        // so nothing depends on the original routing key surviving the trip.
        await channel.ExchangeDeclareAsync(settings.DeadLetterExchange, ExchangeType.Direct, durable: true,
            autoDelete: false, cancellationToken: cancellationToken);

        // Rejected messages leave here and arrive at orders.dlx under RetryKey.
        await channel.QueueDeclareAsync(QueueName, durable: true, exclusive: false, autoDelete: false,
            arguments: new Dictionary<string, object?>
            {
                ["x-dead-letter-exchange"] = settings.DeadLetterExchange,
                ["x-dead-letter-routing-key"] = RetryKey
            },
            cancellationToken: cancellationToken);

        foreach (var key in BindingKeys)
            await channel.QueueBindAsync(QueueName, settings.Exchange, key, cancellationToken: cancellationToken);

        // The timer. Nothing consumes this queue; the TTL is the only thing that happens to
        // a message here. On expiry it dead-letters to "" (the default exchange) with the
        // main queue's name as the key, which delivers it straight back for another attempt.
        await channel.QueueDeclareAsync(RetryQueueName, durable: true, exclusive: false, autoDelete: false,
            arguments: new Dictionary<string, object?>
            {
                ["x-message-ttl"] = settings.RetryDelayMs,
                ["x-dead-letter-exchange"] = string.Empty,
                ["x-dead-letter-routing-key"] = QueueName
            },
            cancellationToken: cancellationToken);

        await channel.QueueBindAsync(RetryQueueName, settings.DeadLetterExchange, RetryKey,
            cancellationToken: cancellationToken);

        // No TTL and no dead-letter target: whatever lands here stays until a human looks.
        await channel.QueueDeclareAsync(ParkedQueueName, durable: true, exclusive: false, autoDelete: false,
            cancellationToken: cancellationToken);
    }

    private async Task DispatchAsync(IChannel channel, BasicDeliverEventArgs args, CancellationToken cancellationToken)
    {
        var payload = Encoding.UTF8.GetString(args.Body.Span);
        var messageId = args.BasicProperties.MessageId;
        var attempt = AttemptNumber(args.BasicProperties.Headers);

        // Dead-lettering REWRITES the routing key. A message coming back from the retry queue
        // arrives keyed "payments.order-created" rather than "order.created", because that is
        // how the retry queue addressed it. Consumers that switch on the routing key - see
        // OrderStatusConsumer - would fall through to their default branch on every retry and
        // silently do nothing. The broker keeps the original in x-death, so recover it.
        var routingKey = OriginalRoutingKey(args);

        // STAGE 5. Checked before the handler runs, and recorded only after it succeeds - so
        // a message going round the retry loop is not mistaken for a duplicate.
        // AFTER
        var dedupKey = $"{QueueName}:{messageId}";          // NEW line: queue name + message id

        if (processed.AlreadyHandled(dedupKey))             // CHANGED: messageId -> dedupKey
        {
            logger.LogInformation("DUPLICATE {RoutingKey} id={MessageId} already handled; ACK without re-doing the work",
                args.RoutingKey, messageId);               // unchanged: log the real message id
            await channel.BasicAckAsync(args.DeliveryTag, multiple: false, cancellationToken);
            return;
        }

        // STAGE 4. x-death is maintained by the broker, so this count survives consumer
        // restarts and is shared by every competing consumer on the queue.
        if (attempt > settings.MaxAttempts)
        {
            await ParkAsync(channel, args, routingKey, $"gave up after {attempt - 1} attempts", cancellationToken);
            return;
        }

        try
        {
            if (await HandleAsync(routingKey, payload, cancellationToken))
            {
                processed.MarkHandled(dedupKey);
                await channel.BasicAckAsync(args.DeliveryTag, multiple: false, cancellationToken);
                return;
            }

            logger.LogWarning("REJECT {RoutingKey} attempt {Attempt}/{Max}; retrying in {Delay}ms",
                routingKey, attempt, settings.MaxAttempts, settings.RetryDelayMs);
        }
        catch (Exception exception)
        {
            logger.LogError(exception, "Handler threw on {RoutingKey} attempt {Attempt}/{Max}; retrying in {Delay}ms",
                routingKey, attempt, settings.MaxAttempts, settings.RetryDelayMs);
        }

        // requeue: false is what sends it to the dead-letter exchange. requeue: true would
        // put it straight back at the head of this queue and redeliver it immediately - a
        // hot loop against a dependency that is still down.
        await channel.BasicNackAsync(args.DeliveryTag, multiple: false, requeue: false, cancellationToken);
    }

    private async Task ParkAsync(IChannel channel, BasicDeliverEventArgs args, string routingKey, string reason,
        CancellationToken cancellationToken)
    {
        logger.LogError("POISON {RoutingKey} id={MessageId}: {Reason}. Parked in {Parked}.",
            routingKey, args.BasicProperties.MessageId, reason, ParkedQueueName);

        var properties = new BasicProperties
        {
            Persistent = true,
            MessageId = args.BasicProperties.MessageId,
            ContentType = args.BasicProperties.ContentType,
            Headers = new Dictionary<string, object?>
            {
                // The key the message was published with, not the one it arrived under.
                ["x-original-routing-key"] = routingKey,
                ["x-parked-reason"] = reason,
                ["x-parked-at"] = DateTime.UtcNow.ToString("O")
            }
        };

        // Published to the default exchange with the queue name as the key - the one case
        // where addressing a queue directly is right, because there is nothing to route.
        await channel.BasicPublishAsync(string.Empty, ParkedQueueName, mandatory: true,
            basicProperties: properties, body: args.Body, cancellationToken: cancellationToken);

        // ACK the original: it has been moved, so this delivery really is finished.
        await channel.BasicAckAsync(args.DeliveryTag, multiple: false, cancellationToken);
    }

    // x-death is a list, one entry per queue the message has been dead-lettered from, each
    // carrying a "count". Take the highest: that is how many times this has already failed.
    private static int AttemptNumber(IDictionary<string, object?>? headers)
    {
        if (headers is null || !headers.TryGetValue("x-death", out var raw) || raw is not IEnumerable<object> deaths)
            return 1;

        long deaths_seen = 0;
        foreach (var entry in deaths)
        {
            if (entry is IDictionary<string, object?> death &&
                death.TryGetValue("count", out var value) &&
                value is long count)
            {
                deaths_seen = Math.Max(deaths_seen, count);
            }
        }

        return (int)deaths_seen + 1;
    }

    // Recovers the key the message was originally published with. Each x-death entry records
    // the queue it died in and the routing keys it held at the time, so the entry for THIS
    // queue still carries "order.created" long after the retry loop has renamed it.
    private string OriginalRoutingKey(BasicDeliverEventArgs args)
    {
        if (args.BasicProperties.Headers is not { } headers ||
            !headers.TryGetValue("x-death", out var raw) ||
            raw is not IEnumerable<object> deaths)
        {
            return args.RoutingKey;
        }

        foreach (var entry in deaths)
        {
            if (entry is not IDictionary<string, object?> death) continue;
            if (!death.TryGetValue("queue", out var queue) || AsText(queue) != QueueName) continue;
            if (!death.TryGetValue("routing-keys", out var keys) || keys is not IEnumerable<object> list) continue;

            foreach (var key in list)
            {
                if (AsText(key) is { Length: > 0 } original) return original;
            }
        }

        return args.RoutingKey;
    }

    // AMQP header strings arrive as byte arrays, not strings.
    private static string? AsText(object? value) => value switch
    {
        byte[] bytes => Encoding.UTF8.GetString(bytes),
        string text => text,
        _ => value?.ToString()
    };
}
