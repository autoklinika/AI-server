"""LAB V1.18. Poprawka wyłącznie dla łańcucha operatora V1.14."""
import fcntl, hashlib, json, os, runpy, stat, sys, tempfile
from pathlib import Path
from unittest.mock import patch

PINS = {
    'switch.py': ('1cfccb904e15d674e9271f5fc108e1669f7aaaf9c4c80869991bdf9177cac812', '1874e4a5bc6528adc5d00f03e781744f202785de842cdc6dfc6f95b3373c26c7'),
    'p15.py': ('afc68e47c9e5da3bcb99735a8d7f73d166bff8ae237bb2856f0c46d162bd0182', 'e4f61f4173ed80a8c6aabbfe4cc351ca28e20bfab8a0b5c718037066e6a676e8'),
    'campaign.py': ('1c01b3f481ccbc464689471f51a0bee06b1cd82d964c87ae310a97f2d861919e', 'd624ff97065ad3eae6a2e764dfd9415f3d1584940ef186b49a8b1df5f2ffa6ed'),
    'controller.py': ('feb9b6ae5e452ba936540fc5c321426abfc694e140ba3a7b3c6ee501d0d233c4', '3c015c18ec4983add6541c5d0127b6aefc022c6a454373e30c445a0deaaa133a'),
}
def need(ok,reason):
    if not ok: raise RuntimeError(str(reason))

def digest(data):
    return hashlib.sha256(data).hexdigest()

def content(p):
    st=p.lstat()
    need(stat.S_ISREG(st.st_mode) and st.st_uid==os.getuid() and st.st_nlink==1
         and stat.S_IMODE(st.st_mode)==0o600 and not os.listxattr(p),p)
    return p.read_bytes()

def versions(root):
    old,new=b'(fault|reset|timeout|hang)',br'((?<!\bde)fault|reset|timeout|hang)'
    result={}
    for name,pins in PINS.items():
        p=root/name
        raw=content(p)
        idx=pins.index(digest(raw))
        a=raw if idx==0 else raw.replace(new,old)
        b=a.replace(old,new)
        need(a.count(old)==1 and (digest(a),digest(b))==pins,name)
        compile(b,name,'exec')
        result[p]=(a,b,idx)
        old,new=(pin.encode() for pin in pins)
    return result

def tests(s):
    good=['amdgpu Trusted Memory Zone (TMZ) feature disabled as experimental (default)',
          'amdgpu DEFAULT','amdgpu default settings','']
    bad=['amdgpu GPU fault','amdgpu VM_L2_PROTECTION_FAULT_STATUS','amdgpu pagefault',
         'amdgpu default page fault','amdgpu reset','amdgpu ring timeout','amdgpu hang',
         'MES failed','MES timeout','NVRM: Xid','amdxdna reset','amdxdna error',
         'amdxdna timeout','Out of memory: Killed','amdgpu default reset',
         good[0]+'\namdgpu VM fault']
    for row in good+bad:
        with patch.object(s,'cmd',return_value=row):
            try: s.gpu_errors(0)
            except s.GuardError: need(row in bad,row)
            else: need(row in good,row)
    print('Filtr OK',len(good)+len(bad))

def change(root,fd,index,validate):
    files=versions(root)
    journal=[]
    def write(p,data):
        t,name=tempfile.mkstemp(dir=root)
        try:
            with os.fdopen(t,'wb') as f:
                f.write(data)
                f.flush()
                os.fsync(t)
            os.replace(name,p)
            os.fsync(fd)
        finally: Path(name).unlink(missing_ok=True)
    try:
        for p,(a,b,idx) in files.items():
            if idx==index:continue
            need(content(p)==(a,b)[idx],p)
            journal.append((p,(a,b)[idx],(a,b)[index]))
            write(p,(a,b)[index])
        need(all(v[2]==index for v in versions(root).values()),'Wersja po zapisie')
        validate()
    except BaseException:
        for p,prior,updated in reversed(journal):
            if content(p)==prior:continue
            need(content(p)==updated,p)
            write(p,prior)
        raise

def main():
    os.umask(0o077)
    root=Path.home()/'ai-lab-p01'
    need(os.getuid()==1000 and os.uname().nodename=='harrypotter-AI-Series','Host')
    need(root.resolve()==root and root.stat().st_uid==os.getuid() and not root.stat().st_mode&0o077,'Katalog')
    fd=os.open(root,os.O_DIRECTORY|os.O_NOFOLLOW)
    fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
    need((root/'rollback-114/state').read_text()=='APPLIED','Stan instalacji')
    need(digest(content(root/'ai_mode.py'))=='fa48760b8180308465bb5b653a09873288e789275c24da2701a02617eee35a5a','Tryb')
    versions(root)
    op,=sys.argv[1:]
    need(op in ('apply','revert'),'Opcja')
    if op=='revert':
        need(not os.path.lexists(root/'pending.json') and
             runpy.run_path(str(root/'ai_mode.py'))['mode']()=='production','Tylko po zamknięciu LAB')
        change(root,fd,0,lambda:None)
        return
    pending=content(root/'pending.json')
    b=json.loads(pending)
    need(b['version']==114 and b['phase']=='OPENING' and b.get('warm_released')
         and not b.get('probe_unit'),'Stan kampanii')
    def validate():
        d=runpy.run_path(str(root/'controller.py'))
        s=d['s']
        d['verify_install']()
        need(d['describe'](b)=='LAB_KONTROLA','Tryb')
        s.validate(b)
        need(set(b['stopped'])==set(s.ORDER) and all(s.stopped_ok(b,n,s.unit(n)) for n in s.ORDER),'Usługi')
        s.power()
        d['stage']()
        need(not s.ports(),'Nasłuch')
        tests(s)
        s.gpu_errors(0)
        s.gpu_errors(b['since'])
        need(content(root/'pending.json')==pending,'Dziennik')
        print('Kontrola bez urządzeń OK, wymagane lab-review')
    with open('/srv/ai-data/platform/backup-status/stage-k/run.lock','rb') as guard:
        fcntl.flock(guard,fcntl.LOCK_SH|fcntl.LOCK_NB)
        change(root,fd,1,validate)
if __name__=='__main__':main()
