using System.Globalization;
using B14.Simulation.Core;
using B14.Simulation.Models;

namespace B14.Simulation.Statistics;

// Observational trace: no random draws and no changes to markings or scheduling.
public sealed class EventTrace
{
    private readonly B14Model model;
    private readonly TextWriter writer;
    private long sequence;

    public EventTrace(B14Model model, TextWriter writer)
    {
        this.model = model;
        this.writer = writer;
        writer.WriteLine("Sequence,Time,Phase,Object,Transition,FiringId,Start,End,Priority,FreeMemory,QueueA,QueueB,QueueC,BusyA,BusyB,BusyC,ArrivedA,ArrivedB,ArrivedC,DoneA,DoneB,DoneC,EnabledA,EnabledB,EnabledC");
        for (int i = 0; i < 3; i++)
        {
            string generator = $"Generator {(char)('A' + i)}";
            model.Arrivals[i].OnStart += (t, f) => Write(f.Start, "Ein", generator, t, f);
            model.Arrivals[i].OnFinish += (t, f) => Write(f.End, "Eout", generator, t, f);
            model.Services[i].OnStart += (t, f) => Write(f.Start, "Ein", "Processing system", t, f);
            model.Services[i].OnFinish += (t, f) => Write(f.End, "Eout", "Processing system", t, f);
        }
        model.Engine.OnStableState += t => Write(t, "Stable", "", null, null);
    }

    private static string D(double x) => x.ToString("R", CultureInfo.InvariantCulture);
    private static string I(long x) => x.ToString(CultureInfo.InvariantCulture);
    private void Write(double time, string phase, string obj, PetriTransition? t, Firing? f)
    {
        var fields = new List<string> {
            I(++sequence), D(time), phase, obj, t?.Name ?? "", f.HasValue ? I(f.Value.Id) : "",
            f.HasValue ? D(f.Value.Start) : "", f.HasValue ? D(f.Value.End) : "",
            t is null ? "" : I(t.Priority), I(model.Memory.Marking)
        };
        fields.AddRange(model.Queues.Select(p => I(p.Marking)));
        fields.AddRange(model.Services.Select(s => I(s.Active)));
        fields.AddRange(model.Arrivals.Select(a => I(a.Completed)));
        fields.AddRange(model.Done.Select(p => I(p.Marking)));
        fields.AddRange(model.Services.Select(s => s.Enabled ? "1" : "0"));
        writer.WriteLine(string.Join(",", fields));
    }
}
