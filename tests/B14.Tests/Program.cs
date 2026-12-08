using B14.Simulation.Core;
using B14.Simulation.Models;
using System.Text.Json;
using B14.Simulation.Statistics;
int passed = 0;
void Check(bool condition, string message) { if (!condition) throw new Exception(message); }
void Test(string name, Action test) { test(); passed++; Console.WriteLine($"PASS {name}"); }
PetriObjectModel Engine(params PetriTransition[] ts) => new([new PetriObject(new PetriNet("Test", ts.SelectMany(t=>t.Inputs.Concat(t.Outputs)).Select(a=>a.Place), ts))], 1);
Test("Horizon and multichannel", () => {
    var p = new PetriPlace("input", 3); var q = new PetriPlace("output");
    var t = new PetriTransition("work",0,()=>5,[new(p)],[new(q)]);
    Engine(t).Run(4); Check(t.Active==3 && q.Marking==0,"Early completion");
});
Test("Completion exactly at horizon", () => {
    var p = new PetriPlace("input", 2); var q = new PetriPlace("output");
    var t = new PetriTransition("work",0,()=>5,[new(p)],[new(q)]);
    Engine(t).Run(5); Check(t.Active==0 && q.Marking==2,"Missing completion");
});
Test("Shared place across objects", () => {
    var p = new PetriPlace("source",1); var q = new PetriPlace("shared"); var r = new PetriPlace("done");
    var a = new PetriTransition("a",0,()=>2,[new(p)],[new(q)]); var b = new PetriTransition("b",0,()=>3,[new(q)],[new(r)]);
    var model = new PetriObjectModel([new(new("a",[p,q],[a])),new(new("b",[q,r],[b]))],1);
    model.Run(5); Check(r.Marking==1,"Shared token did not propagate");
});
Test("Priority and weighted resource", () => {
    var mem = new PetriPlace("memory",2); var a = new PetriPlace("a",2); var c = new PetriPlace("c",1);
    var ta = new PetriTransition("A",1,()=>5,[new(a),new(mem)],[new(mem)]);
    var tc = new PetriTransition("C",3,()=>5,[new(c),new(mem,2)],[new(mem,2)]);
    Engine(ta,tc).Run(1); Check(tc.Active==1 && ta.Active==0 && mem.Marking==0,"Priority or resource conflict");
});
Test("Zero delay", () => {
    var p = new PetriPlace("p",1); var q = new PetriPlace("q"); var t = new PetriTransition("instant",0,()=>0,[new(p)],[new(q)]);
    Engine(t).Run(1); Check(q.Marking==1,"Zero-delay output missing");
});
Test("No arrivals", () => { var r = new B14Model(new(100,0)).Run(); Check(r.MeanQueue==0 && r.Utilization==0 && r.MeanWait==null,"Empty system"); });
foreach (var strategy in Enum.GetValues<PriorityStrategy>()) Test($"B14 {strategy} invariants", () => {
    var r = new B14Model(new(10000,1,2,strategy,42)).Run(); Check(r.Classes.All(c=>c.Arrivals==c.Completed+c.WaitingAtEnd+c.BusyAtEnd),"Job balance"); Check(r.Utilization>=0 && r.Utilization<=1.00000001,"Utilization range");
});
Test("Seed reproducibility", () => { var p = new SimulationParameters(1000); Check(JsonSerializer.Serialize(new B14Model(p).Run())==JsonSerializer.Serialize(new B14Model(p).Run()),"Different same-seed results"); });
// Additional deterministic verification of the B14 scheduling assumptions.
foreach (var strategy in Enum.GetValues<PriorityStrategy>()) Test($"B14 {strategy} deterministic conflict", () => {
    var priorities = new SimulationParameters(Strategy: strategy).Priorities;
    int[][] expected = [[3,2,1],[2,3,1],[1,2,3],[2,1,3],[1,1,3]];
    Check(priorities.SequenceEqual(expected[(int)strategy-1]), "Wrong strategy mapping");
    var mem = new PetriPlace("memory",2);
    var queues = new[] {new PetriPlace("A",2),new PetriPlace("B",2),new PetriPlace("C",1)};
    var ts = Enumerable.Range(0,3).Select(i => new PetriTransition($"Service {i}", priorities[i],()=>5,[new(queues[i]),new(mem,i==2?2:1)],[new(mem,i==2?2:1)])).ToArray();
    Engine(ts).Run(1);
    int winner = strategy == PriorityStrategy.S1 ? 0 : strategy == PriorityStrategy.S2 ? 1 : 2;
    Check(ts[winner].Active == (winner==2?1:2) && ts.Where((_,i)=>i!=winner).All(t=>t.Active==0),"Incorrect priority choice");
});
Test("A and B can run simultaneously", () => {
    var mem = new PetriPlace("memory",2); var a = new PetriPlace("a",1); var b = new PetriPlace("b",1);
    var ta = new PetriTransition("A",2,()=>5,[new(a),new(mem)],[new(mem)]);
    var tb = new PetriTransition("B",1,()=>5,[new(b),new(mem)],[new(mem)]);
    Engine(ta,tb).Run(1); Check(ta.Active==1 && tb.Active==1 && mem.Marking==0,"A/B concurrency failed");
});
Test("C waits without preemption, then starts when all memory is free", () => {
    var mem = new PetriPlace("memory",2); var a = new PetriPlace("a",1); var b = new PetriPlace("b",1);
    var c = new PetriPlace("c"); var source = new PetriPlace("source",1);
    var ta = new PetriTransition("A",2,()=>5,[new(a),new(mem)],[new(mem)]);
    var tb = new PetriTransition("B",1,()=>8,[new(b),new(mem)],[new(mem)]);
    var tc = new PetriTransition("C",3,()=>10,[new(c),new(mem,2)],[new(mem,2)]);
    var arrival = new PetriTransition("arrival C",0,()=>1,[new(source)],[new(c)]);
    double start = -1; tc.OnStart += (_,f)=>start=f.Start;
    Engine(ta,tb,tc,arrival).Run(9);
    Check(start==8 && ta.Completed==1 && tb.Completed==1 && tc.Active==1 && mem.Marking==0,"C exclusion or nonpreemption failed");
});
Test("Blocked C does not reserve a free memory unit", () => {
    var mem = new PetriPlace("memory",2); var a = new PetriPlace("a",1); var b = new PetriPlace("b"); var c = new PetriPlace("c"); var source = new PetriPlace("source",1);
    var ta = new PetriTransition("A",2,()=>5,[new(a),new(mem)],[new(mem)]);
    var tb = new PetriTransition("B",1,()=>5,[new(b),new(mem)],[new(mem)]);
    var tc = new PetriTransition("C",3,()=>5,[new(c),new(mem,2)],[new(mem,2)]);
    var arrival = new PetriTransition("arrivals",0,()=>1,[new(source)],[new(b),new(c)]);
    Engine(ta,tb,tc,arrival).Run(2);
    Check(ta.Active==1 && tb.Active==1 && tc.Active==0 && c.Marking==1,"Unexpected memory reservation");
});
Test("Equal priority can choose either transition", () => {
    var winners = new HashSet<string>();
    for(int seed=1;seed<=100;seed++) {
        var mem = new PetriPlace("memory",1); var a = new PetriPlace("a",1); var b = new PetriPlace("b",1);
        var ta = new PetriTransition("A",1,()=>5,[new(a),new(mem)],[new(mem)]);
        var tb = new PetriTransition("B",1,()=>5,[new(b),new(mem)],[new(mem)]);
        var engine = new PetriObjectModel([new(new("processing",[mem,a,b],[ta,tb]))],seed);
        engine.Run(1); Check(ta.Active+tb.Active==1,"Conflict not resolved"); winners.Add(ta.Active==1?"A":"B");
    }
    Check(winners.Count==2,"Equal-priority choice is not variable");
});
Test("All due outputs precede inputs across objects", () => {
    var pa = new PetriPlace("source A",1); var pc = new PetriPlace("source C",1); var qa = new PetriPlace("queue A"); var qc = new PetriPlace("queue C"); var mem = new PetriPlace("memory",2);
    var aa = new PetriTransition("arrival A",0,()=>1,[new(pa)],[new(qa)]);
    var ac = new PetriTransition("arrival C",0,()=>1,[new(pc)],[new(qc)]);
    var sa = new PetriTransition("service A",1,()=>5,[new(qa),new(mem)],[new(mem)]);
    var sc = new PetriTransition("service C",3,()=>5,[new(qc),new(mem,2)],[new(mem,2)]);
    var engine = new PetriObjectModel([new(new("generator A",[pa,qa],[aa])),new(new("generator C",[pc,qc],[ac])),new(new("processing",[qa,qc,mem],[sa,sc]))],42);
    engine.Run(2); Check(sc.Active==1 && sa.Active==0 && qa.Marking==1,"Input occurred before all due outputs");
});
Test("Trace does not alter results", () => {
    var p = new SimulationParameters(1000,0.8,2,PriorityStrategy.S4,42);
    var expected = JsonSerializer.Serialize(new B14Model(p).Run());
    var m = new B14Model(p); using var writer = new StringWriter(); _ = new EventTrace(m,writer);
    Check(JsonSerializer.Serialize(m.Run())==expected,"Trace altered simulation");
    Check(writer.ToString().Contains(",Ein,") && writer.ToString().Contains(",Eout,") && writer.ToString().Contains(",Stable,"),"Missing trace phases");
});
Test("Reservation blocks new A/B but does not preempt", () => {
    var mem = new PetriPlace("memory",2); var a = new PetriPlace("a",1); var b = new PetriPlace("b"); var c = new PetriPlace("c"); var source = new PetriPlace("source",1);
    var ta = new PetriTransition("A",2,()=>5,[new(a),new(mem)],[new(mem)],[new(c)]);
    var tb = new PetriTransition("B",1,()=>5,[new(b),new(mem)],[new(mem)],[new(c)]);
    var tc = new PetriTransition("C",3,()=>5,[new(c),new(mem,2)],[new(mem,2)]);
    var arrival = new PetriTransition("arrivals",0,()=>1,[new(source)],[new(b),new(c)]);
    double start=-1; tc.OnStart += (_,f)=>start=f.Start;
    Engine(ta,tb,tc,arrival).Run(6);
    Check(ta.Completed==1 && tb.Started==0 && tc.Active==1 && start==5,"Reservation or nonpreemption failed");
});
foreach (var strategy in new[]{PriorityStrategy.S3,PriorityStrategy.S4,PriorityStrategy.S5}) Test($"Reservation {strategy} invariants", () => {
    var m=new B14Model(new SimulationParameters(10000,1,2,strategy,42){ReserveForC=true});
    foreach(var t in m.Services.Take(2)) t.OnStart += (_,_)=>Check(m.Queues[2].Marking==0,"A/B started with C waiting");
    var r=m.Run(); Check(r.Classes.All(c=>c.Arrivals==c.Completed+c.WaitingAtEnd+c.BusyAtEnd),"Job balance");
});
Test("Diagnostics do not change original statistics", () => {
    var p=new SimulationParameters(12345,1,2,PriorityStrategy.S2,42);
    var baseline=new B14Model(p).Run(); var m=new B14Model(p); var d=new RunDiagnostics(m,1000); var r=m.Run();
    Check(JsonSerializer.Serialize(baseline)==JsonSerializer.Serialize(r),"Observer changed result");
    var extra=d.Result();
    for(int i=0;i<3;i++) {
        var c=r.Classes[i]; var e=extra[i];
        Check(e.CohortArrivals==c.Arrivals && e.CohortWaitingAtEnd==c.WaitingAtEnd,"Cohort mismatch");
        Check(Math.Abs(e.MeanAccumulatedWait!.Value*c.Arrivals-c.MeanQueue*p.Horizon)<1e-5,"Queue area identity");
        Check(Math.Abs(e.MeanAccumulatedResidence!.Value*c.Arrivals-(c.MeanQueue+c.MeanBusy)*p.Horizon)<1e-5,"Residence area identity");
        Check(Math.Abs(d.Windows.Sum(w=>(w.End-w.Start)*w.MeanQueue[i])-c.MeanQueue*p.Horizon)<1e-5,"Window area identity");
    }
    Check(d.Windows.Count==13 && d.Windows.Last().End==p.Horizon,"Window coverage");
});
Test("Invalid reservation strategy rejected", () => {
    try { _=new B14Model(new SimulationParameters(Strategy:PriorityStrategy.S1){ReserveForC=true}); }
    catch(ArgumentException) { return; } throw new Exception("Invalid reservation accepted");
});
Console.WriteLine($"All {passed} tests passed.");
