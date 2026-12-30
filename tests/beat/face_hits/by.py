import sys,re,numpy as np
for f in sys.argv[1:]:
    a=np.array([[float(x) for x in l.split()[1:]] for l in open(f) if l.startswith("BY")]); a=a[10:]; k=a[:,1]/1024; ms=k*1024/3.75e3; print("%-10s KB per picture %.0f, 95 %% %.0f, most %.0f | sending ms %.0f, 95 %% %.0f | PC time per picture %.0f us, 95 %% %.0f"%(f,k.mean(),np.percentile(k,95),k.max(),ms.mean(),np.percentile(ms,95),a[:,2].mean(),np.percentile(a[:,2],95)))
