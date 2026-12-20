"""P1.6D. Budowa odrębnego wariantu z zapisem danych także przy błędzie."""
from pathlib import Path
import hashlib,os,subprocess,sys
src=Path(__file__).resolve().parent
dst=src.parent/'p16d'
os.umask(0o077)
def read(name,pin):
    data=(src/name).read_bytes()
    if hashlib.sha256(data).hexdigest()!=pin:raise ValueError(name)
    return data.decode()
def sub(text,a,b):
    if text.count(a)!=1:raise ValueError(a)
    return text.replace(a,b)
c=read('p16.c','7098bb99682a8d213c2b5b7b0bfa17580ab8076853f1e65310aa240600cab800')
run=read('run.py','dbec9bc2f644a5711c03f6aaba7463a488d669a9e309d24fd21bfa46a08957fa')
build=read('build.py','7ec6edc054a451c9536455d9fbb416b6062fad05200167fee257aa5ba5c07488')
c=sub(c,'static int execute(','''static int (*sync_gpu)(void);
static _Float16 snapshot[LEN];
static int dump(int index,const char *kind,const void *ptr,size_t bytes){
    char path[80];
    snprintf(path,sizeof path,"round%d-%s.bin",index,kind);
    FILE *f=fopen(path,"wbx");
    if(!f)return 1;
    size_t written=fwrite(ptr,1,bytes,f);
    return fclose(f)!=0 || written!=bytes;
}
static int execute(''')
c=sub(c,'    for(int r=0;r<3;r++){','    int failed=0;\n    for(int r=0;r<3;r++){')
c=sub(c,'        int bad=0;',r'''#if defined(CPU_TEST) && defined(INJECT)
        y[7]=999;
#endif
        memcpy(snapshot,y,sizeof(y));
        int sync_rc=sync_gpu ? sync_gpu() : 0;
        int bad=0,early=0,changed=0,sentinel=0;
        for(int i=0;i<LEN;i++){
            int wrong=(float)snapshot[i]!=(float)ref[i];
            if(wrong || (float)y[i]!=(float)ref[i]){
                if(early<5 && wrong)printf("DIFF %d %d %d %g %g\n",i/N,i%N,ref[i],(double)snapshot[i],(double)y[i]);
                early+=wrong;
            }
            changed+=memcmp(&snapshot[i],&y[i],sizeof(y[i]))!=0;
            sentinel+=snapshot[i]==999;
        }
        printf("SYNC rc=%d early=%d changed=%d sentinel=%d\n",sync_rc,early,changed,sentinel);
        REQUIRE(!dump(r+1,"A",x,sizeof(x)) && !dump(r+1,"B",w,sizeof(w)));
        REQUIRE(!dump(r+1,"ref",ref,sizeof(ref)) && !dump(r+1,"pre",snapshot,sizeof(y)) && !dump(r+1,"post",y,sizeof(y)));''')
c=sub(c,'        REQUIRE(!bad);','        if(bad || early || changed || sync_rc){failed=1;break;}')
c=sub(c,'a->ReleaseSessionOptions(opt);\n    return 0;', 'a->ReleaseSessionOptions(opt);\n    return failed;')
c=sub(c,'    GET(h,hipInit,unsigned);','    sync_gpu=dlsym(h,"hipDeviceSynchronize");REQUIRE(sync_gpu);\n    GET(h,hipInit,unsigned);')
c=sub(c,'    REQUIRE(!execute(a,e));REQUIRE(!paths());','    int failed=execute(a,e);REQUIRE(!paths());')
c=sub(c,'    a->ReleaseEnv(e);','    a->ReleaseEnv(e);REQUIRE(!failed);')
dst.mkdir(mode=0o700)
os.chdir(dst)
Path('p16.c').write_text(c)
Path('build.py').write_text(build)
subprocess.run(['/usr/bin/python3','-IB','build.py'],check=True)
pin=hashlib.sha256(Path('probe').read_bytes()).hexdigest()
run=sub(run,"LAB/'benchmarks/p16'","LAB/'benchmarks/p16d'")
run=sub(run,"'ai-lab-p16-'","'ai-lab-p16d-'")
run=sub(run,'fae7d7b5c4fa52486d28e11140ad93539486a2eae49457c6254b347c99d4b661',pin)
Path('run.py').write_text(run)
print('run.py',hashlib.sha256(Path('run.py').read_bytes()).hexdigest())
