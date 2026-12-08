using B14.Simulation.Core;
using B14.Simulation.Models;
namespace B14.Simulation.Statistics;

public sealed record ClassResult(string Class, long Arrivals, long Completed, int WaitingAtEnd, int BusyAtEnd, double MeanQueue, double MeanBusy, long WaitSamples, double? MeanWait, long ResidenceSamples, double? MeanResidence, double? MeanService);
public sealed record SimulationResult(double Horizon, double Warmup, int Seed, PriorityStrategy Strategy, double Scale, int Capacity, double Utilization, double MeanQueue, double? MeanWait, double? MeanResidence, IReadOnlyList<ClassResult> Classes);

public sealed class StatisticsCollector
{
    private readonly B14Model model;
    private readonly Queue<double>[] waiting = [new(), new(), new()];
    private readonly Dictionary<long,double>[] inService = [new(), new(), new()];
    private readonly double[] queueArea = new double[3], busyArea = new double[3], waitSum = new double[3], residenceSum = new double[3], serviceSum = new double[3];
    private readonly long[] waitCount = new long[3], residenceCount = new long[3];
    private double usedArea;
    public StatisticsCollector(B14Model model)
    {
        this.model = model;
        for (int i = 0; i < 3; i++)
        {
            int k = i;
            model.Arrivals[k].OnFinish += (_, f) => waiting[k].Enqueue(f.End);
            model.Services[k].OnStart += (_, f) =>
            {
                double arrival = waiting[k].Dequeue();
                inService[k].Add(f.Id, arrival);
                if (arrival >= model.Parameters.Warmup) { waitCount[k]++; waitSum[k] += f.Start - arrival; }
            };
            model.Services[k].OnFinish += (_, f) =>
            {
                double arrival = inService[k][f.Id]; inService[k].Remove(f.Id);
                if (arrival >= model.Parameters.Warmup) { residenceCount[k]++; residenceSum[k] += f.End - arrival; serviceSum[k] += f.End - f.Start; }
            };
        }
        model.Engine.OnInterval += Observe;
    }
    private void Observe(double from, double to)
    {
        double dt = Math.Max(0, to - Math.Max(from, model.Parameters.Warmup));
        for (int i = 0; i < 3; i++) { queueArea[i] += dt * model.Queues[i].Marking; busyArea[i] += dt * model.Services[i].Active; }
        usedArea += dt * (model.Parameters.Capacity - model.Memory.Marking);
    }
    private static double? Mean(double sum, long count) => count == 0 ? null : sum / count;
    public SimulationResult Result()
    {
        var p = model.Parameters; double duration = p.Horizon - p.Warmup;
        var classes = Enumerable.Range(0, 3).Select(i => new ClassResult(((char)('A'+i)).ToString(), model.Arrivals[i].Completed, model.Services[i].Completed, model.Queues[i].Marking, model.Services[i].Active, queueArea[i]/duration, busyArea[i]/duration, waitCount[i], Mean(waitSum[i], waitCount[i]), residenceCount[i], Mean(residenceSum[i], residenceCount[i]), Mean(serviceSum[i], residenceCount[i]))).ToArray();
        return new(p.Horizon, p.Warmup, p.Seed, p.Strategy, p.Scale, p.Capacity, usedArea/(duration*p.Capacity), queueArea.Sum()/duration, Mean(waitSum.Sum(), waitCount.Sum()), Mean(residenceSum.Sum(), residenceCount.Sum()), classes);
    }
}
