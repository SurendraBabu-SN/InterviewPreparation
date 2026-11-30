namespace WebAPIPreparation.Models
{
    public class OrderHeader
    {
        public int Id { get; set; }
        public int CustomerId { get; set; }
        public DateTime OrderDate { get; set; }
        public decimal Total { get; set; }

        public string Status { get; set; } = OrderStatuses.Pending;
        public string? StatusReason { get; set; }

        public string? StockStatus { get; set; }     // InventoryConsumer only
        public Guid? PaymentId { get; set; }         // OrderStatusConsumer
        public string? InvoiceNumber { get; set; }   // BillingConsumer only
        public DateTime? PackedAtUtc { get; set; }   // PackingConsumer only

        public List<OrderDetail> Details { get; set; } = [];   // the lines
    }
}
