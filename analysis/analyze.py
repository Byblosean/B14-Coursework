"""B14: відтворюваний статистичний аналіз результатів C#-моделі."""
from pathlib import Path
from itertools import combinations
import json
import numpy as np
import pandas as pd
from scipy import stats
from scipy.linalg import helmert
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parent
DATA, TABLES, FIG = (ROOT / x for x in ('data', 'tables', 'figures'))
TABLES.mkdir(exist_ok=True); FIG.mkdir(exist_ok=True)
STRATEGIES = ['S1','S2','S3','S4','S5']
SCALES = [.25,.4,.5,.7,.8,.9,1.,1.2]
METRICS = {'Queue':'Середня довжина черги, завдань', 'Wait':'Середній час очікування, хв', 'Residence':'Середній час перебування в системі, хв', 'Service':'Середній час обслуговування, хв', 'Throughput':'Продуктивність, завдань/хв', 'Completion':'Частка завершених завдань', 'Utilization':'Коефіцієнт використання пам’яті'}
COLORS = ['#2266a3','#d07829','#26836c','#a23e69','#7158a1']
MARKERS = ['o','s','^','D','v']
STYLES = ['-','--','-.',':','--']

def read(name):
    d = pd.read_csv(DATA / name, decimal=',')
    d['Scale'] = d.Scale.astype(float)
    assert not d.isna().any().any(), name
    return d

def save(d, name):
    d.to_csv(TABLES / (name + '.csv'), index=False, encoding='utf-8-sig')

def check(d):
    key = ['Scale','Strategy','Capacity','Warmup','Seed']
    assert not d.duplicated(key).any()
    assert np.allclose(d.Queue, sum(d[f'{c}_Queue'] for c in 'ABC'))
    assert np.allclose(d.Utilization, (d.A_MeanBusy+d.B_MeanBusy+d.Capacity*d.C_MeanBusy)/d.Capacity)
    for c in 'ABC':
        assert (d[f'{c}_Arrivals'] == d[f'{c}_Completed']+d[f'{c}_WaitingAtEnd']+d[f'{c}_BusyAtEnd']).all()
    assert d.Utilization.between(0,1).all()
    assert (d.select_dtypes('number') >= 0).all().all()

def enrich(d):
    d = d.copy()
    for col in ['Arrivals','Completed','WaitingAtEnd','BusyAtEnd','WaitSamples','ResidenceSamples']:
        d[col] = sum(d[f'{c}_{col}'] for c in 'ABC')
    d['Service'] = sum(d[f'{c}_Service']*d[f'{c}_ResidenceSamples'] for c in 'ABC') / d.ResidenceSamples
    assert np.allclose(d.Wait, sum(d[f'{c}_Wait']*d[f'{c}_WaitSamples'] for c in 'ABC')/d.WaitSamples)
    assert np.allclose(d.Residence, sum(d[f'{c}_Residence']*d[f'{c}_ResidenceSamples'] for c in 'ABC')/d.ResidenceSamples)
    # Arrivals/completions are full-run counts even when warmup > 0.
    d['Throughput'] = d.Completed / d.Horizon
    d['Completion'] = d.Completed / d.Arrivals
    d['Unfinished'] = d.WaitingAtEnd+d.BusyAtEnd
    return d

def summary(d, groups, metrics):
    rows = []
    for keys,g in d.groupby(groups, sort=True):
        for m in metrics:
            x = g[m].to_numpy(); n = len(x); mean=x.mean(); sd=x.std(ddof=1)
            half = stats.t.ppf(.975,n-1)*sd/np.sqrt(n)
            eps = np.sqrt(20/n)*sd
            rows.append(dict(zip(groups,keys if isinstance(keys,tuple) else (keys,))) | dict(Metric=m,N=n,Mean=mean,SD=sd,Min=x.min(),Max=x.max(),CI_low=mean-half,CI_high=mean+half,CI_half=half,CI_relative_pct=100*half/mean if mean else np.nan,Chebyshev_relative_pct=100*eps/mean if mean else np.nan,N_required_15pct=int(np.ceil(20*(sd/(.15*mean))**2)) if mean else np.nan))
    return pd.DataFrame(rows)

def holm(p):
    p=np.asarray(p); order=np.argsort(p); out=np.empty(len(p)); out[order]=np.minimum(1,np.maximum.accumulate((len(p)-np.arange(len(p)))*p[order])); return out

def paired(d, group, metrics):
    omnibus=[]; pair=[]
    for key,g in d.groupby(group):
        for m in metrics:
            x=g.pivot(index='Seed',columns='Strategy',values=m)[STRATEGIES].dropna()
            n=len(x); f=stats.friedmanchisquare(*[x[s] for s in STRATEGIES]); omnibus.append({group:key,'Metric':m,'N':n,'Chi2':f.statistic,'p':f.pvalue,'Kendall_W':f.statistic/(n*4)})
            batch=[]
            for a,b in combinations(STRATEGIES,2):
                diff=(x[a]-x[b]).to_numpy(); w=stats.wilcoxon(diff) if np.any(diff) else None
                half=stats.t.ppf(.975,n-1)*diff.std(ddof=1)/np.sqrt(n)
                batch.append({group:key,'Metric':m,'A':a,'B':b,'N':n,'Mean_A_minus_B':diff.mean(),'CI_low':diff.mean()-half,'CI_high':diff.mean()+half,'W':w.statistic if w else 0,'p':w.pvalue if w else 1})
            for row,adj in zip(batch,holm([r['p'] for r in batch])): row['p_Holm']=adj
            pair.extend(batch)
    return pd.DataFrame(omnibus),pd.DataFrame(pair)

def rm_anova(d, metric, log=False):
    # Balanced repeated-measures factorial: each seed is a block. Orthogonal
    # contrasts for scale, strategy and their interaction. GG adjusts df for
    # nonsphericity; no independence assumed among conditions within seed.
    x=d.pivot(index='Seed',columns=['Scale','Strategy'],values=metric).reindex(columns=pd.MultiIndex.from_product([SCALES,STRATEGIES])).dropna().to_numpy()
    if log: x=np.log(x)
    n=len(x); a,b=len(SCALES),len(STRATEGIES)
    contrasts={'Scale':np.kron(helmert(a),np.ones((1,b))/np.sqrt(b)), 'Strategy':np.kron(np.ones((1,a))/np.sqrt(a),helmert(b)), 'Scale:Strategy':np.kron(helmert(a),helmert(b))}
    rows=[]
    for effect,C in contrasts.items():
        z=x@C.T; q=z.shape[1]; mean=z.mean(axis=0); centered=z-mean
        ss=n*np.sum(mean**2); err=np.sum(centered**2); df1=q; df2=q*(n-1)
        F=(ss/df1)/(err/df2); cov=np.atleast_2d(np.cov(z,rowvar=False)); gg=np.clip(np.trace(cov)**2/(q*np.sum(cov**2)),1/q,1)
        rows.append(dict(Metric=metric,Transform='log' if log else 'raw',Effect=effect,N=n,SS=ss,SS_error=err,df1=df1,df2=df2,F=F,p=stats.f.sf(F,df1,df2),GG_epsilon=gg,df1_GG=df1*gg,df2_GG=df2*gg,p_GG=stats.f.sf(F,df1*gg,df2*gg),Partial_eta2=ss/(ss+err)))
    return rows

def plot_finish(fig,name):
    fig.tight_layout(); fig.savefig(FIG/(name+'.png'),dpi=240,bbox_inches='tight'); fig.savefig(FIG/(name+'.svg'),bbox_inches='tight'); plt.close(fig)

def lines(tab, metric, x, name, log=False, limit=None):
    fig,ax=plt.subplots(figsize=(8,4.6)); t=tab[tab.Metric==metric]
    if limit is not None: t=t[t[x]<=limit]
    for s,color,marker,style in zip(STRATEGIES,COLORS,MARKERS,STYLES):
        g=t[t.Strategy==s].sort_values(x); xx=g[x].to_numpy(); yy=g.Mean.to_numpy(); hh=g.CI_half.to_numpy()
        ax.errorbar(xx,yy,yerr=hh,marker=marker,linestyle=style,markersize=4,capsize=3,label=s,color=color,linewidth=1.6)
    if log: ax.set_yscale('log')
    ax.set_xlabel('Коефіцієнт інтенсивності k' if x=='Scale' else 'Обсяг пам’яті, умовних одиниць'); ax.set_ylabel(METRICS[metric]+(' (лог. шкала)' if log else '')); ax.set_xticks(sorted(t[x].unique())); ax.grid(alpha=.25); ax.legend(ncol=5,loc='best'); plot_finish(fig,name)

def main():
    base=read('main_experiment.csv'); add=read('additional_experiment.csv'); final=read('final_experiment.csv')
    pilot=read('pilot.csv'); ext=read('pilot_extended.csv')
    assert len(base)==3200 and len(add)==706 and len(final)==2280 and len(pilot)==300 and len(ext)==600
    assert final.Phase.value_counts().to_dict()=={'Capacity':1200,'Warmup':1040,'Precision':40}
    full=pd.concat([base,add,final[final.Phase=='Precision'].drop(columns='Phase')],ignore_index=True)
    warm=final[final.Phase=='Warmup'].drop(columns='Phase'); cap=pd.concat([base[base.Scale==1],final[final.Phase=='Capacity'].drop(columns='Phase')],ignore_index=True)
    check(full); check(warm); check(cap)
    protocol=[]
    for name,d in [('Pilot',pilot),('PilotExtended',ext),('Main',base),('Additional',add),('Precision',final[final.Phase=='Precision']),('Warmup',warm),('Capacity',final[final.Phase=='Capacity'])]:
        d=d.copy()
        if 'Start' in d: d=d.rename(columns={'Start':'Warmup','End':'Horizon'}).assign(Capacity=2)
        for keys,g in d.groupby(['Scale','Strategy','Capacity','Warmup','Horizon']):
            protocol.append(dict(Phase=name,**dict(zip(['Scale','Strategy','Capacity','Warmup','Horizon'],keys)),N=len(g),SeedFirst=g.Seed.min(),SeedLast=g.Seed.max()))
    save(pd.DataFrame(protocol),'experiment_protocol')
    assert len(full)==3946 and len(warm)==1040 and len(cap)==1600
    assert (base.groupby(['Scale','Strategy']).size()==80).all()
    for d in [pilot,ext]:
        assert not d.duplicated(['Scale','Strategy','Seed','Start','End']).any()
        assert np.allclose(d.Queue,d.QueueA+d.QueueB+d.QueueC)
    full,warm,cap,base=map(enrich,[full,warm,cap,base]); primary=['Queue','Wait','Residence']; metrics=list(METRICS)
    main_s=summary(full,['Scale','Strategy'],metrics+['Unfinished']+[f'{c}_{m}' for c in 'ABC' for m in ['Queue','Wait','Residence','Service','Completed','WaitingAtEnd']]); save(main_s,'main_summary')
    cap_s=summary(cap,['Capacity','Strategy'],metrics+['Unfinished']+[f'{c}_{m}' for c in 'ABC' for m in ['Queue','Wait','Residence']]); save(cap_s,'capacity_summary')
    warm_s=summary(warm,['Scale','Strategy'],['Queue','Wait','Residence','Utilization']); save(warm_s,'warmup_summary')
    save(main_s[main_s.Metric.isin(primary)],'precision')
    for name,d in [('pilot',pilot),('pilot_extended',ext)]:
        ps=summary(d,['Scale','Strategy','Start','End'],['Queue','Wait','Residence','Utilization','QueueA','QueueB','QueueC']); save(ps,name+'_summary')
        # Reconstruct cumulative time-weighted queue from interval averages.
        d=d.sort_values(['Scale','Strategy','Seed','End']).copy(); d['Area']=d.Queue*(d.End-d.Start); d['CumulativeQueue']=d.groupby(['Scale','Strategy','Seed']).Area.cumsum()/d.End
        save(summary(d,['Scale','Strategy','End'],['CumulativeQueue']),name+'_cumulative')
        if name=='pilot_extended':
            for k in [.5,.7,.8]:
                fig,ax=plt.subplots(figsize=(8,4.6)); t=ps[(ps.Scale==k)&(ps.Metric=='Queue')]
                for s,color in zip(STRATEGIES,COLORS):
                    g=t[t.Strategy==s]; ax.errorbar(g.End,g.Mean,yerr=g.CI_half,marker='o',capsize=3,color=color,label=s)
                ax.set_xticks([10000,20000,30000,40000],['0–10 000','10–20 000','20–30 000','30–40 000']); ax.set_xlabel('Інтервал модельного часу, хв'); ax.set_ylabel(METRICS['Queue']); ax.legend(ncol=5); ax.grid(alpha=.25); plot_finish(fig,f'pilot_k{int(k*100)}')
    # Paired warmup sensitivity: same seeds and conditions.
    j=warm.merge(base,on=['Scale','Strategy','Seed','Capacity','Horizon'],suffixes=('_warm','_base'),validate='one_to_one')
    rows=[]
    for (k,s),g in j.groupby(['Scale','Strategy']):
        for m in primary:
            a,b=g[m+'_warm'],g[m+'_base']; diff=a-b; half=stats.t.ppf(.975,len(g)-1)*diff.std(ddof=1)/np.sqrt(len(g))
            rows.append(dict(Scale=k,Strategy=s,Metric=m,N=len(g),WarmupMean=a.mean(),BaseMean=b.mean(),Change_pct=100*diff.mean()/b.mean(),Difference=diff.mean(),CI_low=diff.mean()-half,CI_high=diff.mean()+half))
    save(pd.DataFrame(rows),'warmup_comparison')
    anova=pd.DataFrame([r for m in primary+['Service'] for log in [False,True] for r in rm_anova(base,m,log)]); save(anova,'factorial_anova')
    for name,d,group in [('main',base,'Scale'),('capacity',cap,'Capacity')]:
        f,p=paired(d,group,primary+['Service']); save(f,name+'_friedman'); save(p,name+'_wilcoxon_holm')
    for m in primary+['Service','Throughput','Completion','Utilization']:
        lines(main_s,m,'Scale','main_'+m,log=m in primary)
        if m in primary: lines(main_s,m,'Scale','main_'+m+'_low',limit=.8)
        lines(cap_s,m,'Capacity','capacity_'+m)
    # Per-class waiting: overloaded original system, completed/started samples only.
    fig,ax=plt.subplots(figsize=(8,4.6)); xx=np.arange(5)
    for i,(c,color) in enumerate(zip('ABC',COLORS)):
        t=main_s[(main_s.Scale==1)&(main_s.Metric==c+'_Wait')].set_index('Strategy').loc[STRATEGIES]
        ax.bar(xx+(i-1)*.24,t.Mean,width=.24,yerr=t.CI_half,capsize=2,label=f'Клас {c}',color=color)
    ax.set_xticks(xx,STRATEGIES); ax.set_yscale('log'); ax.set_ylabel('Середній час очікування, хв (лог. шкала)'); ax.legend(); ax.grid(axis='y',alpha=.25); plot_finish(fig,'class_wait_k100')
    # Distribution of run-level estimates, not individual job delays.
    fig,ax=plt.subplots(figsize=(8,4.6)); g=full[(full.Scale==.8)&(full.Strategy=='S4')].Queue
    ax.hist(g,bins='fd',color=COLORS[0],edgecolor='white'); ax.set_xlabel(METRICS['Queue']); ax.set_ylabel('Кількість прогонів'); plot_finish(fig,'distribution_queue_k80_S4')
    precision=main_s[main_s.Metric.isin(primary)]
    audit=dict(pilot=len(pilot)+len(ext),main=len(base),additional=len(add)+40,warmup=len(warm),capacity_new=1200,total=len(pilot)+len(ext)+len(full)+len(warm)+1200,max_chebyshev_pct=float(precision.Chebyshev_relative_pct.max()),max_t_half_pct=float(precision.CI_relative_pct.max()),max_required_shortfall=int((precision.N_required_15pct-precision.N).max()),checks='No missing values, duplicate keys, job-balance, queue-sum or utilization violations in full datasets.')
    (TABLES/'audit.json').write_text(json.dumps(audit,ensure_ascii=False,indent=2),encoding='utf-8'); print(json.dumps(audit,ensure_ascii=False,indent=2)); print(anova[anova.Transform=='log'].to_string(index=False))

if __name__=='__main__': main()
