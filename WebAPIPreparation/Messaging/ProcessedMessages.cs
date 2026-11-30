using System.Collections.Concurrent;

namespace WebAPIPreparation.Messaging;

// STAGE 5. Every guarantee in this lab is at-LEAST-once. Duplicate delivery is normal
// operation, not a fault: a consumer can finish its work, send the ack, and lose the
// connection before the broker records it. The broker then correctly redelivers, because
// it has no way to know the work was done.
//
// You cannot close that gap by trying harder. You close it by making the second delivery
// harmless - which is a property of your handler, not of the broker. This is the whole of
// "exactly-once effect from at-least-once delivery".
//
// A dictionary is the toy version. Real systems put the message id in the same database
// transaction as the business write, so the dedup and the work commit or fail together.
// Here the ids are lost on restart, which is a limitation worth knowing you have.
public sealed class ProcessedMessages
{
    private readonly ConcurrentDictionary<string, DateTime> handled = new();

    public bool AlreadyHandled(string? messageId) =>
        messageId is not null && handled.ContainsKey(messageId);

    // Called only after the handler succeeds. A message that failed and is on its way round
    // the retry loop must NOT be recorded, or the retry would be skipped as a duplicate.
    public void MarkHandled(string? messageId)
    {
        if (messageId is not null) handled[messageId] = DateTime.UtcNow;
    }

    public int Count => handled.Count;
}
