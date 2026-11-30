using Microsoft.EntityFrameworkCore;
using Microsoft.Extensions.Options;
using WebAPIPreparation.Models;

namespace WebAPIPreparation.Messaging.Consumers;

public class InventoryConsumer(
    RabbitMqConnection connection, IOptions<RabbitMqOptions> options, ProcessedMessages processed,
    ILogger<InventoryConsumer> logger, IServiceScopeFactory scopes, EventPublisher publisher)
    : EventConsumerBase(connection, options, processed, logger)
{
    protected override string QueueName => "inventory-q";
    protected override string[] BindingKeys => [RoutingKeys.OrderPlaced, RoutingKeys.PaymentFailed];

    protected override async Task<bool> HandleAsync(string routingKey, string payload, CancellationToken ct)
    {
        using var scope = scopes.CreateScope();
        var db = scope.ServiceProvider.GetRequiredService<AppDbContext>();

        if (routingKey == RoutingKeys.OrderPlaced)
            await ReserveAsync(db, Read<OrderPlaced>(payload), ct);
        else if (routingKey == RoutingKeys.PaymentFailed)
            await ReleaseAsync(db, Read<PaymentFailed>(payload).OrderId, ct);

        return true;
    }

    private async Task ReserveAsync(AppDbContext db, OrderPlaced evt, CancellationToken ct)
    {
        await using var tx = await db.Database.BeginTransactionAsync(ct);

        // 1. CLAIM the order: only one attempt can move StockStatus from NULL to Reserved
        var claimed = await db.OrderHeaders
            .Where(o => o.Id == evt.OrderId && o.StockStatus == null)
            .ExecuteUpdateAsync(s => s.SetProperty(o => o.StockStatus, StockStatuses.Reserved), ct);

        if (claimed == 0)
        {
            // Duplicate: this order was already decided. Re-send that decision (the earlier
            // publish may have been lost in a crash) and stop.
            await tx.RollbackAsync(ct);
            await RepeatDecisionAsync(db, evt, ct);
            return;
        }

        // 2. Take the stock, one product at a time. "Stock >= qty" in the WHERE makes it atomic:
        //    two orders racing for the last 10 kg cannot both succeed.
        foreach (var item in evt.Items)
        {
            var rows = await db.Products
                .Where(p => p.Id == item.ProductId && p.Stock >= item.Quantity)
                .ExecuteUpdateAsync(s => s.SetProperty(p => p.Stock, p => p.Stock - item.Quantity), ct);

            if (rows == 0)
            {
                // Not enough: undo every line already taken AND the claim
                await tx.RollbackAsync(ct);

                var reason = $"Not enough {item.ProductName} (asked {item.Quantity})";
                await db.OrderHeaders
                    .Where(o => o.Id == evt.OrderId && o.StockStatus == null)
                    .ExecuteUpdateAsync(s => s.SetProperty(o => o.StockStatus, StockStatuses.Unavailable), ct);

                await publisher.PublishAsync(new StockUnavailable(evt.OrderId, reason),
                    RoutingKeys.StockUnavailable, $"stock-unavailable:{evt.OrderId}", ct);
                logger.LogWarning("Order {OrderId}: {Reason}", evt.OrderId, reason);
                return;
            }
        }

        await tx.CommitAsync(ct);

        // 3. Publish AFTER commit, so payment never starts for stock that was rolled back
        await publisher.PublishAsync(new StockReserved(evt.OrderId, evt.Total, evt.SimulatePaymentFailure),
            RoutingKeys.StockReserved, $"stock-reserved:{evt.OrderId}", ct);
        logger.LogInformation("Order {OrderId}: stock reserved", evt.OrderId);
    }

    private async Task RepeatDecisionAsync(AppDbContext db, OrderPlaced evt, CancellationToken ct)
    {
        var stockStatus = await db.OrderHeaders.Where(o => o.Id == evt.OrderId)
            .Select(o => o.StockStatus).FirstOrDefaultAsync(ct);

        if (stockStatus == StockStatuses.Reserved)
            await publisher.PublishAsync(new StockReserved(evt.OrderId, evt.Total, evt.SimulatePaymentFailure),
                RoutingKeys.StockReserved, $"stock-reserved:{evt.OrderId}", ct);
        else if (stockStatus == StockStatuses.Unavailable)
            await publisher.PublishAsync(new StockUnavailable(evt.OrderId, "Stock unavailable"),
                RoutingKeys.StockUnavailable, $"stock-unavailable:{evt.OrderId}", ct);
        // Released: payment already failed and stock went back. Nothing to repeat.
    }

    // COMPENSATION: payment failed, so give the stock back
    private async Task ReleaseAsync(AppDbContext db, int orderId, CancellationToken ct)
    {
        await using var tx = await db.Database.BeginTransactionAsync(ct);

        // Only a Reserved order can be released, and only once
        var claimed = await db.OrderHeaders
            .Where(o => o.Id == orderId && o.StockStatus == StockStatuses.Reserved)
            .ExecuteUpdateAsync(s => s.SetProperty(o => o.StockStatus, StockStatuses.Released), ct);
        if (claimed == 0) { await tx.RollbackAsync(ct); return; }

        var lines = await db.OrderDetails.Where(d => d.OrderHeaderId == orderId)
            .Select(d => new { d.ProductId, d.Quantity }).ToListAsync(ct);

        foreach (var line in lines)
            await db.Products.Where(p => p.Id == line.ProductId)
                .ExecuteUpdateAsync(s => s.SetProperty(p => p.Stock, p => p.Stock + line.Quantity), ct);

        await tx.CommitAsync(ct);
        logger.LogInformation("Order {OrderId}: stock released after payment failure", orderId);
    }
}