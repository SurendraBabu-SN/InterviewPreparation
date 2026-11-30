using System.ComponentModel.DataAnnotations;

namespace WebAPIPreparation.Models;

// ---------- Requests: client to API ----------

// One line: only WHAT and HOW MANY. No price: the server takes it from Product.
public record PlaceOrderItem(
    [Range(1, int.MaxValue)] int ProductId,
    [Range(1, 100000)] int Quantity);

// A new order. No Id, Status, Total or dates: the server sets them.
public record PlaceOrderRequest(
    [Range(1, int.MaxValue)] int CustomerId,
    [Required, MinLength(1)] List<PlaceOrderItem> Items,
    bool SimulatePaymentFailure = false);      // lab switch: force a payment failure

// ---------- Responses: API to client ----------

public record OrderDetailResponse(
    int ProductId, string ProductName, int Quantity, decimal UnitPrice, decimal LineTotal);

// Full order, for the details screen
public record OrderResponse(
    int Id, int CustomerId, string? CustomerName, DateTime OrderDate, decimal Total,
    string Status, string? StatusReason, string? StockStatus,
    string? InvoiceNumber, DateTime? PackedAtUtc,
    List<OrderDetailResponse> Details);

// Short version, for the orders list (no lines, so it loads fast)
public record OrderSummaryResponse(
    int Id, string? CustomerName, DateTime OrderDate, decimal Total, string Status, int ItemCount);