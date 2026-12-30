import struct
D=open("v.mp4","rb").read(); C={b"moov",b"trak",b"mdia",b"minf",b"stbl",b"edts"}
def walk(a,b,path=""):
    while a+8<=b:
        n,k=struct.unpack(">I4s",D[a:a+8]); h=8
        if n==1: n=struct.unpack(">Q",D[a+8:a+16])[0]; h=16
        if n==0: n=b-a
        yield path+"/"+k.decode("latin1"),a+h,a+n
        if k in C: yield from walk(a+h,a+n,path+"/"+k.decode("latin1"))
        a+=n
tr=-1
for p,a,b in walk(0,len(D)):
    k=p[-4:]
    if k=="trak": tr+=1; print("--- track",tr)
    if k=="mvhd": print("mvhd scale",struct.unpack(">I",D[a+12:a+16])[0])
    if k=="mdhd": print("media scale, len",struct.unpack(">II",D[a+12:a+20]) if D[a]==0 else struct.unpack(">IQ",D[a+20:a+32]))
    if k=="hdlr": print(D[a+8:a+12])
    if k=="elst":
        v,n=D[a],struct.unpack(">I",D[a+4:a+8])[0]; print("elst v",v,[struct.unpack(">Iii" if v==0 else ">Qqi",D[a+8+i*(12 if v==0 else 20):a+8+(i+1)*(12 if v==0 else 20)]) for i in range(n)])
    if k in("stts","ctts"):
        n=struct.unpack(">I",D[a+4:a+8])[0]; e=[struct.unpack(">Ii",D[a+8+8*i:a+16+8*i]) for i in range(n)]; print(k,n,e[:8],"...",e[-3:])
    if k=="stss": n=struct.unpack(">I",D[a+4:a+8])[0]; print("key frames",struct.unpack(">%dI"%n,D[a+8:a+8+4*n]))
    if k=="stsz": print("samples",struct.unpack(">II",D[a+4:a+12]))
