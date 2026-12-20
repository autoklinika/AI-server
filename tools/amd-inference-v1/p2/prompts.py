"""Wyłącznie tokenizacja syntetycznych danych w LAB."""
from pathlib import Path
import ctypes as c,hashlib,json,os
os.umask(0o077)
root=Path(__file__).resolve().parent
os.chdir(root)
model=root.parents[1]/'models/Qwen4-35B-A3B-fp16-ve-fp16-int4-rtn-gs32/ddd740721c058a6cb261f39b37251c7f224fc874'
lib=c.CDLL(str(root/'lib/libonnxruntime-genai.so'))
P=c.c_void_p
def api(name,ret,*args):
    fn=getattr(lib,'Oga'+name);fn.restype=ret;fn.argtypes=args
    return fn
def ok(err):
    if err:raise RuntimeError(api('ResultGetError',c.c_char_p,P)(err))
tok=P()
ok(api('CreateTokenizerFromPath',P,c.c_char_p,c.POINTER(P))(os.fsencode(model),c.byref(tok)))
def count(s):
    seq=P()
    ok(api('CreateSequences',P,c.POINTER(P))(c.byref(seq)))
    try:
        ok(api('TokenizerEncode',P,P,c.c_char_p,P)(tok,s.encode(),seq))
        return api('SequencesGetSequenceCount',c.c_size_t,P,c.c_size_t)(seq,0)
    finally:api('DestroySequences',None,P)(seq)
head='<|im_start|>system\nReasoning effort is set to off.<|im_end|>\n<|im_start|>user\nRejestr pomiarów. Zapamiętaj trzy kody kontrolne.\n'
tail='\nPodaj kody kontrolne ALFA, BETA i GAMMA w tej kolejności, w pierwszej linii, oddzielone spacjami. W drugiej linii zacznij wypisywać kolejne liczby od 1 do 500, rozdzielone przecinkiem i spacją. Bez wstępu ani komentarza.<|im_end|>\n<|im_start|>assistant\n<think></think>'
keys=['ALFA','BETA','GAMMA']
lines=[f'Pomiar {i:05d}, sektor {i%43:02d}, odczyt {(i*137+59)%997:03d}.\n' for i in range(5000)]
data={}
for cap in (2048,16384,32768,65536):
    wanted=cap-256
    codes=[str(100000+int(hashlib.sha256(f'p2v1-{cap}-{key}'.encode()).hexdigest()[:8],16)%900000) for key in keys]
    def make(n):
        parts=lines[:n]
        for j,key in reversed(list(enumerate(keys))):
            parts.insert(n*[1,5,9][j]//10,f'Kod kontrolny {key} = {codes[j]}\n')
        return head+''.join(parts)
    lo,hi=0,len(lines)
    while hi-lo>1:
        mid=(hi+lo)//2
        if count(make(mid)+tail)<=wanted:lo=mid
        else:hi=mid
    body=make(lo)
    text=body+' x'*(max(0,wanted-count(body+tail)-1))+tail
    assert count(text)==wanted and all(text.count(x)==1 for x in codes)
    name=f'input-{cap}.txt'
    with open(name,'xb') as f:f.write(text.encode())
    data[str(cap)]=dict(input=wanted,codes=codes,sha=hashlib.sha256(text.encode()).hexdigest(),
      positions=[count(text[:text.index(x)]) for x in codes])
    print(cap,data[str(cap)],flush=True)
api('DestroyTokenizer',None,P)(tok)
with open('inputs.json','x') as f:json.dump(data,f,indent=2)
