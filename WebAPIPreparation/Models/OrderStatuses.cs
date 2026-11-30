namespace WebAPIPreparation.Models;

public static class OrderStatuses
{
    public const string Pending = "Pending";
    public const string StockReserved = "StockReserved";
    public const string Paid = "Paid";
    public const string Cancelled = "Cancelled";      // stock unavailable
    public const string PaymentFailed = "PaymentFailed";  // stock is put back
    public const string NotPublished = "NotPublished";   // saved, but RabbitMQ was down
}

public static class StockStatuses
{
    public const string Reserved = "Reserved";
    public const string Unavailable = "Unavailable";
    public const string Released = "Released";
}