"""Audit and analyze B14 V2 evidence. Python 3.10+, numpy, pandas, scipy, matplotlib.
Usage: python analyze_v2.py --evidence PATH --original PATH (directory with main_experiment.csv and final_experiment.csv).
All confidence intervals are nominal t intervals over independent seeds; paired differences use common seeds.
"""
import argparse, hashlib, json, math, zipfile, io
from pathlib import Path
import numpy as np
import pandas as pd
from scipy import stats
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

ROOT=Path(__file__).resolve().parent
T=ROOT/'tables'; F=ROOT/'figures'; T.mkdir(exist_ok=True); F.mkdir(exist_ok=True)
CL='ABC'; STR=[f'S{i}' for i in range(1,6)]
def close(a,b): return np.allclose(a,b,rtol=1e-10,atol=1e-7)
def ci(x):
    x=pd.Series(x).dropna().astype(float); n=len(x); m=x.mean(); sd=x.std(); h=stats.t.ppf(.975,n-1)*sd/np.sqrt(n) if n>1 else np.nan
    return {'n':n,'mean':m,'sd':sd,'lo':m-h,'hi':m+h,'half':h}
def write(df,name): df.to_csv(T/(name+'.csv'),index=False,encoding='utf-8-sig')
def summarize(df,keys,metrics,name):
    rows=[]
    for key,g in df.groupby(keys,sort=True):
        if not isinstance(key,tuple): key=(key,)
        for m in metrics: rows.append(dict(zip(keys,key))|{'metric':m}|ci(g[m]))
    out=pd.DataFrame(rows);write(out,name);return out

def load(evidence):
    rows=[]; windows=[]; trace=[]; residuals={'wait_area':0.,'residence_area':0.,'window_queue_area':0.,'window_busy_area':0.,'utilization':0.}
    with zipfile.ZipFile(evidence) as z:
        assert z.testzip() is None
        plan=json.loads(z.read('plan.json')); manifest=json.loads(z.read('manifest.json'))
        assert len(plan)==manifest['count']==3640
        assert hashlib.sha256(json.dumps(plan,sort_keys=True).encode()).hexdigest()==manifest['plan_sha256']
        assert len({p['id'] for p in plan})==3640
        assert set(z.namelist())=={'manifest.json','plan.json','tests.txt','cli_check.txt','replay_checks.json'}|{f'runs/{p["id"]}.json' for p in plan}|{f'trace_reserve_{s}.{ext}' for s in STR[2:] for ext in ['csv','json']}
        assert 'All 29 tests passed.' in z.read('tests.txt').decode('utf-8-sig')
        assert 'PASS' in z.read('cli_check.txt').decode('utf-8-sig')
        replay=json.loads(z.read('replay_checks.json'));assert len(replay)==40 and all(x['status']=='PASS' for x in replay) and len({(x['scale'],x['strategy']) for x in replay})==40
        for p in plan:
            d=json.loads(z.read(f'runs/{p["id"]}.json'));r=d['result'];assert d['plan']==p
            for k,v in [('Horizon',p['horizon']),('Warmup',0),('Seed',p['seed']),('Scale',p['scale']),('Capacity',p['capacity']),('Strategy',p['strategy']),('ReserveForC',p['reserve'])]: assert r[k]==v
            assert close(r['ArrivalRates'],np.array(p['lambda'])*p['scale']) and close(r['ServiceRates'],p['mu'])
            h=r['Horizon']; cap=r['Capacity']; cs=r['Classes']; ds=r['Diagnostics']; ws=r.get('Windows') or []
            assert [c['Class'] for c in cs]==list(CL)==[c['Class'] for c in ds]
            assert close(sum(c['MeanQueue'] for c in cs),r['MeanQueue'])
            util=sum(c['MeanBusy']*w for c,w in zip(cs,[1,1,cap]))/cap
            residuals['utilization']=max(residuals['utilization'],abs(util-r['Utilization']));assert close(util,r['Utilization']) and 0<=util<=1+1e-9
            assert cs[0]['BusyAtEnd']+cs[1]['BusyAtEnd']+cap*cs[2]['BusyAtEnd']<=cap
            n=sum(c['Arrivals'] for c in cs); done=sum(c['Completed'] for c in cs)
            row={k:p[k] for k in ['id','phase','case','scale','strategy','seed','horizon','capacity','reserve']}
            row|=dict(Queue=r['MeanQueue'],Wait=r['MeanWait'],Residence=r['MeanResidence'],Utilization=r['Utilization'],Arrivals=n,Completed=done,CompletionPct=100*done/n,EndWaiting=sum(c['WaitingAtEnd'] for c in cs),EndBusy=sum(c['BusyAtEnd'] for c in cs),AccumWait=r['MeanQueue']*h/n,AccumResidence=(r['MeanQueue']+sum(c['MeanBusy'] for c in cs))*h/n)
            for i,(c,dg) in enumerate(zip(cs,ds)):
                a=c['Arrivals'];q=c['WaitingAtEnd'];b=c['BusyAtEnd'];co=c['Completed']; prefix=CL[i]+'_'
                assert a==q+b+co==dg['CohortArrivals'] and q==dg['CohortWaitingAtEnd']
                assert c['WaitSamples']==co+b and c['ResidenceSamples']==co
                assert dg['MaxQueue']>=q and dg['MaxQueue']>=c['MeanQueue']-1e-9
                for m,target in [('wait_area',c['MeanQueue']*h),('residence_area',(c['MeanQueue']+c['MeanBusy'])*h)]:
                    val=dg['MeanAccumulatedWait' if m=='wait_area' else 'MeanAccumulatedResidence']*a
                    residuals[m]=max(residuals[m],abs(val-target));assert close(val,target)
                assert (dg['MeanWaitingAgeAtEnd'] is None)==(q==0)
                if q: assert 0<=dg['MeanWaitingAgeAtEnd']<=dg['MaxWaitingAgeAtEnd']<=h
                row|={prefix+k:v for k,v in dict(Lambda=r['ArrivalRates'][i],Mu=r['ServiceRates'][i],Arrivals=a,Completed=co,CompletionPct=100*co/a,EndWaiting=q,EndBusy=b,Queue=c['MeanQueue'],Wait=c['MeanWait'],Residence=c['MeanResidence'],Service=c['MeanService'],MaxQueue=dg['MaxQueue'],WaitingAge=dg['MeanWaitingAgeAtEnd'],MaxWaitingAge=dg['MaxWaitingAgeAtEnd'],AccumWait=dg['MeanAccumulatedWait'],AccumResidence=dg['MeanAccumulatedResidence']).items()}
            row['MinClassCompletionPct']=min(row[c+'_CompletionPct'] for c in CL)
            rows.append(row)
            if p['window']:
                assert len(ws)==h/p['window']; prevA=np.zeros(3);prevD=np.zeros(3)
                for j,w in enumerate(ws):
                    assert w['Start']==j*p['window'] and w['End']==(j+1)*p['window']
                    assert all(x>=0 for x in w['MeanQueue']+w['MeanBusy']+w['WaitingAtEnd'])
                    a=np.array(w['ArrivalsAtEnd']);d=np.array(w['CompletedAtEnd']);q=np.array(w['WaitingAtEnd']);b=a-d-q
                    assert (a>=prevA).all() and (d>=prevD).all() and (b>=0).all() and b@[1,1,cap]<=cap
                    prevA=a;prevD=d
                    assert np.array(w['MeanBusy'])@[1,1,cap]<=cap+1e-8
                    windows.append({k:row[k] for k in ['id','phase','scale','strategy','seed','reserve']}|dict(Start=w['Start'],End=w['End'],Queue=sum(w['MeanQueue']),EndWaiting=sum(q),Arrivals=sum(a),Completed=sum(d),**{f'{c}_{m}':v[i] for m,v in [('Queue',w['MeanQueue']),('EndWaiting',q),('Arrivals',a),('Completed',d)] for i,c in enumerate(CL)}))
                for i,c in enumerate(cs):
                    for m,key in [('queue','MeanQueue'),('busy','MeanBusy')]:
                        val=sum((w['End']-w['Start'])*w[key][i] for w in ws); target=c[key]*h
                        residuals[f'window_{m}_area']=max(residuals[f'window_{m}_area'],abs(val-target));assert close(val,target)
            else: assert not ws
        for s in STR[2:]:
            t=pd.read_csv(io.BytesIO(z.read(f'trace_reserve_{s}.csv')));pr={'S3':[1,2,3],'S4':[2,1,3],'S5':[1,1,3]}[s]
            assert t.Sequence.tolist()==list(range(1,len(t)+1)) and t.Time.is_monotonic_increasing
            assert ((t.FreeMemory+t.BusyA+t.BusyB+2*t.BusyC)==2).all()
            for c in CL: assert (t['Arrived'+c]==t['Done'+c]+t['Queue'+c]+t['Busy'+c]).all()
            assert not ((t.BusyC>0)&((t.BusyA+t.BusyB)>0)).any()
            assert not t.loc[t.Phase=='Stable',['EnabledA','EnabledB','EnabledC']].to_numpy().any()
            assert not t.loc[t.QueueC>0,['EnabledA','EnabledB']].to_numpy().any()
            for j in t.index[(t.Phase=='Ein')&(t.Object=='Processing system')]:
                prev=t.loc[j-1];en=[pr[i] for i,c in enumerate(CL) if prev['Enabled'+c]];c=t.loc[j,'Transition'][-1]
                assert prev['Enabled'+c] and t.loc[j,'Priority']==max(en)
                if c!='C': assert prev.QueueC==0
            for _,g in t.groupby('Time'):
                seq=g.Phase.tolist();assert not ('Ein' in seq and 'Eout' in seq and max(i for i,x in enumerate(seq) if x=='Eout')>min(i for i,x in enumerate(seq) if x=='Ein'))
            trace.append(dict(Strategy=s,Rows=len(t),ReservedStableStates=int(((t.Phase=='Stable')&(t.QueueC>0)&(t.FreeMemory==1)&((t.QueueA+t.QueueB)>0)).sum()),CStarts=int(((t.Phase=='Ein')&(t.Transition=='Service C')).sum()),Violations=0))
    df=pd.DataFrame(rows);w=pd.DataFrame(windows)
    assert not df.duplicated(['phase','case','scale','strategy','seed','capacity','reserve']).any()
    assert df.phase.value_counts().to_dict()=={'Critical':1650,'Sensitivity':1050,'Reservation':540,'Capacity5':400}
    assert len(w)==262800
    write(pd.DataFrame(trace),'reservation_trace_audit')
    audit=dict(manifest=manifest,runs=len(df),windows=len(w),phase_counts=df.phase.value_counts().to_dict(),trace=trace,maximum_absolute_residuals=residuals,tests_passed=29,replay_passed=40)
    (T/'audit.json').write_text(json.dumps(audit,indent=2),encoding='utf-8');write(df,'run_metrics');return df,w

def old_capacity(original):
    m=pd.read_csv(original/'main_experiment.csv',decimal=',');m.Scale=m.Scale.astype(float);m=m[m.Scale==1].copy();m['Capacity']=2
    f=pd.read_csv(original/'final_experiment.csv',decimal=',');f.Scale=f.Scale.astype(float);f=f[f.Phase=='Capacity'].copy() if 'Phase' in f else f[(f.Capacity>2)&(f.Warmup==0)]
    if len(f)!=1200: f=f[(f.Capacity>2)&(f.Warmup==0)]
    assert len(m)==400 and len(f)==1200
    old=pd.concat([m,f]);old=old.rename(columns={'Capacity':'capacity','Strategy':'strategy','Seed':'seed'})
    old['CompletionPct']=100*sum(old[c+'_Completed'] for c in CL)/sum(old[c+'_Arrivals'] for c in CL)
    old['AccumWait']=old.Queue*old.Horizon/sum(old[c+'_Arrivals'] for c in CL)
    for c in CL: old[c+'_CompletionPct']=100*old[c+'_Completed']/old[c+'_Arrivals']
    old['MinClassCompletionPct']=old[[c+'_CompletionPct' for c in CL]].min(axis=1)
    return old

def paired(a,b,metrics,keys):
    j=a.merge(b,on='seed',suffixes=('_a','_b'),validate='one_to_one');assert len(j)==len(a)==len(b)
    return [keys|{'metric':m,'baseline_mean':j[m+'_a'].mean(),'modified_mean':j[m+'_b'].mean()}|ci(j[m+'_b']-j[m+'_a']) for m in metrics]

def savefig(name):
    plt.tight_layout();plt.savefig(F/(name+'.png'),dpi=220,bbox_inches='tight');plt.savefig(F/(name+'.svg'),bbox_inches='tight');plt.close()

def analyze(df,w,original):
    metrics=['Queue','Wait','Residence','Utilization','CompletionPct','MinClassCompletionPct','AccumWait','AccumResidence','EndWaiting']+[c+'_'+m for c in CL for m in ['Queue','Wait','CompletionPct','AccumWait','WaitingAge','MaxQueue']]
    critical=df[df.phase=='Critical'];res=df[df.phase=='Reservation'];sens=df[df.phase=='Sensitivity'];cap5=df[df.phase=='Capacity5']
    summarize(critical,['scale','strategy'],metrics,'critical_summary');summarize(res,['scale','strategy'],metrics,'reservation_summary');summarize(sens,['case','strategy'],metrics,'sensitivity_summary')
    # Late-window slopes per trajectory, not treating serial windows as independent observations.
    slopes=[];warm=[];horiz=[]
    for key,g in w.groupby(['phase','scale','strategy','seed']):
        g=g.sort_values('End'); late=g[g.Start>=60000];r=dict(zip(['phase','scale','strategy','seed'],key))
        slopes.append(r|{m:np.polyfit(late.End/1000,late[m],1)[0] for m in ['Queue']+[c+'_Queue' for c in CL]})
        for end in [10000,40000,80000,120000]:
            a=g[g.End<=end]; last=a.iloc[-1];horiz.append(r|dict(Horizon=end,Queue=a.Queue.mean(),AccumWait=a.Queue.mean()*end/last.Arrivals,CompletionPct=100*last.Completed/last.Arrivals,EndWaiting=last.EndWaiting,**{c+'_CompletionPct':100*last[c+'_Completed']/last[c+'_Arrivals'] for c in CL}))
        for t0 in [0,5000,10000,20000,40000,60000]: warm.append(r|dict(Warmup=t0,Queue=g.loc[g.Start>=t0,'Queue'].mean()))
    sl=pd.DataFrame(slopes);write(sl,'late_slopes_per_seed');summarize(sl,['phase','scale','strategy'],['Queue']+[c+'_Queue' for c in CL],'late_slope_summary')
    h=pd.DataFrame(horiz);summarize(h,['phase','scale','strategy','Horizon'],['Queue','AccumWait','CompletionPct','EndWaiting']+[c+'_CompletionPct' for c in CL],'horizon_summary')
    warm=pd.DataFrame(warm);summarize(warm,['phase','scale','strategy','Warmup'],['Queue'],'warmup_sensitivity')
    # Welch-style smoothing of cross-replication mean of interval queue (centered 11-window MA).
    tr=w.groupby(['phase','scale','strategy','End'],as_index=False)[['Queue']+[c+'_Queue' for c in CL]].mean()
    tr['SmoothedQueue']=tr.groupby(['phase','scale','strategy']).Queue.transform(lambda x:x.rolling(11,center=True,min_periods=1).mean());write(tr,'mean_trajectories')
    # Operational screen, not a proof of stationarity. 20% band around late reference; require >=90% of subsequent interior smoothed windows in band and <=10% mean difference.
    screen=[]
    for key,g in tr.groupby(['phase','scale','strategy']):
        ref=g.loc[g.End>60000,'Queue'].mean();eligible=g[g.End<=115000]; chosen=None
        for t0 in [0,5000,10000,15000,20000,30000,40000]:
            after=eligible[eligible.End>t0]; within=(abs(after.SmoothedQueue-ref)<=.2*ref).mean(); diff=abs(g.loc[g.End>t0,'Queue'].mean()-ref)/ref
            if within>=.9 and diff<=.1:chosen=t0;break
        screen.append(dict(zip(['phase','scale','strategy'],key))|dict(LateReference=ref,FirstPassingCutoff=chosen,ScreenPassed=chosen is not None))
    write(pd.DataFrame(screen),'warmup_screen')
    rows=[]
    for (k,s),g in res.groupby(['scale','strategy']): rows+=paired(critical[(critical.scale==k)&(critical.strategy==s)],g,metrics[:9]+[c+'_'+m for c in CL for m in ['Queue','CompletionPct','AccumWait']],dict(scale=k,strategy=s))
    write(pd.DataFrame(rows),'reservation_paired')
    rows=[]
    for (case,s),g in sens[sens.case!='Base'].groupby(['case','strategy']): rows+=paired(sens[(sens.case=='Base')&(sens.strategy==s)],g,metrics[:9]+[c+'_Queue' for c in CL],dict(case=case,strategy=s))
    write(pd.DataFrame(rows),'sensitivity_paired')
    old=old_capacity(original); cap=pd.concat([old,cap5],ignore_index=True); assert len(cap)==2000
    cm=['Queue','Wait','Residence','Utilization','CompletionPct','MinClassCompletionPct','AccumWait']+[c+'_CompletionPct' for c in CL]
    summarize(cap,['capacity','strategy'],cm,'capacity_summary');rows=[]
    for s,g in cap.groupby('strategy'):
        for a,b in zip(range(2,6),range(3,7)): rows+=paired(g[g.capacity==a],g[g.capacity==b],cm,dict(strategy=s,from_capacity=a,to_capacity=b))
    write(pd.DataFrame(rows),'capacity_marginal_paired')
    # Figures, no independent-window inference.
    plt.rcParams.update({'font.family':'DejaVu Sans','font.size':10,'axes.spines.top':False,'axes.spines.right':False})
    for m,label,name in [('Queue','Середня довжина черги, завдань','critical_queue'),('AccumWait','Накопичене очікування, хв','critical_accumulated_wait')]:
        plt.figure(figsize=(8,4.5))
        for s,g in critical.groupby('strategy'):
            a=g.groupby('scale')[m].agg(['mean','std','count']);plt.errorbar(a.index,a['mean'],yerr=stats.t.ppf(.975,a['count']-1)*a['std']/np.sqrt(a['count']),marker='o',ms=3,label=s,capsize=2)
        plt.axvline(1/1.175,ls='--',color='gray',label='Необхідна межа ρ=1');plt.yscale('log');plt.xlabel('Коефіцієнт інтенсивності k');plt.ylabel(label);plt.grid(alpha=.2);plt.legend(ncol=3);savefig(name)
    for k in [.5,.7,.775,.8,.825,.85,1]:
        plt.figure(figsize=(8,4.2))
        for s,g in tr[(tr.phase=='Critical')&(tr.scale==k)].groupby('strategy'):plt.plot(g.End/1000,g.SmoothedQueue,label=s)
        plt.axvline(10,color='gray',ls='--',label='T₀=10 тис.');plt.xlabel('Модельний час, тис. хв');plt.ylabel('Згладжена середня черга');plt.title(f'k = {k:g}');plt.grid(alpha=.2);plt.legend(ncol=3);savefig(f'welch_{k:g}')
    plt.figure(figsize=(8,4.4))
    for s,g in sl[sl.phase=='Critical'].groupby('strategy'):
        a=g.groupby('scale').Queue.agg(['mean','std','count']);plt.errorbar(a.index,a['mean'],yerr=stats.t.ppf(.975,a['count']-1)*a['std']/np.sqrt(a['count']),marker='o',ms=3,label=s,capsize=2)
    plt.axhline(0,color='gray',ls='--');plt.xlabel('Коефіцієнт інтенсивності k');plt.ylabel('Нахил черги, завдань / 1000 хв');plt.legend();plt.grid(alpha=.2);savefig('critical_slopes')
    for k in [.8,1]:
        plt.figure(figsize=(8,4.5)); a=pd.concat([critical[(critical.scale==k)&critical.strategy.isin(STR[2:])],res[res.scale==k]])
        g=a.groupby(['strategy','reserve']).Queue.mean().unstack();x=np.arange(3);plt.bar(x-.18,g[False],.36,label='Базова');plt.bar(x+.18,g[True],.36,label='Резервування');plt.xticks(x,g.index);plt.ylabel('Середня черга, завдань');plt.title(f'k = {k:g}');plt.legend();savefig(f'reservation_queue_{k:g}')
        plt.figure(figsize=(8,4.5));a=a[a.strategy=='S4'];g=a.groupby('reserve')[[c+'_CompletionPct' for c in CL]].mean();x=np.arange(3);plt.bar(x-.18,g.loc[False],.36,label='Базова');plt.bar(x+.18,g.loc[True],.36,label='Резервування');plt.xticks(x,list(CL));plt.ylabel('Завершено завдань, %');plt.ylim(0,105);plt.title(f'S4, k = {k:g}');plt.legend();savefig(f'reservation_completion_{k:g}')
    plt.figure(figsize=(8,4.5));g=sens.groupby(['case','strategy']).Queue.mean().unstack();g=g.reindex(['Base','LambdaAUp','LambdaBUp','LambdaCUp','MuADown','MuBDown','MuCDown']);g.index=['База','λA +50%','λB +50%','λC +50%','μA −20%','μB −20%','μC −20%'];g.plot.bar(ax=plt.gca(),width=.82);plt.ylabel('Середня черга, завдань');plt.xticks(rotation=20,ha='right');plt.legend(ncol=5);savefig('sensitivity_queue')
    plt.figure(figsize=(8,4.5));
    for s,g in cap.groupby('strategy'):
        a=g.groupby('capacity').Queue.mean();plt.plot(a.index,a,marker='o',label=s)
    plt.yscale('log');plt.xticks(range(2,7));plt.xlabel('Місткість пам’яті M');plt.ylabel('Середня черга, завдань');plt.legend();plt.grid(alpha=.2);savefig('capacity_queue')
    plt.figure(figsize=(8,4.5));g=cap[cap.strategy=='S4'].groupby('capacity').Queue.mean();plt.bar([f'{a}→{a+1}' for a in range(2,6)],-g.diff().dropna());plt.ylabel('Зменшення середньої черги, завдань');plt.xlabel('Додаткова одиниця пам’яті, S4');savefig('capacity_marginal')
    plt.figure(figsize=(8,4.5));g=h[(h.phase=='Critical')&(h.scale==1)].groupby(['strategy','Horizon']).AccumWait.mean().unstack();
    for s,row in g.iterrows():plt.plot(row.index/1000,row,marker='o',label=s)
    plt.xlabel('Горизонт, тис. хв');plt.ylabel('Накопичене очікування, хв');plt.legend();plt.grid(alpha=.2);savefig('horizon_accumulated_wait')
    plt.figure(figsize=(8,4.5));g=critical[critical.scale==1].groupby('strategy')[[c+'_CompletionPct' for c in CL]].mean();g.columns=list(CL);g.plot.bar(ax=plt.gca(),rot=0);plt.ylabel('Завершено завдань, %');plt.ylim(0,105);plt.legend(title='Клас');savefig('completion_by_class')

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--evidence',type=Path,required=True);p.add_argument('--original',type=Path,required=True);a=p.parse_args();df,w=load(a.evidence);analyze(df,w,a.original);print('Verified',len(df),'runs and',len(w),'windows; tables and figures saved.')
