using B14.Simulation.Models;
namespace B14.Simulation.Statistics;

// Observers only: do not draw random numbers or change the Petri marking.
public sealed record ClassDiagnostics(string Class, long CohortArrivals, int MaxQueue,
    int CohortWaitingAtEnd, double? MeanWaitingAgeAtEnd, double? MaxWaitingAgeAtEnd,
    double? MeanAccumulatedWait, double? MeanAccumulatedResidence);
public sealed record WindowResult(double Start, double End, double[] MeanQueue,
    double[] MeanBusy, int[] WaitingAtEnd, long[] ArrivalsAtEnd, long[] CompletedAtEnd);
public sealed class RunDiagnostics
{
    private readonly B14Model model;
    private readonly Queue<double>[] pending = [new(),new(),new()];
    private readonly Dictionary<long,double>[] active = [new(),new(),new()];
    private readonly double[] wait = new double[3], residence = new double[3];
    private readonly long[] arrivals = new long[3];
    private readonly int[] maxQueue = new int[3];
    private readonly double window;
    private double left, right;
    private readonly double[] qArea = new double[3], bArea = new double[3];
    public List<WindowResult> Windows { get; } = new();
    public RunDiagnostics(B14Model model, double window = 0)
    {
        this.model = model; this.window = window;
        if (!double.IsFinite(window) || window < 0 || (window > 0 && model.Parameters.Horizon / window > 100000))
            throw new ArgumentException("Invalid window size.");
        right = Math.Min(window, model.Parameters.Horizon);
        for (int i=0;i<3;i++)
        {
            int k=i;
            model.Arrivals[k].OnFinish += (_,f) => {
                pending[k].Enqueue(f.End);
                if (f.End >= model.Parameters.Warmup) arrivals[k]++;
            };
            model.Services[k].OnStart += (_,f) => {
                double a=pending[k].Dequeue(); active[k].Add(f.Id,a);
                if (a>=model.Parameters.Warmup) wait[k]+=f.Start-a;
            };
            model.Services[k].OnFinish += (_,f) => {
                double a=active[k][f.Id]; active[k].Remove(f.Id);
                if (a>=model.Parameters.Warmup) residence[k]+=f.End-a;
            };
        }
        model.Engine.OnStableState += t => {
            if (t>=model.Parameters.Warmup)
                for(int i=0;i<3;i++) maxQueue[i]=Math.Max(maxQueue[i],model.Queues[i].Marking);
        };
        model.Engine.OnInterval += Observe;
    }
    private void Observe(double from, double to)
    {
        if (to > model.Parameters.Warmup && from < model.Parameters.Warmup)
            for(int i=0;i<3;i++) maxQueue[i]=Math.Max(maxQueue[i],model.Queues[i].Marking);
        if(window==0) return;
        while(from<to)
        {
            double end=Math.Min(to,right), dt=end-from;
            for(int i=0;i<3;i++) { qArea[i]+=dt*model.Queues[i].Marking; bArea[i]+=dt*model.Services[i].Active; }
            from=end;
            if(end==right)
            {
                double duration=right-left;
                // Counts at the left limit of the boundary (before any event exactly there).
                Windows.Add(new(left,right,qArea.Select(x=>x/duration).ToArray(),bArea.Select(x=>x/duration).ToArray(),
                    model.Queues.Select(p=>p.Marking).ToArray(),model.Arrivals.Select(t=>t.Completed).ToArray(),model.Services.Select(t=>t.Completed).ToArray()));
                Array.Clear(qArea); Array.Clear(bArea); left=right;
                right=Math.Min(model.Parameters.Horizon, right+window);
            }
        }
    }
    private static double? Mean(double sum,long count)=>count==0?null:sum/count;
    public ClassDiagnostics[] Result()
    {
        var p=model.Parameters;
        return Enumerable.Range(0,3).Select(i=>{
            var ages=pending[i].Where(a=>a>=p.Warmup).Select(a=>p.Horizon-a).ToArray();
            double unfinished=ages.Sum();
            double busyAge=active[i].Values.Where(a=>a>=p.Warmup).Sum(a=>p.Horizon-a);
            return new ClassDiagnostics(((char)('A'+i)).ToString(),arrivals[i],maxQueue[i],ages.Length,
                Mean(unfinished,ages.Length),ages.Length==0?null:ages.Max(),
                Mean(wait[i]+unfinished,arrivals[i]),Mean(residence[i]+unfinished+busyAge,arrivals[i]));
        }).ToArray();
    }
}
