using Microsoft.EntityFrameworkCore;
using Microsoft.Extensions.Options;
using WebAPIPreparation.Models;

namespace WebAPIPreparation.Messaging.Consumers;

public class BillingConsumer(
    RabbitMqConnection connection, IOptions<RabbitMqOptions> options, ProcessedMessages processed,
    ILogger<BillingConsumer> logger, IServiceScopeFactory scopes)
    : EventConsumerBase(connection, options, processed, logger)
{
    protected override string QueueName => "billing-q";
    protected override string[] BindingKeys => [RoutingKeys.PaymentCompleted];

    protected override async Task<bool> HandleAsync(string routingKey, string payload, CancellationToken ct)
    {
        var evt = Read<PaymentCompleted>(payload);
        var invoiceNumber = $"INV-{evt.OrderId:D6}";          // INV-000004

        using var scope = scopes.CreateScope();
        var db = scope.ServiceProvider.GetRequiredService<AppDbContext>();

        var rows = await db.OrderHeaders
            .Where(o => o.Id == evt.OrderId && o.InvoiceNumber == null)   // only once
            .ExecuteUpdateAsync(s => s.SetProperty(o => o.InvoiceNumber, invoiceNumber), ct);

        if (rows > 0) logger.LogInformation("Order {OrderId}: invoice {Invoice}", evt.OrderId, invoiceNumber);
        return true;
    }
}