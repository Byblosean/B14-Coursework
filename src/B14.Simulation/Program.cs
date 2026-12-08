using System.Globalization;
using System.Text.Json;
using System.Text.Json.Serialization;
using System.Text.Json.Nodes;
using B14.Simulation.Models;
using B14.Simulation.Statistics;

try
{
    var options = new Dictionary<string,string>(StringComparer.OrdinalIgnoreCase);
    for (int i = 0; i < args.Length; i += 2)
    {
        if (i + 1 >= args.Length || !args[i].StartsWith("--")) throw new ArgumentException("Expected --option value.");
        options.Add(args[i], args[i+1]);
    }
    var allowed = new HashSet<string>(new[]{"--time","--scale","--capacity","--strategy","--seed","--warmup","--lambda-a","--lambda-b","--lambda-c","--mu-a","--mu-b","--mu-c","--trace","--output","--reserve-c","--window"}, StringComparer.OrdinalIgnoreCase);
    foreach (var key in options.Keys) if (!allowed.Contains(key)) throw new ArgumentException($"Unknown option: {key}");
    string Get(string key, string fallback) => options.GetValueOrDefault(key, fallback);
    double D(string key, string fallback) => double.Parse(Get(key, fallback), CultureInfo.InvariantCulture);
    int I(string key, string fallback) => int.Parse(Get(key, fallback), CultureInfo.InvariantCulture);
    var p = new SimulationParameters(D("--time","10000"), D("--scale","1"), I("--capacity","2"), Enum.Parse<PriorityStrategy>(Get("--strategy","S1"), true), I("--seed","42"), D("--warmup","0"));
    // Optional overrides for verification. Defaults reproduce the original runs.
    p = p with {
        ReserveForC = bool.Parse(Get("--reserve-c","false")),
        ArrivalRates = [D("--lambda-a","0.2"), D("--lambda-b","0.07"), D("--lambda-c","0.06")],
        ServiceRates = [D("--mu-a","0.25"), D("--mu-b","0.2"), D("--mu-c","0.1")]
    };
    var model = new B14Model(p);
    var diagnostics = new RunDiagnostics(model, D("--window","0"));
    if (options.TryGetValue("--trace", out var tracePath))
        Directory.CreateDirectory(Path.GetDirectoryName(Path.GetFullPath(tracePath))!);
    using var traceWriter = tracePath is null ? null : new StreamWriter(tracePath);
    if (traceWriter is not null) _ = new EventTrace(model, traceWriter);
    var result = model.Run();
    var serializer = new JsonSerializerOptions { WriteIndented = true, Converters = { new JsonStringEnumConverter() } };
    var node = JsonSerializer.SerializeToNode(result, serializer)!.AsObject();
    node["ArrivalRates"] = JsonSerializer.SerializeToNode(p.ArrivalRates.Select(x=>x*p.Scale).ToArray());
    node["ServiceRates"] = JsonSerializer.SerializeToNode(p.ServiceRates);
    node["ReserveForC"] = p.ReserveForC;
    node["Diagnostics"] = JsonSerializer.SerializeToNode(diagnostics.Result());
    if (diagnostics.Windows.Count > 0) node["Windows"] = JsonSerializer.SerializeToNode(diagnostics.Windows);
    var json = node.ToJsonString(serializer);
    Console.WriteLine(json);
    if (options.TryGetValue("--output", out var path)) { Directory.CreateDirectory(Path.GetDirectoryName(Path.GetFullPath(path))!); File.WriteAllText(path, json); }
    return 0;
}
catch (Exception ex) { Console.Error.WriteLine(ex); return 1; }
