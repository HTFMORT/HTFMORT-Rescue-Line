# limits of the recorder: only recordings go, the oldest first, never a csv / picture / the running one
import sys,pathlib,tempfile,shutil,types
sys.path.insert(0,sys.argv[1]); import record
d=pathlib.Path(tempfile.mkdtemp())
for i in range(5):
    n=f'line_2026122{i}_120000'; (d/n).mkdir(); (d/(n+'.csv')).write_text('t'); (d/n/'01_start.jpg').write_text('x'); (d/n/'rec.mjpg').write_bytes(b'0'*2_000_000)
(d/'line_20261201_120000').mkdir(); (d/'line_20261201_120000/01_old.jpg').write_text('old run without recording')
recs=lambda:[f.parent.name[5:13] for f in sorted(d.glob('*/rec.mjpg'))]
assert record.make_room(d,100); print('limit 100 MB keeps',recs())
assert record.make_room(d,6.5); print('limit 6.5 MB keeps',recs())
assert len(list(d.glob('*.csv')))==5 and len(list(d.glob('*/*.jpg')))==6; print('csv and pictures all there')
real=shutil.disk_usage; record.shutil=types.SimpleNamespace(disk_usage=lambda p:types.SimpleNamespace(free=100e6))
last=sorted(d.glob('*/rec.mjpg'))[-1]; print('card full, records:',record.make_room(d,100,skip=last),'left:',recs()); assert len(list(d.glob('*.csv')))==5
shutil.rmtree(d)
