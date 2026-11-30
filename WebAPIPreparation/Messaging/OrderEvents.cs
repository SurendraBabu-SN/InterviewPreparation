namespace WebAPIPreparation.Messaging;

// Routing keys: "<what>.<happened>"
public static class RoutingKeys
{
    public const string OrderPlaced = "order.placed";
    public const string StockReserved = "stock.reserved";
    public const string StockUnavailable = "stock.unavailable";
    public const string PaymentCompleted = "payment.completed";
    public const string PaymentFailed = "payment.failed";
}

// One line of the order inside the event
public record OrderPlacedItem(int ProductId, string ProductName, int Quantity, decimal UnitPrice);

// Published by OrderService after the order is saved
public record OrderPlaced(
    int OrderId, int CustomerId, decimal Total,
    List<OrderPlacedItem> Items,
    bool SimulatePaymentFailure,
    DateTime PlacedAtUtc);

// Published by InventoryConsumer
public record StockReserved(int OrderId, decimal Total, bool SimulatePaymentFailure);
public record StockUnavailable(int OrderId, string Reason);

// Published by PaymentConsumer
public record PaymentCompleted(int OrderId, Guid PaymentId, decimal Amount);
public record PaymentFailed(int OrderId, string Reason);