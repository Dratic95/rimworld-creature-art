# /// script
# requires-python = ">=3.10"
# dependencies = ["pillow", "zstandard", "texture2ddecoder"]
# ///
"""Unpack RimWorld 1.7 creature textures to PNG, to LOOK AT AND MEASURE on this PC only. Never upload them or use them as image references.
  uv run read_game_art.py OUTDIR ["C:/path/to/RimWorld"]"""
import zipfile,struct,os,re,sys
import zstandard,texture2ddecoder
from PIL import Image
from concurrent.futures import ProcessPoolExecutor
G=(sys.argv[2] if len(sys.argv)>2 else "C:/Program Files (x86)/Steam/steamapps/common/RimWorld").rstrip("/\\")+"/"; OUT=(sys.argv[1] if len(sys.argv)>1 else "game_art")+"/"
EB=[8,8,8,8,8,9,9,8,8,6,7]; IB=[8]*10+[4]; ORDER=[9,6,10,5,1,3,4,0,2,7,8]; M=(1<<64)-1
def rgb(e,p):
    a=e[2]; b=(e[3]+a)&127; v=[(e[0]+a)&127,(e[1]+b)&127,a,b,(e[4]+a)&127,(e[5]+b)&127]
    return sum(x<<(p+7*i) for i,x in enumerate(v))
unpad=lambda v:(v&1)|((v>>1)&0x7FFFFFFE)
def join(s,total,need):
    cmd=s[:total]; cnt=[cmd.count(c) for c in range(11)]; n=total; ea=[0]*11; xa=[0]*11
    for c in ORDER: ea[c]=n; n+=cnt[c]*EB[c]
    for c in ORDER: xa[c]=n; n+=cnt[c]*IB[c]
    assert n==len(s)
    out=[]; u=struct.unpack_from
    for j in range(need):
        c=cmd[j]; e=s[ea[c]:ea[c]+EB[c]]; x=xa[c]; ea[c]+=EB[c]; xa[c]+=IB[c]
        if c==6: lo=0x40|rgb(e,7)|e[6]<<49|e[7]<<56|e[8]<<63; hi=u('<Q',s,x)[0]
        elif c==9: lo=0x40|rgb(e,7)|0xFFFE000000000000; hi=u('<Q',s,x)[0]
        elif c==5: lo=0x20|e[0]<<6|rgb(e[1:],8)|e[7]<<50|e[8]<<58; hi=e[8]>>6|unpad(u('<I',s,x)[0])<<2|unpad(u('<I',s,x+4)[0])<<33
        elif c==10: lo=0x20|rgb(e,8)|0xFF<<50|e[6]<<58; hi=e[6]>>6|unpad(u('<I',s,x)[0])<<2
        else: lo=u('<Q',e)[0]; hi=u('<Q',s,x)[0]
        out.append(struct.pack('<QQ',lo&M,hi&M))
    return b''.join(out)
def one(a):
    path,name,off,cs,dst=a
    with open(path,'rb') as f:
        f.seek(off); h=f.read(30); n,e=struct.unpack('<HH',h[26:30]); f.seek(n+e,1); d=zstandard.ZstdDecompressor().decompressobj().decompress(f.read(cs))
    H,W=struct.unpack_from('<II',d,12); mips=max(1,struct.unpack_from('<I',d,28)[0]); fmt=struct.unpack_from('<I',d,128)[0]
    if fmt not in (98,99): return 0
    bl=lambda i:max(1,(max(1,W>>i)+3)//4)*max(1,(max(1,H>>i)+3)//4)
    raw=join(d[148:],sum(bl(i) for i in range(mips)),bl(0))
    os.makedirs(os.path.dirname(dst),exist_ok=True)
    Image.frombytes('RGBA',(W,H),texture2ddecoder.decode_bc7(raw,W,H),'raw','BGRA').save(dst); return 1
if __name__=='__main__':
    jobs=[]
    for n in ["Core","Anomaly","Biotech","Ideology","Odyssey"]:
        p=G+("" if n=="Core" else "Data/"+n+"/")+"Assets.zip"
        for i in zipfile.ZipFile(p).infolist():
            f=i.filename
            if '/Pawn/' in f and re.search('_(south|east|north)\.',f,re.I) and not re.search('Humanlike|Wounds|Hairs|Attach|Overlay|Dess|Pack|Swim|Flying|Ancient|_mask',f,re.I):
                jobs.append((p,f,i.header_offset,i.compress_size,OUT+n+'/'+os.path.basename(f).split('.')[0]+'.png'))
    with ProcessPoolExecutor(6) as ex: print(len(jobs),sum(ex.map(one,jobs,chunksize=8)))
