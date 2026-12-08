"""Run the V2 supplementary study from the existing .NET 8 project.
No third-party Python dependencies. Resumable, preserves all original data.
"""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED
import argparse, csv, hashlib, json, math, os, subprocess, zipfile

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'results/v2'
RUNS = OUT / 'runs'
DLL = ROOT / 'src/B14.Simulation/bin/Release/net8.0/B14.Simulation.dll'
STRATEGIES = [f'S{i}' for i in range(1, 6)]
BASE_L = [.2, .07, .06]
BASE_M = [.25, .2, .1]

def write_json(path, obj):
    tmp = path.with_suffix(path.suffix + '.tmp')
    tmp.write_text(json.dumps(obj, ensure_ascii=False, separators=(',', ':'), allow_nan=False), encoding='utf-8')
    tmp.replace(path)

def invoke(args):
    p = subprocess.run(['dotnet', str(DLL), *map(str,args)], cwd=ROOT, capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode: raise RuntimeError(f'Command failed: {args}\n{p.stderr}\n{p.stdout}')
    return json.loads(p.stdout)

def run_args(p):
    a=['--time',p['horizon'],'--scale',p['scale'],'--capacity',p['capacity'],'--strategy',p['strategy'],'--seed',p['seed'],'--reserve-c',str(p['reserve']).lower(),'--window',p['window']]
    for i,k in enumerate('abc'): a += [f'--lambda-{k}',p['lambda'][i],f'--mu-{k}',p['mu'][i]]
    return a

def plan():
    rows=[]
    def add(phase,case,scale,strategy,seed,horizon=40000,capacity=2,reserve=False,window=0,la=None,mu=None):
        rows.append(dict(id=f'{len(rows)+1:05d}',phase=phase,case=case,scale=scale,strategy=strategy,seed=seed,horizon=horizon,capacity=capacity,reserve=reserve,window=window,**{'lambda':la or BASE_L,'mu':mu or BASE_M}))
    # Common seeds within and across the two disciplines. One trajectory gives 120 windows.
    for k in [.5,.7,.725,.75,.775,.8,.825,.85,.875,1,1.2]:
        for s in STRATEGIES:
            for seed in range(4001,4031): add('Critical','baseline',k,s,seed,horizon=120000,window=1000)
    for k in [.7,.775,.8,.825,.85,1]:
        for s in STRATEGIES[2:]:
            for seed in range(4001,4031): add('Reservation','reserve',k,s,seed,horizon=120000,reserve=True,window=1000)
    # One-factor-at-a-time, all strategies, paired baseline at k=.5.
    cases=[('Base',BASE_L,BASE_M)]
    for i,k in enumerate('ABC'):
        la=BASE_L.copy(); la[i]*=1.5; cases.append((f'Lambda{k}Up',la,BASE_M))
        mu=BASE_M.copy(); mu[i]*=.8; cases.append((f'Mu{k}Down',BASE_L,mu))
    for case,la,mu in cases:
        for s in STRATEGIES:
            for seed in range(5001,5031): add('Sensitivity',case,.5,s,seed,la=la,mu=mu)
    # Match the original capacity experiment seeds, horizon, and all strategies.
    for s in STRATEGIES:
        for seed in range(1001,1081): add('Capacity5','baseline',1,s,seed,capacity=5)
    return rows

def close(a,b): return math.isclose(a,b,rel_tol=1e-10,abs_tol=1e-8)
def validate(p,r):
    for key,value in [('Horizon',p['horizon']),('Warmup',0),('Seed',p['seed']),('Scale',p['scale']),('Capacity',p['capacity']),('Strategy',p['strategy']),('ReserveForC',p['reserve'])]:
        if r[key]!=value: raise ValueError(f'{p["id"]}: {key} mismatch')
    if not all(close(x,y*p['scale']) for x,y in zip(r['ArrivalRates'],p['lambda'])) or not all(close(x,y) for x,y in zip(r['ServiceRates'],p['mu'])): raise ValueError('Rate mismatch')
    if not 0<=r['Utilization']<=1+1e-9: raise ValueError('Utilization out of range')
    if not close(sum(c['MeanQueue'] for c in r['Classes']),r['MeanQueue']): raise ValueError('Queue sum mismatch')
    for c,d in zip(r['Classes'],r['Diagnostics']):
        n=c['Arrivals']; h=r['Horizon']
        if c['Class']!=d['Class'] or n!=c['Completed']+c['WaitingAtEnd']+c['BusyAtEnd'] or n!=d['CohortArrivals'] or c['WaitingAtEnd']!=d['CohortWaitingAtEnd']: raise ValueError('Conservation failed')
        if n and (not close(d['MeanAccumulatedWait']*n,c['MeanQueue']*h) or not close(d['MeanAccumulatedResidence']*n,(c['MeanQueue']+c['MeanBusy'])*h)): raise ValueError('Area identity failed')
    if p['window']:
        w=r['Windows']; h=p['horizon']; dt=p['window']
        if len(w)!=math.ceil(h/dt): raise ValueError('Window count mismatch')
        for j,v in enumerate(w):
            if v['Start']!=j*dt or v['End']!=min((j+1)*dt,h): raise ValueError('Window bounds mismatch')
        for i,c in enumerate(r['Classes']):
            if not close(sum((v['End']-v['Start'])*v['MeanQueue'][i] for v in w),c['MeanQueue']*h): raise ValueError('Window area mismatch')

def one(p):
    path=RUNS/(p['id']+'.json')
    if path.exists():
        data=json.loads(path.read_text(encoding='utf-8'))
        if data['plan']!=p: raise ValueError(f'Plan mismatch: {path}')
        validate(p,data['result']); return False
    r=invoke(run_args(p)); validate(p,r); write_json(path,{'plan':p,'result':r}); return True

def replay():
    # Original measured data, not regenerated expected values.
    expected=ROOT/'experiments/v2_replay_reference.csv'
    fields={'Queue':'MeanQueue','Wait':'MeanWait','Residence':'MeanResidence','Utilization':'Utilization'}
    cf={'Arrivals':'Arrivals','Completed':'Completed','Queue':'MeanQueue','Wait':'MeanWait','Residence':'MeanResidence','Service':'MeanService','WaitingAtEnd':'WaitingAtEnd','BusyAtEnd':'BusyAtEnd','MeanBusy':'MeanBusy','WaitSamples':'WaitSamples','ResidenceSamples':'ResidenceSamples'}
    checks=[]
    def compare(x,y):
        if y=='': return x is None
        return x is not None and close(float(x),float(y.replace(',','.')))
    with expected.open(encoding='utf-8-sig',newline='') as f:
        for row in csv.DictReader(f):
            r=invoke(['--time',row['Horizon'],'--scale',row['Scale'],'--capacity',row['Capacity'],'--strategy',row['Strategy'],'--seed',row['Seed']])
            for old,new in fields.items():
                if not compare(r[new],row[old]): raise ValueError(f'Replay mismatch {row["Strategy"]}/{row["Scale"]}: {old}')
            for c in r['Classes']:
                for old,new in cf.items():
                    if not compare(c[new],row[c['Class']+'_'+old]): raise ValueError(f'Replay mismatch {row["Strategy"]}/{row["Scale"]}: {c["Class"]}_{old}')
            checks.append(dict(strategy=row['Strategy'],scale=row['Scale'],seed=row['Seed'],status='PASS'))
    if len(checks)!=40: raise ValueError('Replay reference incomplete')
    write_json(OUT/'replay_checks.json',checks)

def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--workers',type=int,default=min(4,os.cpu_count() or 1)); ap.add_argument('--verify-only',action='store_true'); a=ap.parse_args()
    if a.workers<1: ap.error('workers must be positive')
    OUT.mkdir(parents=True,exist_ok=True); RUNS.mkdir(exist_ok=True)
    tests=subprocess.run(['dotnet','run','--project','tests/B14.Tests','-c','Release'],cwd=ROOT,capture_output=True,text=True,encoding='utf-8',errors='replace')
    (OUT/'tests.txt').write_text(tests.stdout+'\n'+tests.stderr,encoding='utf-8'); print(tests.stdout,flush=True)
    if tests.returncode or 'All 29 tests passed.' not in tests.stdout: raise RuntimeError('Tests failed or count differs. See results/v2/tests.txt')
    invalid=subprocess.run(['dotnet',str(DLL),'--stratgey','S1'],cwd=ROOT,capture_output=True,text=True,encoding='utf-8',errors='replace')
    if invalid.returncode==0 or 'Unknown option' not in invalid.stderr: raise RuntimeError('Unknown CLI option was not rejected')
    (OUT/'cli_check.txt').write_text('PASS: unknown CLI option rejected\n',encoding='utf-8')
    replay(); print('40 original runs reproduced.',flush=True)
    for s in STRATEGIES[2:]:
        r=invoke(['--time',300,'--strategy',s,'--seed',42,'--reserve-c','true','--trace',OUT/f'trace_reserve_{s}.csv'])
        write_json(OUT/f'trace_reserve_{s}.json',r)
    if a.verify_only: return
    rows=plan(); assert len(rows)==3640
    # Reject mixing different source or experiment plans in a resumed directory.
    source_hash=hashlib.sha256()
    for f in sorted((ROOT/'src/B14.Simulation').rglob('*.cs')):
        if 'obj' not in f.parts and 'bin' not in f.parts: source_hash.update(str(f.relative_to(ROOT)).encode()); source_hash.update(f.read_bytes())
    manifest={'source_sha256':source_hash.hexdigest(),'plan_sha256':hashlib.sha256(json.dumps(rows,sort_keys=True).encode()).hexdigest(),'count':len(rows),'dotnet':subprocess.check_output(['dotnet','--version'],text=True).strip()}
    mp=OUT/'manifest.json'
    if mp.exists() and json.loads(mp.read_text())!=manifest: raise RuntimeError('Source, SDK or plan changed. Rename results/v2 before restarting.')
    write_json(mp,manifest); write_json(OUT/'plan.json',rows)
    print(f'Starting/resuming {len(rows)} supplementary runs ({a.workers} workers).',flush=True)
    pool=ThreadPoolExecutor(max_workers=a.workers)
    pending=set(); it=iter(rows); done_count=0
    try:
        for _ in range(a.workers):
            p=next(it,None)
            if p is not None: pending.add(pool.submit(one,p))
        while pending:
            done,pending=wait(pending,return_when=FIRST_COMPLETED)
            for f in done:
                f.result(); done_count+=1
                if done_count%50==0 or done_count==len(rows): print(f'{done_count}/{len(rows)} verified',flush=True)
                p=next(it,None)
                if p is not None: pending.add(pool.submit(one,p))
    finally:
        pool.shutdown(wait=True,cancel_futures=True)
    paths=sorted(RUNS.glob('*.json'))
    if len(paths)!=len(rows): raise RuntimeError('Unexpected number of run files')
    dest=ROOT/'results/v2_evidence.zip'; tmp=dest.with_suffix('.tmp')
    with zipfile.ZipFile(tmp,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for f in sorted(OUT.rglob('*')):
            if f.is_file() and not f.name.endswith('.tmp'): z.write(f,f.relative_to(OUT))
    tmp.replace(dest); print(f'Complete: {dest}',flush=True)
if __name__=='__main__': main()
