"""Верифікація B14 та ідентифікація розподілів вихідних оцінок."""
from pathlib import Path
from math import factorial
import argparse, io, zipfile, json
import numpy as np
import pandas as pd
from scipy import stats
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

ROOT=Path(__file__).resolve().parent
TABLES=ROOT/'tables'; FIG=ROOT/'figures'
TABLES.mkdir(exist_ok=True); FIG.mkdir(exist_ok=True)
def save(rows,name):
    pd.DataFrame(rows).to_csv(TABLES/(name+'.csv'),index=False,encoding='utf-8-sig')
def read_csv(path):
    d=pd.read_csv(path,decimal=',')
    if 'Scale' in d: d['Scale']=d.Scale.astype(float)
    return d
def text_file(z,name):
    b=z.read(name)
    return b.decode('utf-16' if b.startswith((b'\xff\xfe',b'\xfe\xff')) else 'utf-8-sig')

def verification():
    with zipfile.ZipFile(ROOT/'verification_evidence.zip') as z:
        assert z.testzip() is None
        tests=text_file(z,'tests.txt')
        assert sum(line.startswith('PASS ') for line in tests.splitlines())==23
        assert 'All 23 tests passed.' in tests
        assert text_file(z,'replay_check.txt').startswith('PASS:')
        d=read_csv(io.StringIO(text_file(z,'verification_runs.csv')))
        assert len(d)==130 and not d.duplicated(['Scenario','Seed']).any()
        for c in 'ABC':
            assert (d[f'{c}_Arrivals']==d[f'{c}_Completed']+d[f'{c}_WaitingAtEnd']+d[f'{c}_BusyAtEnd']).all()
        assert np.allclose(d.Queue,sum(d[f'{c}_MeanQueue'] for c in 'ABC'))
        assert np.allclose(d.Utilization,(d.A_MeanBusy+d.B_MeanBusy+d.Capacity*d.C_MeanBusy)/d.Capacity)
        priorities={'S1':[3,2,1],'S2':[2,3,1],'S3':[1,2,3],'S4':[2,1,3],'S5':[1,1,3]}
        audit=[]
        for s,pr in priorities.items():
            t=pd.read_csv(io.StringIO(text_file(z,f'trace_{s}.csv')))
            assert t.Time.is_monotonic_increasing and t.Sequence.tolist()==list(range(1,len(t)+1))
            assert (t.FreeMemory+t.BusyA+t.BusyB+2*t.BusyC==2).all()
            assert not ((t.BusyC>0)&(t.BusyA+t.BusyB>0)).any()
            for c in 'ABC':
                assert (t['Arrived'+c]==t['Done'+c]+t['Queue'+c]+t['Busy'+c]).all()
            assert not t.loc[t.Phase=='Stable',['EnabledA','EnabledB','EnabledC']].to_numpy().any()
            start=t.Phase.eq('Ein')&t.Object.eq('Processing system')
            for i,r in t[start].iterrows():
                p=t.iloc[i-1]
                eligible=[c for c in 'ABC' if p['Enabled'+c]==1]
                c=r.Transition[-1]
                assert c in eligible and r.Priority==max(pr['ABC'.index(k)] for k in eligible)
            for _,g in t.groupby('Time',sort=False):
                phases=g.Phase.tolist()
                if 'Eout' in phases and 'Ein' in phases:
                    assert max(i for i,p in enumerate(phases) if p=='Eout')<phases.index('Ein')
            audit.append(dict(Strategy=s,Records=len(t),Ein=sum(t.Phase=='Ein'),Eout=sum(t.Phase=='Eout'),Stable=sum(t.Phase=='Stable'),ParallelAB=sum((t.BusyA>0)&(t.BusyB>0)),Violations=0))
        save(audit,'trace_audit')
    rows=[]
    for scenario,la,mu,m in [('OnlyA',.2,.25,2),('OnlyB',.07,.2,2),('OnlyC',.06,.1,1)]:
        a=la/mu; rho=a/m
        p0=1/(sum(a**n/factorial(n) for n in range(m))+a**m/(factorial(m)*(1-rho)))
        lq=p0*a**m*rho/(factorial(m)*(1-rho)**2)
        g=d[d.Scenario==scenario]
        for col,th in zip(['Queue','Wait','Residence','Utilization'],[lq,lq/la,lq/la+1/mu,rho]):
            x=g[col]; half=stats.t.ppf(.975,len(x)-1)*x.std(ddof=1)/np.sqrt(len(x))
            rows.append(dict(Scenario=scenario,Metric=col,N=len(x),Theory=th,Mean=x.mean(),Relative_error_pct=100*abs(x.mean()-th)/th,CI_low=x.mean()-half,CI_high=x.mean()+half,Theory_in_CI=abs(x.mean()-th)<=half))
    save(rows,'analytical_verification')
    rows=[]
    for scenario,g in d.groupby('Scenario'):
        r={'Scenario':scenario,'N':len(g)}
        for col in ['LambdaA','LambdaB','LambdaC','MuA','MuB','MuC','Horizon','Warmup','Capacity','Strategy']:
            assert g[col].nunique()==1
            r[col]=g[col].iloc[0]
        for col in ['Queue','Wait','Residence','Utilization']:
            x=g[col]; half=stats.t.ppf(.975,len(x)-1)*x.std(ddof=1)/np.sqrt(len(x))
            r[col]=x.mean(); r[col+'_CI_half']=half
        rows.append(r)
    save(rows,'verification_scenarios')

def distributions(data):
    main=read_csv(data/'main_experiment.csv')
    final=read_csv(data/'final_experiment.csv')
    groups=[
        ('stable','k = 0,5; S1; Tпп = 10 000',final[(final.Phase=='Warmup')&(final.Scale==.5)&(final.Strategy=='S1')]),
        ('near','k = 0,8; S4; Tпп = 10 000',final[(final.Phase=='Warmup')&(final.Scale==.8)&(final.Strategy=='S4')]),
        ('overload','k = 1; S2; Tпп = 0',main[(main.Scale==1)&(main.Strategy=='S2')])]
    metrics={'Queue':'Середня довжина черги, завдань','Wait':'Середній час очікування, хв','Residence':'Середній час перебування, хв'}
    names={'norm':'Нормальний','lognorm':'Логнормальний','gamma':'Гамма'}
    rng=np.random.default_rng(1414)
    def fit(dist,x): return dist.fit(x) if dist.name=='norm' else dist.fit(x,floc=0)
    def statistic(dist,x,pars):
        edges=np.r_[-np.inf,dist.ppf(np.arange(1,8)/8,*pars),np.inf]
        obs=np.histogram(x,bins=edges)[0]; exp=np.full(8,len(x)/8)
        return float(np.sum((obs-exp)**2/exp)),edges,obs
    rows=[]; bins=[]
    for key,label,g in groups:
        assert len(g)==80 and g.Seed.nunique()==80
        for metric,mlabel in metrics.items():
            x=g[metric].to_numpy(); assert np.all(x>0)
            fig,ax=plt.subplots(figsize=(7.8,4.5))
            ax.hist(x,bins='sturges',density=True,alpha=.35,edgecolor='black',label='Емпірична гістограма')
            xx=np.linspace(max(0,x.min()-.15*np.ptp(x)),x.max()+.15*np.ptp(x),400)
            for dist in [stats.norm,stats.lognorm,stats.gamma]:
                pars=fit(dist,x); chi,edges,obs=statistic(dist,x,pars)
                # Two fitted parameters; classical approximation plus parametric
                # bootstrap with refitting and the same bin construction.
                p=stats.chi2.sf(chi,5)
                B=499; exceed=0
                for _ in range(B):
                    sample=dist.rvs(*pars,size=len(x),random_state=rng)
                    st,_,_=statistic(dist,sample,fit(dist,sample))
                    exceed+=st>=chi-1e-10
                pb=(1+exceed)/(B+1)
                rows.append(dict(Regime=key,Scale=g.Scale.iloc[0],Strategy=g.Strategy.iloc[0],Warmup=g.Warmup.iloc[0],Metric=metric,Distribution=dist.name,N=len(x),Parameters=json.dumps([float(a) for a in pars]),Chi2=chi,df=5,p_asymptotic=p,p_bootstrap=pb,B=B,Reject_05=pb<.05))
                for i in range(8):
                    bins.append(dict(Regime=key,Metric=metric,Distribution=dist.name,Bin=i+1,Lower=edges[i],Upper=edges[i+1],Observed=obs[i],Expected=len(x)/8))
                ax.plot(xx,dist.pdf(xx,*pars),label=names[dist.name],linewidth=1.5)
            ax.set_xlabel(mlabel); ax.set_ylabel('Щільність частот'); ax.set_title(label); ax.legend(); ax.grid(alpha=.2)
            fig.tight_layout()
            for ext in ['png','svg']: fig.savefig(FIG/f'distribution_{key}_{metric}.{ext}',dpi=240)
            plt.close(fig)
    save(rows,'distribution_tests'); save(bins,'distribution_bins')

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--data',type=Path,default=ROOT.parent/'data')
    args=parser.parse_args()
    verification(); distributions(args.data)
    print('Verification and distribution analysis complete.')
