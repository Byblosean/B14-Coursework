namespace B14.Simulation.Core;

// State transformation follows Algorithm 3.4: Eout for due objects, then Ein until no object is enabled.
public sealed class PetriObjectModel(IEnumerable<PetriObject> objects, int seed)
{
    private readonly PetriObject[] objects = objects.ToArray();
    private readonly Random random = new(seed);
    private bool hasRun;
    public double Time { get; private set; }
    public event Action<double, double>? OnInterval;
    public event Action<double>? OnStableState;
    private const int EventBudget = 1_000_000;
    public void Run(double horizon)
    {
        if (hasRun) throw new InvalidOperationException("Create a fresh model for each replication.");
        if (!double.IsFinite(horizon) || horizon <= 0) throw new ArgumentOutOfRangeException(nameof(horizon));
        hasRun = true;
        Transform();
        while (Time < horizon)
        {
            double next = objects.Select(o => o.NextTime).DefaultIfEmpty(double.PositiveInfinity).Min();
            double end = Math.Min(next, horizon);
            OnInterval?.Invoke(Time, end);
            Time = end;
            if (next > horizon) break;
            Transform();
        }
    }
    private void Transform()
    {
        int remaining = EventBudget;
        do
        {
            foreach (var obj in objects.Where(o => o.NextTime == Time).OrderBy(_ => random.Next())) obj.Output(Time, random);
            while (objects.Any(o => o.Enabled))
            {
                foreach (var obj in objects.OrderBy(_ => random.Next()))
                    if (obj.Enabled) remaining -= obj.Input(Time, random, remaining);
            }
            // A zero-delay firing must complete at this same model time.
            if (remaining <= 0) throw new InvalidOperationException("Same-time event limit reached.");
        } while (objects.Any(o => o.NextTime == Time));
        OnStableState?.Invoke(Time);
    }
}

public static class RandomDelay
{
    public static Func<double> Exponential(double rate, int seed)
    {
        if (!double.IsFinite(rate) || rate <= 0) throw new ArgumentOutOfRangeException(nameof(rate));
        var rng = new Random(seed);
        return () => -Math.Log(1.0 - rng.NextDouble()) / rate;
    }
}
