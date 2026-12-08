"""Reconstruct the original experimental plan from the saved protocol.
Run from the coursework root after building the .NET 8 project.
Writes a separate directory; does not overwrite original evidence.
"""
from pathlib import Path
import csv, json, subprocess
root = Path.cwd()
protocol = root / 'analysis/tables/experiment_protocol.csv'
dll = root / 'src/B14.Simulation/bin/Release/net8.0/B14.Simulation.dll'
out = root / 'results/reproduced'
out.mkdir(parents=True, exist_ok=True)
files = {'Pilot': 'pilot.csv', 'PilotExtended': 'pilot_extended.csv',
         'Main': 'main_experiment.csv', 'Additional': 'additional_experiment.csv',
         'Precision': 'final_experiment.csv', 'Warmup': 'final_experiment.csv',
         'Capacity': 'final_experiment.csv'}
writers, handles = {}, []
try:
    with protocol.open(encoding='utf-8-sig') as stream:
        for plan in csv.DictReader(stream):
            phase = plan['Phase']
            first, last = int(plan['SeedFirst']), int(plan['SeedLast'])
            assert last-first+1 == int(plan['N'])
            for seed in range(first, last+1):
                args = ['dotnet', str(dll), '--seed', str(seed),
                        '--time', plan['Horizon'], '--warmup', plan['Warmup'],
                        '--capacity', plan['Capacity'], '--scale', plan['Scale'],
                        '--strategy', plan['Strategy']]
                r = json.loads(subprocess.check_output(args, text=True))
                row = dict(Strategy=r['Strategy'], Scale=r['Scale'], Seed=seed,
                           Horizon=r['Horizon'], Warmup=r['Warmup'],
                           Capacity=r['Capacity'], Queue=r['MeanQueue'],
                           Wait=r['MeanWait'], Residence=r['MeanResidence'],
                           Utilization=r['Utilization'])
                if phase.startswith('Pilot'):
                    row['Start'], row['End'] = row.pop('Warmup'), row.pop('Horizon')
                    row.pop('Capacity')
                    for c in r['Classes']:
                        row['Queue'+c['Class']] = c['MeanQueue']
                else:
                    fields = {'Arrivals':'Arrivals','Completed':'Completed',
                              'Queue':'MeanQueue','Wait':'MeanWait',
                              'Residence':'MeanResidence','Service':'MeanService',
                              'WaitingAtEnd':'WaitingAtEnd','BusyAtEnd':'BusyAtEnd',
                              'MeanBusy':'MeanBusy','WaitSamples':'WaitSamples',
                              'ResidenceSamples':'ResidenceSamples'}
                    for c in r['Classes']:
                        for key, value in fields.items():
                            row[c['Class']+'_'+key] = c[value]
                    if phase in ('Precision','Warmup','Capacity'):
                        row = {'Phase':phase, **row}
                name = files[phase]
                if name not in writers:
                    h = (out/name).open('w', newline='', encoding='utf-8')
                    handles.append(h)
                    writers[name] = csv.DictWriter(h, fieldnames=list(row))
                    writers[name].writeheader()
                writers[name].writerow(row)
finally:
    for h in handles:
        h.close()
