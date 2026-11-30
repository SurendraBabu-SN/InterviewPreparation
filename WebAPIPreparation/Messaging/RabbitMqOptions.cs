namespace WebAPIPreparation.Messaging;

public sealed class RabbitMqOptions
{
    public string Host { get; init; } = "localhost";
    public int Port { get; init; } = 5672;
    public string User { get; init; } = "lab";
    public string Password { get; init; } = "lab";
    public string Exchange { get; init; } = "orders.events";
    public ushort Prefetch { get; init; } = 1;

    // Shown in the management UI's Connections tab, so you can tell the four services apart.
    public string ServiceName { get; init; } = "unnamed-service";

    // --- Stage 3: delivery guarantees -------------------------------------------------

    // Writes the message to disk before the broker considers it accepted. Worthless on its
    // own: a persistent message in a NON-durable queue still dies with the broker, because
    // the queue itself is gone. Durable queue + persistent message, or neither counts.
    public bool PersistentMessages { get; init; } = true;

    // Makes the broker acknowledge each publish. Without it, BasicPublishAsync returns as
    // soon as the bytes reach the socket - which is not a promise the broker ever saw them.
    // This is the difference between "sent" and "accepted".
    public bool PublisherConfirms { get; init; } = true;

    // Asks the broker to hand a message back if it routes to zero queues, instead of
    // dropping it in silence. Turns the "publish order.nonsense" experiment from something
    // you can only see in a graph into something the code can detect.
    public bool MandatoryPublish { get; init; } = true;

    // --- Stage 4: failure handling ----------------------------------------------------

    public string DeadLetterExchange { get; init; } = "orders.dlx";

    // How long a rejected message waits before being retried. The broker has no "retry
    // later" feature, so the wait is built out of a queue with a TTL and no consumer.
    public int RetryDelayMs { get; init; } = 5000;

    // Total delivery attempts before a message is parked as poison. Counted from the
    // x-death header the broker maintains, so unlike Stage 1's dictionary it survives
    // restarts and is shared by every competing consumer.
    public int MaxAttempts { get; init; } = 3;
}
