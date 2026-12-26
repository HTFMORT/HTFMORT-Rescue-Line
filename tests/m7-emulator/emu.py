import sys
from elftools.elf.elffile import ELFFile
from unicorn import *; from unicorn.arm_const import *
from capstone import *
f=ELFFile(open('emu.elf','rb')); sy={s.name:s['st_value'] for s in f.get_section_by_name('.symtab').iter_symbols()}
uc=Uc(UC_ARCH_ARM,UC_MODE_THUMB)
try: uc.ctl_set_cpu_model(UC_CPU_ARM_MAX)
except Exception as e: print(e)
uc.mem_map(0x08000000,8<<20); uc.mem_map(0x24000000,4<<20); uc.mem_map(0xE0000000,1<<20)
img=bytearray(8<<20)
for s in f.iter_segments():
    if s['p_type']=='PT_LOAD': uc.mem_write(s['p_vaddr'],s.data()); 
    if s['p_type']=='PT_LOAD' and 0x08000000<=s['p_vaddr']<0x08800000: img[s['p_vaddr']-0x08000000:s['p_vaddr']-0x08000000+len(s.data())]=s.data()
md=Cs(CS_ARCH_ARM,CS_MODE_THUMB|CS_MODE_MCLASS); cost={}
# rough Cortex-M7 cycles: most FPU/ALU 1, dual issue ignored; divide / square root 14, branches 1.5, loads 1.3
def c_of(m):
    if m.startswith(('vsqrt.f32','vdiv.f32')): return 14
    if m.startswith(('vsqrt','vdiv')): return 28
    if m.startswith(('udiv','sdiv')): return 6
    if m.startswith(('bl','b.','b','cb','bx')) and not m.startswith('bic'): return 1.6
    if m.startswith(('ldm','pop','push','stm','vpush','vpop')): return 4
    if m.startswith(('ldr','vldr')): return 1.3
    return 1.0
st={'c':0.0,'n':0}; prof={}; cur=[None]
def block(uc,a,size,u):
    k=(a,size); v=cost.get(k)
    if v is None:
        n=c=0
        for i in md.disasm(bytes(img[a-0x08000000:a-0x08000000+size]),a): n+=1; c+=c_of(i.mnemonic)
        v=cost[k]=(n,c)
    st['n']+=v[0]; st['c']+=v[1]; prof[(cur[0],a)]=prof.get((cur[0],a),0)+v[1]
mark=sy['mark']&~1; push=[v&~1 for n,v in sy.items() if 'pushRect' in n][0]
seg={}; fr={}
def onmark(uc,a,size,u):
    r=[uc.reg_read(x) for x in(UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2)]
    if r[0]<100: cur[0]=r[0]; fr['s']=[]; fr['c']=fr['b']=fr['p']=0
    elif r[0]==100: 
        if r[2] or st['c']>600: fr['s'].append((st['c'],r[1],r[2]))
    elif r[0]==101: seg.setdefault(cur[0],[]).append(fr['s'])
    elif r[0]==999: uc.emu_stop()
    st['c']=0; st['n']=0
skip=[0]
def onpush(uc,a,size,u): skip[0]=st['c']           # the copy into the fake picture is not part of the real program
uc.hook_add(UC_HOOK_BLOCK,block); uc.hook_add(UC_HOOK_CODE,onmark,begin=mark,end=mark+1)
# replace pushRect's inner copy: return at once, only count bytes
b=[v for n,v in sy.items() if 'simBytes' in n][0]; p=[v for n,v in sy.items() if 'simPush' in n][0]
def onp(uc,a,size,u):
    sp=uc.reg_read(UC_ARM_REG_SP); nb=int.from_bytes(uc.mem_read(sp+4,4),'little')
    for ad,add in((b,nb),(p,1)): uc.mem_write(ad,((int.from_bytes(uc.mem_read(ad,4),'little')+add)&0xffffffff).to_bytes(4,'little'))
    uc.reg_write(UC_ARM_REG_PC,uc.reg_read(UC_ARM_REG_LR))
uc.hook_add(UC_HOOK_CODE,onp,begin=push,end=push+1)
uc.reg_write(UC_ARM_REG_SP,0x24400000)
for r,v in ((UC_ARM_REG_C1_C0_2,0xf<<20),(UC_ARM_REG_FPEXC,0x40000000)):
    try: uc.reg_write(r,v)
    except Exception as e: print(e)
try: uc.emu_start(sy['start']|1,0xffffffff)
except UcError as e: print('stop',e,hex(uc.reg_read(UC_ARM_REG_PC)))
N=['wake','calm','start','follow','green left','searching','double green','goal','idle','party']
MHZ=480; US_B=8/30.0*1.06; OVER=14      # SPI 30 MHz, 14 us per rectangle (address commands)
print(f"{'':14s} frames  calc ms  send ms  total ms  longest slice ms  KB/frame")
for k,v in seg.items():
    fs=[[(c/MHZ/1000,(b*US_B+p*OVER)/1000,b) for c,b,p in s] for s in v]
    ca=[sum(x[0] for x in s) for s in fs]; se=[sum(x[1] for x in s) for s in fs]; lo=[max([x[0]+x[1] for x in s] or [0]) for s in fs]; kb=[sum(x[2] for x in s)/1024 for s in fs]
    a=lambda q:sum(q)/len(q)
    print(f"{N[k]:14s} {len(fs):5d} {a(ca):8.1f} {a(se):8.1f} {a([x+y for x,y in zip(ca,se)]):9.1f} (max {max(x+y for x,y in zip(ca,se)):5.1f}) {max(lo):8.2f} {a(kb):12.1f}")

import bisect
fn=sorted((v&~1,n) for n,v in sy.items() if 0x08000000<=v<0x08800000 and n and not n.startswith('$')); ad=[x[0] for x in fn]
for k in seg:
    d={}
    for (c,a),v in prof.items():
        if c==k: n=fn[bisect.bisect_right(ad,a)-1][1]; d[n]=d.get(n,0)+v
    print(N[k],', '.join(f"{n[:34]} {v/MHZ/1000/len(seg[k]):.1f}" for n,v in sorted(d.items(),key=lambda x:-x[1])[:9]))
