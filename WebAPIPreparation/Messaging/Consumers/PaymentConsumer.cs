using Microsoft.Extensions.Options;

namespace WebAPIPreparation.Messaging.Consumers;

public class PaymentConsumer(
    RabbitMqConnection connection, IOptions<RabbitMqOptions> options, ProcessedMessages processed,
    ILogger<PaymentConsumer> logger, EventPublisher publisher)
    : EventConsumerBase(connection, options, processed, logger)
{
    protected override string QueueName => "payment-q";
    protected override string[] BindingKeys => [RoutingKeys.StockReserved];

    protected override async Task<bool> HandleAsync(string routingKey, string payload, CancellationToken ct)
    {
        var evt = Read<StockReserved>(payload);
        await Task.Delay(500, ct);              // pretend to call the payment gateway

        if (evt.SimulatePaymentFailure)
        {
            await publisher.PublishAsync(new PaymentFailed(evt.OrderId, "Card declined (simulated)"),
                RoutingKeys.PaymentFailed, $"payment-failed:{evt.OrderId}", ct);
            logger.LogWarning("Order {OrderId}: payment failed", evt.OrderId);
        }
        else
        {
            await publisher.PublishAsync(new PaymentCompleted(evt.OrderId, Guid.NewGuid(), evt.Total),
                RoutingKeys.PaymentCompleted, $"payment-completed:{evt.OrderId}", ct);
            logger.LogInformation("Order {OrderId}: paid {Amount}", evt.OrderId, evt.Total);
        }
        return true;
    }
}