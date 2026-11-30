using System.Text.Json;
using Microsoft.Extensions.Logging;
using Microsoft.Extensions.Options;
using RabbitMQ.Client;

namespace WebAPIPreparation.Messaging;

// STAGE 3. Compare this against the Stage 2 version in git: same six lines of routing, but
// every publish is now something the broker has agreed to keep.
public sealed class EventPublisher(
    RabbitMqConnection connection,
    IOptions<RabbitMqOptions> options,
    ILogger<EventPublisher> logger)
{
    private readonly RabbitMqOptions settings = options.Value;

    /// <param name="messageId">
    /// Stable identity for the message, so a consumer can recognise a redelivery of work it
    /// has already done (Stage 5). Pass one derived from the business fact - "this order was
    /// paid" - not a fresh Guid, or every republish looks like a brand new event.
    /// </param>
    public async Task PublishAsync<T>(T message, string routingKey, string? messageId = null,
        CancellationToken cancellationToken = default)
    {
        var current = await connection.GetAsync(cancellationToken);

        // Confirms are a per-channel mode, switched on at creation and never afterwards.
        // With tracking enabled the client holds each publish open until the broker's ack
        // arrives, so BasicPublishAsync stops returning early and starts meaning something.
        await using var channel = await current.CreateChannelAsync(
            new CreateChannelOptions(
                publisherConfirmationsEnabled: settings.PublisherConfirms,
                publisherConfirmationTrackingEnabled: settings.PublisherConfirms),
            cancellationToken);

        await channel.ExchangeDeclareAsync(settings.Exchange, ExchangeType.Topic, durable: true, autoDelete: false,
            cancellationToken: cancellationToken);

        // Fires when a mandatory message matched no binding. The broker hands the whole
        // message back rather than discarding it - this is the only way to notice that a
        // routing key is wrong, and it arrives on a background callback, not as an exception.
        channel.BasicReturnAsync += (_, returned) =>
        {
            logger.LogError("UNROUTABLE {RoutingKey}: {Code} {Text}. Nothing is bound to that key.",
                returned.RoutingKey, returned.ReplyCode, returned.ReplyText);
            return Task.CompletedTask;
        };

        var properties = new BasicProperties
        {
            // DeliveryMode 2. Without it the message lives only in memory and a broker
            // restart loses it, however durable the queue is.
            Persistent = settings.PersistentMessages,
            MessageId = messageId ?? Guid.NewGuid().ToString(),
            ContentType = "application/json",
            Timestamp = new AmqpTimestamp(DateTimeOffset.UtcNow.ToUnixTimeSeconds())
        };

        var body = JsonSerializer.SerializeToUtf8Bytes(message);

        try
        {
            await channel.BasicPublishAsync(
                exchange: settings.Exchange,
                routingKey: routingKey,
                mandatory: settings.MandatoryPublish,
                basicProperties: properties,
                body: body,
                cancellationToken: cancellationToken);
        }
        catch (Exception exception)
        {
            // With confirms on, a failed publish now throws instead of silently succeeding.
            // The caller has to decide what that means - see OrdersController, where the
            // order is already saved and this is the dual-write problem made visible.
            logger.LogError(exception, "Broker did not accept {RoutingKey} ({Event})", routingKey, typeof(T).Name);
            throw;
        }

        logger.LogInformation("--> {RoutingKey} ({Event}) id={MessageId}",
            routingKey, typeof(T).Name, properties.MessageId);
    }
}
