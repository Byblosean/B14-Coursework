$ErrorActionPreference = 'Stop'
Push-Location (Join-Path $PSScriptRoot '..')
try {
    $out = 'results/verification'
    New-Item -ItemType Directory -Path $out -Force | Out-Null
    dotnet run --project tests/B14.Tests -c Release | Tee-Object -FilePath "$out/tests.txt"
    if ($LASTEXITCODE -ne 0) { throw 'Tests failed' }
    $dll = 'src/B14.Simulation/bin/Release/net8.0/B14.Simulation.dll'
    function Invoke-Model([string[]]$arguments) {
        $json = dotnet $dll @arguments
        if ($LASTEXITCODE -ne 0) { throw "Simulation failed: $arguments" }
        return (($json -join "`n") | ConvertFrom-Json)
    }

    # Reproduce the previously saved original run without changing the old file.
    $replay = Invoke-Model -arguments @('--time','10000','--strategy','S1','--seed','42','--output',"$out/replay.json")
    if (Test-Path 'results/first_run.json') {
        $original = Get-Content 'results/first_run.json' -Raw | ConvertFrom-Json
        foreach ($name in @('ArrivalRates','ServiceRates','ReserveForC','Diagnostics','Windows')) { $replay.PSObject.Properties.Remove($name); $original.PSObject.Properties.Remove($name) }
        if (($original | ConvertTo-Json -Depth 10 -Compress) -cne ($replay | ConvertTo-Json -Depth 10 -Compress)) {
            throw 'Original run and replay differ. Do not proceed until investigated.'
        }
        'PASS: replay matches original first_run.json' | Set-Content "$out/replay_check.txt"
    } else {
        'Original first_run.json not found; comparison not performed.' | Set-Content "$out/replay_check.txt"
    }

    foreach ($s in @('S1','S2','S3','S4','S5')) {
        $null = Invoke-Model -arguments @('--time','300','--strategy',$s,'--seed','42','--trace',"$out/trace_$s.csv",'--output',"$out/trace_$s.json")
    }

    # Isolated classes: exact stationary M/M/2 (A,B) or M/M/1 (C).
    # Mixed cases: vary one input rate at a time around a stable low-load baseline.
    # Columns: name, lambda A/B/C, mu A/B/C, number of independent replications.
    $plan = @(
        @('OnlyA','0.2','0','0','0.25','0.2','0.1',20),
        @('OnlyB','0','0.07','0','0.25','0.2','0.1',20),
        @('OnlyC','0','0','0.06','0.25','0.2','0.1',20),
        @('MixedBase','0.1','0.035','0.03','0.25','0.2','0.1',10),
        @('LambdaAUp','0.15','0.035','0.03','0.25','0.2','0.1',10),
        @('LambdaBUp','0.1','0.0525','0.03','0.25','0.2','0.1',10),
        @('LambdaCUp','0.1','0.035','0.045','0.25','0.2','0.1',10),
        @('MuADown','0.1','0.035','0.03','0.2','0.2','0.1',10),
        @('MuBDown','0.1','0.035','0.03','0.25','0.16','0.1',10),
        @('MuCDown','0.1','0.035','0.03','0.25','0.2','0.08',10)
    )
    & {
        foreach ($case in $plan) {
            $name,$la,$lb,$lc,$ma,$mb,$mc,$n = $case
            Write-Host "Verification: $name ($n runs)"
            foreach ($seed in (3001..(3000+[int]$n))) {
                $r = Invoke-Model -arguments @('--time','100000','--warmup','10000','--strategy','S1','--seed',"$seed",'--lambda-a',$la,'--lambda-b',$lb,'--lambda-c',$lc,'--mu-a',$ma,'--mu-b',$mb,'--mu-c',$mc)
                $row = [ordered]@{
                    Scenario=$name; Seed=$seed; Horizon=$r.Horizon; Warmup=$r.Warmup; Capacity=$r.Capacity; Strategy=$r.Strategy
                    LambdaA=$la; LambdaB=$lb; LambdaC=$lc; MuA=$ma; MuB=$mb; MuC=$mc
                    Queue=$r.MeanQueue; Wait=$r.MeanWait; Residence=$r.MeanResidence; Utilization=$r.Utilization
                }
                foreach ($c in $r.Classes) {
                    $k=$c.Class
                    foreach ($prop in @('Arrivals','Completed','WaitingAtEnd','BusyAtEnd','MeanQueue','MeanBusy','WaitSamples','MeanWait','ResidenceSamples','MeanResidence','MeanService')) {
                        $row["${k}_$prop"]=$c.$prop
                    }
                }
                [PSCustomObject]$row
            }
        }
    } | Export-Csv "$out/verification_runs.csv" -NoTypeInformation
    $count = (Import-Csv "$out/verification_runs.csv").Count
    if ($count -ne 130) { throw "Expected 130 runs, got $count" }
    Compress-Archive -Path "$out/*" -DestinationPath 'results/verification_evidence.zip' -Force
    Write-Host "Completed: $count verification runs. Upload results/verification_evidence.zip"
} finally { Pop-Location }
