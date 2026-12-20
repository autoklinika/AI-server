"""Generator grafu ONNX i sondy P1.6. Bez pobierania zależności."""
from pathlib import Path
import hashlib,os,subprocess
root=Path(__file__).resolve().parent
lab=root.parent.parent
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
def num(i):
    return bytes([i]) if i<128 else bytes([128+i%128])+num(i//128)
def field(i,v):
    if isinstance(v,int):return num(i*8)+num(v)
    return num(i*8+2)+num(len(v))+v
def info(name):
    shape=field(1,field(1,256))*2
    tensor=field(1,10)+field(2,shape)
    return field(1,name)+field(2,field(1,tensor))
node=field(1,b'A')+field(1,b'B')+field(2,b'Y')+field(3,b'LAB_MM')+field(4,b'MatMul')
graph=field(1,node)+field(2,b'P16')+field(11,info(b'A'))+field(11,info(b'B'))+field(12,info(b'Y'))
model=field(1,9)+field(2,b'LAB')+field(7,graph)+field(8,field(2,17))
if __name__=='__main__':
    os.umask(0o077)
    os.chdir(root)
    inc=lab/'manifests/p15'
    for f,h in [(root.parent/'p15/p15.c','526e57675ead86eb8e7229496f1d2128e97ad96e015f637e39b6b98b87e43176'),
                (inc/'onnxruntime_c_api.h','43d584f596ef66820421317df32a79a95fc1d39ee46cb3971a870c08d8ba4baa'),
                (inc/'onnxruntime_ep_c_api.h','b64036772115dbc6f06a900487ce22d34e862100db03e2ad62210758e27a19b2'),
                (inc/'onnxruntime_error_code.h','5ce3b054e798eced8d14f5b86e98692fd33470463f96194ce0700a2d53dd8721')]:
        if f.resolve()!=f or sha(f)!=h:raise RuntimeError(f)
    Path('graph.h').write_text('static const unsigned char model[]={'+','.join(map(str,model))+'};\n')
    for binary,flags in [('probe',[]),('cpu-check',['-DCPU_TEST'])]:
        subprocess.run(['/usr/bin/cc','-std=gnu17','-O2','-Wall','-Wextra','-Werror','-I'+str(inc),*flags,'p16.c','-ldl','-o',binary],check=True)
        Path(binary).chmod(0o600)
        print(binary,sha(Path(binary)))
