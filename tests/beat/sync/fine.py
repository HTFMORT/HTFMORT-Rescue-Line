# the sound of the video against the song itself, wave against wave, in short windows: offset(t) to a millisecond
import numpy as np, wave
from scipy.signal import resample_poly, butter, sosfiltfilt
def rd(p):
    w=wave.open(p); x=np.frombuffer(w.readframes(1<<30),np.int16)/32768.; return x,w.getframerate()
s,sr=rd("../v4/songs/phonk.wav"); print("song",sr,len(s)/sr)
R=16000
s=resample_poly(s,R,sr) if sr!=R else s
sos=butter(4,[300,5000],"band",fs=R,output="sos"); s=sosfiltfilt(sos,s)
for v in "ab":
    a,sa=rd(f"vid/{v}.wav"); a=resample_poly(a,1,3); a=sosfiltfilt(sos,a)
    def corr(x,y):  # x long, y short: normalised
        M=1<<int(np.ceil(np.log2(len(x)+len(y)))); c=np.fft.irfft(np.fft.rfft(x,M)*np.conj(np.fft.rfft(y,M)),M)[:len(x)-len(y)+1]
        cs=np.concatenate([[0],np.cumsum(x*x)]); return c/np.sqrt((cs[len(y):]-cs[:-len(y)]+1e-9)*(y*y).sum())
    q=corr(s,a); o=np.argsort(-np.abs(q))[:3000]; pk=[]
    for k in o:
        if all(abs(k-j)>800 for j in pk): pk.append(k)
        if len(pk)>=5: break
    print(v,[(round(k/R,4),round(float(q[k]),3)) for k in pk])
    base=pk[0]
    for t in np.arange(0,len(a)/R-.99,.5):
        i=int(t*R); y=a[i:i+R]; lo=base+i-1600; x=s[lo:base+i+R+1600]; q=corr(x,y); k=int(np.argmax(np.abs(q))); print("   t=%.1f offset %.4f corr %.2f"%(t,(lo+k-i)/R,q[k]))
