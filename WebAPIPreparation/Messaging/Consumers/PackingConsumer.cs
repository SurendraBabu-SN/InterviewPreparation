using Microsoft.EntityFrameworkCore;
using Microsoft.Extensions.Options;
using WebAPIPreparation.Models;

namespace WebAPIPreparation.Messaging.Consumers;

public class PackingConsumer(
    RabbitMqConnection connection, IOptions<RabbitMqOptions> options, ProcessedMessages processed,
    ILogger<PackingConsumer> logger, IServiceScopeFactory scopes)
    : EventConsumerBase(connection, options, processed, logger)
{
    protected override string QueueName => "packing-q";
    protected override string[] BindingKeys => [RoutingKeys.PaymentCompleted];

    protected override async Task<bool> HandleAsync(string routingKey, string payload, CancellationToken ct)
    {
        var evt = Read<PaymentCompleted>(payload);
        DateTime? packedAt = DateTime.UtcNow;   // nullable, to match the column type

        using var scope = scopes.CreateScope();
        var db = scope.ServiceProvider.GetRequiredService<AppDbContext>();

        var rows = await db.OrderHeaders
            .Where(o => o.Id == evt.OrderId && o.PackedAtUtc == null)     // only once
            .ExecuteUpdateAsync(s => s.SetProperty(o => o.PackedAtUtc, packedAt), ct);

        if (rows > 0) logger.LogInformation("Order {OrderId}: packed", evt.OrderId);
        return true;
    }
}