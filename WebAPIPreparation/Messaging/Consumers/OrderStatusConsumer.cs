using Microsoft.EntityFrameworkCore;
using Microsoft.Extensions.Options;
using WebAPIPreparation.Models;

namespace WebAPIPreparation.Messaging.Consumers;

public class OrderStatusConsumer(
    RabbitMqConnection connection, IOptions<RabbitMqOptions> options, ProcessedMessages processed,
    ILogger<OrderStatusConsumer> logger, IServiceScopeFactory scopes)
    : EventConsumerBase(connection, options, processed, logger)
{
    protected override string QueueName => "order-status-q";
    protected override string[] BindingKeys => ["stock.*", "payment.*"];

    protected override async Task<bool> HandleAsync(string routingKey, string payload, CancellationToken ct)
    {
        using var scope = scopes.CreateScope();
        var db = scope.ServiceProvider.GetRequiredService<AppDbContext>();
        var open = new[] { OrderStatuses.Pending, OrderStatuses.StockReserved };

        switch (routingKey)
        {
            case RoutingKeys.StockReserved:
                {
                    var e = Read<StockReserved>(payload);
                    await db.OrderHeaders.Where(o => o.Id == e.OrderId && o.Status == OrderStatuses.Pending)
                        .ExecuteUpdateAsync(s => s.SetProperty(o => o.Status, OrderStatuses.StockReserved), ct);
                    break;
                }
            case RoutingKeys.StockUnavailable:
                {
                    var e = Read<StockUnavailable>(payload);
                    await db.OrderHeaders.Where(o => o.Id == e.OrderId && o.Status == OrderStatuses.Pending)
                        .ExecuteUpdateAsync(s => s
                            .SetProperty(o => o.Status, OrderStatuses.Cancelled)
                            .SetProperty(o => o.StatusReason, e.Reason), ct);
                    break;
                }
            case RoutingKeys.PaymentCompleted:
                {
                    var e = Read<PaymentCompleted>(payload);
                    Guid? paymentId = e.PaymentId;
                    await db.OrderHeaders.Where(o => o.Id == e.OrderId && open.Contains(o.Status))
                        .ExecuteUpdateAsync(s => s
                            .SetProperty(o => o.Status, OrderStatuses.Paid)
                            .SetProperty(o => o.PaymentId, paymentId), ct);
                    break;
                }
            case RoutingKeys.PaymentFailed:
                {
                    var e = Read<PaymentFailed>(payload);
                    await db.OrderHeaders.Where(o => o.Id == e.OrderId && open.Contains(o.Status))
                        .ExecuteUpdateAsync(s => s
                            .SetProperty(o => o.Status, OrderStatuses.PaymentFailed)
                            .SetProperty(o => o.StatusReason, e.Reason), ct);
                    break;
                }
        }
        logger.LogInformation("Status updated from {RoutingKey}", routingKey);
        return true;
    }
}