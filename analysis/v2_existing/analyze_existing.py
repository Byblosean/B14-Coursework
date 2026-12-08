"""Supplemental statistics from the already observed V1 data; no simulation."""
from pathlib import Path
import numpy as np, pandas as pd
from scipy import stats
from scipy.linalg import helmert
from scipy.stats import t
ROOT=Path(__file__).resolve().parents[1]; OUT=Path(__file__).resolve().parent
D=ROOT/'data'; T=ROOT/'tables'; V=ROOT/'verification/tables'
def read(p):
    x=pd.read_csv(p,decimal=',')
    if 'Scale' in x: x['Scale']=x.Scale.astype(str).str.replace(',','.').astype(float)
    return x
def save(x,n): x.to_csv(OUT/(n+'.csv'),index=False,encoding='utf-8-sig')
def main():
    base=read(D/'main_experiment.csv'); assert len(base)==3200
    assert (base.groupby(['Scale','Strategy']).size()==80).all()
    for c in 'ABC':
        assert (base[c+'_Arrivals']==base[c+'_Completed']+base[c+'_WaitingAtEnd']+base[c+'_BusyAtEnd']).all()
        base[c+'_CompletionPct']=100*base[c+'_Completed']/base[c+'_Arrivals']
        base[c+'_AccumulatedWait']=base[c+'_Queue']*base.Horizon/base[c+'_Arrivals']
        base[c+'_AccumulatedResidence']=(base[c+'_Queue']+base[c+'_MeanBusy'])*base.Horizon/base[c+'_Arrivals']
    n=sum(base[c+'_Arrivals'] for c in 'ABC')
    base['CompletionPct']=100*sum(base[c+'_Completed'] for c in 'ABC')/n
    base['AccumulatedWait']=base.Queue*base.Horizon/n
    base['AccumulatedResidence']=(base.Queue+sum(base[c+'_MeanBusy'] for c in 'ABC'))*base.Horizon/n
    metrics=['Queue','Wait','Residence','CompletionPct','AccumulatedWait','AccumulatedResidence']+[c+'_'+m for c in 'ABC' for m in ['CompletionPct','WaitingAtEnd','BusyAtEnd','AccumulatedWait','AccumulatedResidence']]
    rows=[]
    for (k,s),g in base.groupby(['Scale','Strategy']):
        for m in metrics:
            a=g[m]; h=t.ppf(.975,len(a)-1)*a.std(ddof=1)/np.sqrt(len(a))
            rows.append(dict(Scale=k,Strategy=s,Metric=m,N=len(a),Mean=a.mean(),SD=a.std(ddof=1),CI_low=a.mean()-h,CI_high=a.mean()+h))
    save(pd.DataFrame(rows),'completion_and_accumulated')
    # Practical effect: paired absolute and relative changes, with nominal CI.
    rows=[]
    for k,g in base.groupby('Scale'):
        for metric in ['Queue','AccumulatedWait','CompletionPct']:
            p=g.pivot(index='Seed',columns='Strategy',values=metric)
            for i,s in enumerate(p.columns):
                for other in p.columns[i+1:]:
                    diff=p[s]-p[other]; h=t.ppf(.975,len(diff)-1)*diff.std(ddof=1)/np.sqrt(len(diff))
                    rows.append(dict(Scale=k,Metric=metric,First=s,Second=other,MeanDifference=diff.mean(),CI_low=diff.mean()-h,CI_high=diff.mean()+h,RelativeToSecond_pct=100*diff.mean()/p[other].mean()))
    save(pd.DataFrame(rows),'paired_effect_sizes')
    a=pd.read_csv(T/'factorial_anova.csv'); a['MS']=a.SS/a.df1; a['MS_error']=a.SS_error/a.df2; save(a,'anova_full')
    # Diagnostics on independent seed blocks in orthogonal effect coordinates.
    # Marginal Shapiro tests are descriptive, not a joint normality test.
    a,b=8,5; contrasts={'Scale':np.kron(helmert(a),np.ones((1,b))/np.sqrt(b)),'Strategy':np.kron(np.ones((1,a))/np.sqrt(a),helmert(b)),'Scale:Strategy':np.kron(helmert(a),helmert(b))}
    rows=[]; robust=[]
    rng=np.random.default_rng(20261207)
    for m in ['Queue','Wait','Residence']:
        x=base.pivot(index='Seed',columns=['Scale','Strategy'],values=m).sort_index(axis=1).to_numpy()
        for transform,y in [('raw',x),('log',np.log(x))]:
            for effect,C in contrasts.items():
                z=y@C.T; means=z.mean(axis=0); n=len(z); sd=z.std(axis=0,ddof=1)
                observed=np.max(np.abs(means)*np.sqrt(n)/sd)
                z-=means
                # Centered block bootstrap: resample complete seed contrast vectors.
                # Max-t statistic is an asymptotic omnibus test, not exact randomization.
                exceed=0; B=4999
                for offset in range(0,B,100):
                    sample=z[rng.integers(0,n,size=(min(100,B-offset),n))]
                    ts=np.max(np.abs(sample.mean(axis=1))*np.sqrt(n)/sample.std(axis=1,ddof=1),axis=1)
                    exceed+=int(np.sum(ts>=observed))
                robust.append(dict(Metric=m,Transform=transform,Effect=effect,N=n,Contrasts=z.shape[1],MaxT=observed,B=B,p_bootstrap=(exceed+1)/(B+1)))
                for j in range(z.shape[1]):
                    w,p=stats.shapiro(z[:,j]); rows.append(dict(Metric=m,Transform=transform,Effect=effect,Contrast=j+1,ShapiroW=w,p=p,Skew=stats.skew(z[:,j],bias=False),ExcessKurtosis=stats.kurtosis(z[:,j],bias=False)))
    save(pd.DataFrame(rows),'anova_contrast_diagnostics'); save(pd.DataFrame(robust),'anova_block_bootstrap')
    d=pd.read_csv(V/'distribution_tests.csv'); bins=pd.read_csv(V/'distribution_bins.csv'); bins['Contribution']=(bins.Observed-bins.Expected)**2/bins.Expected
    save(d,'distribution_parameters'); save(bins,'distribution_chi2_bins')
    assert np.allclose(bins.groupby(['Regime','Metric','Distribution']).Contribution.sum().sort_index(),d.set_index(['Regime','Metric','Distribution']).Chi2.sort_index())
    print('Existing-data analysis completed.')
if __name__=='__main__': main()
