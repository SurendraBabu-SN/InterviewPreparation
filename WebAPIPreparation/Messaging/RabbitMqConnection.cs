using Microsoft.Extensions.Options;
using RabbitMQ.Client;

namespace WebAPIPreparation.Messaging;

// One TCP connection per process, shared by the publisher and every consumer.
// Channels are cheap and are NOT thread-safe, so each publish and each consumer
// gets its own; connections are expensive and are meant to be long-lived.
public sealed class RabbitMqConnection(IOptions<RabbitMqOptions> options) : IAsyncDisposable
{
    private readonly RabbitMqOptions settings = options.Value;
    private readonly SemaphoreSlim gate = new(1, 1);
    private IConnection? connection;

    public async Task<IConnection> GetAsync(CancellationToken cancellationToken)
    {
        if (connection is { IsOpen: true }) return connection;

        await gate.WaitAsync(cancellationToken);
        try
        {
            if (connection is { IsOpen: true }) return connection;
            if (connection is not null) await connection.DisposeAsync();

            var factory = new ConnectionFactory
            {
                HostName = settings.Host,
                Port = settings.Port,
                UserName = settings.User,
                Password = settings.Password,
                ClientProvidedName = settings.ServiceName,

                // STAGE 6. The client reconnects on its own after a dropped connection and
                // replays the topology it declared - exchanges, queues, bindings, consumers.
                // Both default to true in the v7 client; set explicitly because relying on a
                // default you cannot name is not the same as knowing you have it.
                AutomaticRecoveryEnabled = true,
                TopologyRecoveryEnabled = true,
                NetworkRecoveryInterval = TimeSpan.FromSeconds(5)
            };
            connection = await factory.CreateConnectionAsync(cancellationToken);
            return connection;
        }
        finally
        {
            gate.Release();
        }
    }

    public async ValueTask DisposeAsync()
    {
        if (connection is not null) await connection.DisposeAsync();
        gate.Dispose();
    }
}
