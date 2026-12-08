using B14.Simulation.Core;
using B14.Simulation.Statistics;
namespace B14.Simulation.Models;

public enum PriorityStrategy { S1 = 1, S2, S3, S4, S5 }
public sealed record SimulationParameters(double Horizon = 10000, double Scale = 1, int Capacity = 2, PriorityStrategy Strategy = PriorityStrategy.S1, int Seed = 42, double Warmup = 0)
{
    public bool ReserveForC { get; init; }
    public double[] ArrivalRates { get; init; } = [0.2, 0.07, 0.06];
    public double[] ServiceRates { get; init; } = [0.25, 0.2, 0.1];
    public int[] Priorities => Strategy switch { PriorityStrategy.S1 => [3,2,1], PriorityStrategy.S2 => [2,3,1], PriorityStrategy.S3 => [1,2,3], PriorityStrategy.S4 => [2,1,3], PriorityStrategy.S5 => [1,1,3], _ => throw new ArgumentOutOfRangeException(nameof(Strategy)) };
}

public sealed class B14Model
{
    public SimulationParameters Parameters { get; }
    public PetriPlace[] Queues { get; }
    public PetriPlace[] Done { get; }
    public PetriPlace Memory { get; }
    public PetriTransition[] Arrivals { get; }
    public PetriTransition[] Services { get; }
    public PetriObjectModel Engine { get; }
    public StatisticsCollector Statistics { get; }
    public B14Model(SimulationParameters p)
    {
        if (p.Capacity < 1 || !double.IsFinite(p.Scale) || p.Scale < 0 || !double.IsFinite(p.Horizon) || p.Horizon <= 0 || !double.IsFinite(p.Warmup) || p.Warmup < 0 || p.Warmup >= p.Horizon || p.ArrivalRates.Length != 3 || p.ServiceRates.Length != 3 || p.ArrivalRates.Any(x => !double.IsFinite(x) || x < 0) || p.ServiceRates.Any(x => !double.IsFinite(x) || x <= 0)) throw new ArgumentException("Invalid B14 parameters.");
        if (p.ReserveForC && p.Strategy is not (PriorityStrategy.S3 or PriorityStrategy.S4 or PriorityStrategy.S5))
            throw new ArgumentException("Reservation requires C to have highest priority.");
        Parameters = p;
        string[] names = ["A", "B", "C"];
        Queues = names.Select(n => new PetriPlace($"Queue {n}")).ToArray();
        Done = names.Select(n => new PetriPlace($"Done {n}")).ToArray();
        Memory = new PetriPlace("Free memory", p.Capacity);
        Arrivals = new PetriTransition[3]; Services = new PetriTransition[3];
        var objects = new List<PetriObject>();
        var seeds = new Random(p.Seed);
        for (int i = 0; i < 3; i++)
        {
            double rate = p.ArrivalRates[i] * p.Scale;
            var source = new PetriPlace($"Generator {names[i]}", rate > 0 ? 1 : 0);
            var arrival = new PetriTransition($"Arrival {names[i]}", 0, rate > 0 ? RandomDelay.Exponential(rate, seeds.Next()) : () => 1, [new(source)], [new(source), new(Queues[i])]);
            Arrivals[i] = arrival;
            // The output place is the SAME instance as the processing object's input place.
            objects.Add(new PetriObject(new PetriNet($"Generator {names[i]}", [source, Queues[i]], [arrival])));
            int weight = i == 2 ? p.Capacity : 1;
            Services[i] = new PetriTransition($"Service {names[i]}", p.Priorities[i], RandomDelay.Exponential(p.ServiceRates[i], seeds.Next()), [new(Queues[i]), new(Memory, weight)], [new(Done[i]), new(Memory, weight)],
                p.ReserveForC && i < 2 ? new Arc[] { new(Queues[2]) } : Array.Empty<Arc>());
        }
        objects.Add(new PetriObject(new PetriNet("Processing system", Queues.Concat(Done).Append(Memory), Services)));
        Engine = new PetriObjectModel(objects, seeds.Next());
        Statistics = new StatisticsCollector(this);
        Engine.OnStableState += _ => VerifyInvariants();
    }
    public void VerifyInvariants()
    {
        if (Memory.Marking + Services[0].Active + Services[1].Active + Parameters.Capacity * Services[2].Active != Parameters.Capacity) throw new InvalidOperationException("Memory conservation failed.");
        for (int i = 0; i < 3; i++)
            if (Arrivals[i].Completed != (long)Queues[i].Marking + Services[i].Active + Done[i].Marking) throw new InvalidOperationException($"Job conservation failed for class {i}.");
    }
    public SimulationResult Run() { Engine.Run(Parameters.Horizon); return Statistics.Result(); }
}
