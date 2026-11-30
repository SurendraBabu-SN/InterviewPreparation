using Microsoft.EntityFrameworkCore;
using WebAPIPreparation.Messaging;
using WebAPIPreparation.Models;
using WebAPIPreparation.Utility;

namespace WebAPIPreparation.Services;

public interface IOrderService
{
    Task<List<OrderSummaryResponse>> GetAllAsync(CancellationToken ct);
    Task<OrderResponse?> GetByIdAsync(int id, CancellationToken ct);
    Task<OrderResponse> PlaceAsync(PlaceOrderRequest request, CancellationToken ct);
    Task<List<OrderSummaryResponse>> SimulateTenOrdersAsync(CancellationToken ct);
}

public class OrderService(AppDbContext db, EventPublisher publisher, ILogger<OrderService> logger) : IOrderService
{
    public Task<List<OrderSummaryResponse>> GetAllAsync(CancellationToken ct) =>
        db.OrderHeaders.AsNoTracking()
          .OrderByDescending(o => o.Id)
          .Select(o => new OrderSummaryResponse(
              o.Id,
              db.Customers.Where(c => c.Id == o.CustomerId).Select(c => c.CustomerName).FirstOrDefault(),
              o.OrderDate, o.Total, o.Status, o.Details.Count))
          .ToListAsync(ct);

    public Task<OrderResponse?> GetByIdAsync(int id, CancellationToken ct) =>
        db.OrderHeaders.AsNoTracking()
          .Where(o => o.Id == id)
          .Select(o => new OrderResponse(
              o.Id, o.CustomerId,
              db.Customers.Where(c => c.Id == o.CustomerId).Select(c => c.CustomerName).FirstOrDefault(),
              o.OrderDate, o.Total, o.Status, o.StatusReason, o.StockStatus,
              o.InvoiceNumber, o.PackedAtUtc,
              o.Details.Select(d => new OrderDetailResponse(
                  d.ProductId, d.Product.ProductName, d.Quantity, d.UnitPrice, d.Quantity * d.UnitPrice))
               .ToList()))
          .FirstOrDefaultAsync(ct);

    public async Task<OrderResponse> PlaceAsync(PlaceOrderRequest request, CancellationToken ct)
    {
        // 1. Validate the customer
        if (!await db.Customers.AnyAsync(c => c.Id == request.CustomerId, ct))
            throw new ValidationException($"Customer {request.CustomerId} does not exist.");

        // 2. Same product twice in one order -> one line with the total quantity
        var items = request.Items
            .GroupBy(i => i.ProductId)
            .Select(g => new { ProductId = g.Key, Quantity = g.Sum(i => i.Quantity) })
            .ToList();

        // 3. Load the products: price comes from the DB, never from the client
        var ids = items.Select(i => i.ProductId).ToList();
        var products = await db.Products.AsNoTracking()
            .Where(p => ids.Contains(p.Id))
            .ToDictionaryAsync(p => p.Id, ct);

        var missing = ids.Where(id => !products.ContainsKey(id)).ToList();
        if (missing.Count > 0)
            throw new ValidationException($"Unknown product id(s): {string.Join(", ", missing)}");

        // 4. Build master + details. EF saves both in ONE SaveChanges (one transaction).
        var order = new OrderHeader
        {
            CustomerId = request.CustomerId,
            OrderDate = DateTime.UtcNow,
            Status = OrderStatuses.Pending,
            Details = items.Select(i => new OrderDetail
            {
                ProductId = i.ProductId,
                Quantity = i.Quantity,
                UnitPrice = products[i.ProductId].Price
            }).ToList()
        };
        order.Total = order.Details.Sum(d => d.Quantity * d.UnitPrice);

        db.OrderHeaders.Add(order);
        await db.SaveChangesAsync(ct);          // OrderHeader.Id and each OrderDetail.OrderHeaderId are set here

        // 5. Announce it
        var evt = new OrderPlaced(
            order.Id, order.CustomerId, order.Total,
            order.Details.Select(d => new OrderPlacedItem(
                d.ProductId, products[d.ProductId].ProductName, d.Quantity, d.UnitPrice)).ToList(),
            request.SimulatePaymentFailure,
            DateTime.UtcNow);

        try
        {
            await publisher.PublishAsync(evt, RoutingKeys.OrderPlaced, $"order-placed:{order.Id}", ct);
        }
        catch (Exception ex)
        {
            // The order is saved but nobody was told. Mark it so it can be found and re-sent.
            logger.LogError(ex, "Order {OrderId} saved but order.placed was not published", order.Id);
            order.Status = OrderStatuses.NotPublished;
            order.StatusReason = "Message broker unavailable";
            await db.SaveChangesAsync(CancellationToken.None);
        }

        return (await GetByIdAsync(order.Id, ct))!;
    }

    // Ten demo orders. Order 4 and 9 fail payment; order 7 asks for more Turmeric than exists.
    public async Task<List<OrderSummaryResponse>> SimulateTenOrdersAsync(CancellationToken ct)
    {
        var customerIds = await db.Customers.OrderBy(c => c.Id).Select(c => c.Id).Take(3).ToListAsync(ct);
        if (customerIds.Count == 0)
            throw new ValidationException("Add at least one customer first.");

        var productIds = await db.Products.ToDictionaryAsync(p => p.ProductName, p => p.Id, ct);
        string[] needed = ["Groundnut", "Coconut", "Turmeric", "Banana"];
        if (needed.Any(n => !productIds.ContainsKey(n)))
            throw new ValidationException("Run the product seed script (Step 2) first.");

        (string Product, int Qty)[][] plan =
        [
            [("Groundnut", 10), ("Coconut", 50)],                    // 1
            [("Turmeric", 10), ("Banana", 5)],                       // 2
            [("Groundnut", 20), ("Coconut", 50), ("Turmeric", 5)],   // 3
            [("Groundnut", 30), ("Banana", 10)],                     // 4  payment fails
            [("Coconut", 100), ("Banana", 5)],                       // 5
            [("Groundnut", 40), ("Turmeric", 15)],                   // 6
            [("Turmeric", 150)],                                     // 7  not enough Turmeric
            [("Groundnut", 30), ("Coconut", 50), ("Banana", 5)],     // 8
            [("Coconut", 60), ("Turmeric", 10)],                     // 9  payment fails
            [("Groundnut", 30), ("Coconut", 50), ("Banana", 5)],     // 10
        ];
        int[] failPayment = [4, 9];

        var placedIds = new List<int>();
        for (var n = 1; n <= plan.Length; n++)
        {
            var request = new PlaceOrderRequest(
                customerIds[(n - 1) % customerIds.Count],
                plan[n - 1].Select(x => new PlaceOrderItem(productIds[x.Product], x.Qty)).ToList(),
                SimulatePaymentFailure: failPayment.Contains(n));

            placedIds.Add((await PlaceAsync(request, ct)).Id);
        }

        return (await GetAllAsync(ct)).Where(o => placedIds.Contains(o.Id)).OrderBy(o => o.Id).ToList();
    }
}