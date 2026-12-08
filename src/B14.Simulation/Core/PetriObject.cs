namespace B14.Simulation.Core;

public sealed class PetriNet(string name, IEnumerable<PetriPlace> places, IEnumerable<PetriTransition> transitions)
{
    public string Name { get; } = name;
    public IReadOnlyList<PetriPlace> Places { get; } = places.Distinct().ToArray();
    public IReadOnlyList<PetriTransition> Transitions { get; } = transitions.ToArray();
}

public sealed class PetriObject(PetriNet net)
{
    public PetriNet Net { get; } = net;
    public bool Enabled => Net.Transitions.Any(t => t.Enabled);
    public double NextTime => Net.Transitions.Select(t => t.NextTime).DefaultIfEmpty(double.PositiveInfinity).Min();
    internal void Output(double time, Random random)
    {
        foreach (var t in Net.Transitions.Where(t => t.NextTime == time).OrderBy(_ => random.Next())) t.Exit(time);
    }
    internal int Input(double time, Random random, int budget)
    {
        int count = 0;
        while (true)
        {
            var enabled = Net.Transitions.Where(t => t.Enabled).ToArray();
            if (enabled.Length == 0) return count;
            if (count >= budget) throw new InvalidOperationException("Too many firings at the same time; possible zero-time cycle.");
            int priority = enabled.Max(t => t.Priority);
            var candidates = enabled.Where(t => t.Priority == priority).ToArray();
            candidates[random.Next(candidates.Length)].Enter(time);
            count++;
        }
    }
}
