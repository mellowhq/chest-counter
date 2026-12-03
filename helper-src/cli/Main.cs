using System.Text.Json;
using ChestCounter;

// chestread <replay> : prints the chest counts of one finished replay as JSON.
using var stream = File.Open(args[0], FileMode.Open, FileAccess.Read, FileShare.ReadWrite);
var r = new ReplayAnalyzer().Analyze(stream, args[0], null);
Console.WriteLine(JsonSerializer.Serialize(new
{
    session = r.SessionId,
    counts = GameModes.Counts(r),
    selfOpened = r.Chests.Count(c => !c.Destroyed),
    selfBroken = r.Chests.Count(c => c.Destroyed),
    teamOpened = r.TeamChests.Sum(t => t.Chests - t.Destroyed),
    teamBroken = r.TeamChests.Sum(t => t.Destroyed),
}));
