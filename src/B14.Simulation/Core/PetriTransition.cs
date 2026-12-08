namespace B14.Simulation.Core;

public readonly record struct Firing(long Id, double Start, double End);

public sealed class PetriTransition
{
    private readonly Func<double> delay;
    private readonly PriorityQueue<Firing, (double, long)> buffer = new();
    private long sequence;
    public string Name { get; }
    public int Priority { get; }
    public IReadOnlyList<Arc> Inputs { get; }
    public IReadOnlyList<Arc> Outputs { get; }
    public IReadOnlyList<Arc> Inhibitors { get; }
    public int Active => buffer.Count;
    public double NextTime => buffer.TryPeek(out var f, out _) ? f.End : double.PositiveInfinity;
    public bool Enabled => Inputs.All(a => a.Place.Marking >= a.Weight) && Inhibitors.All(a => a.Place.Marking < a.Weight);
    public long Started { get; private set; }
    public long Completed { get; private set; }
    public event Action<PetriTransition, Firing>? OnStart;
    public event Action<PetriTransition, Firing>? OnFinish;

    public PetriTransition(string name, int priority, Func<double> delay, IEnumerable<Arc> inputs, IEnumerable<Arc> outputs, IEnumerable<Arc>? inhibitors = null)
    {
        Name = name; Priority = priority; this.delay = delay;
        Inputs = Normalize(inputs); Outputs = Normalize(outputs);
        Inhibitors = (inhibitors ?? Array.Empty<Arc>()).ToArray();
        if (Inhibitors.Any(a => a.Weight <= 0)) throw new ArgumentException("Inhibitor threshold must be positive.");
        if (Inputs.Count == 0) throw new ArgumentException("A transition requires an input place.");
    }
    private static Arc[] Normalize(IEnumerable<Arc> arcs) => arcs.Select(a => a.Weight > 0 ? a : throw new ArgumentException("Arc weight must be positive"))
        .GroupBy(a => a.Place).Select(g => new Arc(g.Key, g.Sum(a => a.Weight))).ToArray();
    internal void Enter(double time)
    {
        if (!Enabled) throw new InvalidOperationException($"Disabled: {Name}");
        double d = delay();
        if (!double.IsFinite(d) || d < 0 || !double.IsFinite(time + d)) throw new InvalidOperationException("Invalid delay");
        foreach (var a in Inputs) a.Place.Change(-a.Weight);
        var f = new Firing(++sequence, time, time + d);
        buffer.Enqueue(f, (f.End, f.Id));
        Started++; OnStart?.Invoke(this, f);
    }
    internal void Exit(double time)
    {
        while (buffer.TryPeek(out var f, out _) && f.End == time)
        {
            buffer.Dequeue();
            foreach (var a in Outputs) a.Place.Change(a.Weight);
            Completed++; OnFinish?.Invoke(this, f);
        }
    }
}
