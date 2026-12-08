from pathlib import Path
import pandas as pd
import numpy as np
from scipy import stats
p = Path(__file__).resolve().parent / 'tables'
x = pd.read_csv(p / 'run_metrics.csv')
rows = []
for phase, g in x.groupby('phase'):
    for keys, y in g.groupby(['case','scale','strategy','capacity','reserve']):
        for m in ['Queue','Wait','Residence']:
            v = y[m]; n = len(v); cv = v.std(ddof=1) / v.mean()
            rows.append([phase,*keys,m,n,100*stats.t.ppf(.975,n-1)*cv/np.sqrt(n),100*np.sqrt(20/n)*cv])
pd.DataFrame(rows,columns=['phase','case','scale','strategy','capacity','reserve','metric','n','t_relative_pct','chebyshev_relative_pct']).to_csv(p/'final_precision.csv',index=False)
rows = []
for k in [.75,.775]:
    g = x[(x.phase=='Critical')&(x.scale==k)].pivot(index='seed',columns='strategy',values='Queue')
    d = g.S2-g.S4
    half = stats.t.ppf(.975,len(d)-1)*d.std(ddof=1)/np.sqrt(len(d))
    rows.append([k,len(d),d.mean(),d.mean()-half,d.mean()+half])
pd.DataFrame(rows,columns=['scale','n','S2_minus_S4','ci_low','ci_high']).to_csv(p/'final_paired_crossover.csv',index=False)
