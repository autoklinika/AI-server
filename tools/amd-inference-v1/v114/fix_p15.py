"""LAB V1.22. Poprawka operatora P1.5 bez uruchamiania testu."""
import fcntl, hashlib, json, os, runpy, stat, sys, tempfile
from pathlib import Path
PINS={'p15.py': ('e4f61f4173ed80a8c6aabbfe4cc351ca28e20bfab8a0b5c718037066e6a676e8', '280ca7eadad0f2d3d34355f235444d0a732ce48a2269c1aaf61be0179169c011'), 'campaign.py': ('d624ff97065ad3eae6a2e764dfd9415f3d1584940ef186b49a8b1df5f2ffa6ed', 'db91eea63f49211569d5c0251fe077544c7611e66f12fa1e9b0965781cc5b843'), 'controller.py': ('3c015c18ec4983add6541c5d0127b6aefc022c6a454373e30c445a0deaaa133a', '612b8fcf6e6cb85a48057dedc8413400cd824d51833836ff82b1027a54ff3854')}
OPS={'p15.py': [('start_new_session=True', 'process_group=0'), ("check(p.poll() is None and time.monotonic()-start<t,'Start sondy')", "if p.poll() is not None:\n                    check(False,'Start sondy, kod '+str(p.returncode)+'. Sprawdź probe.log')\n                check(time.monotonic()-start<t,'Timeout startu sondy')")], 'campaign.py': [('e4f61f4173ed80a8c6aabbfe4cc351ca28e20bfab8a0b5c718037066e6a676e8', '280ca7eadad0f2d3d34355f235444d0a732ce48a2269c1aaf61be0179169c011')], 'controller.py': [('d624ff97065ad3eae6a2e764dfd9415f3d1584940ef186b49a8b1df5f2ffa6ed', 'db91eea63f49211569d5c0251fe077544c7611e66f12fa1e9b0965781cc5b843'), ('    c.probe(b,describe)', "    if b.get('probe_unit'):\n        unit=b['probe_unit']\n        check(b.get('probe')=='STOP' and not b.get('p15_previous')\n              and c.re.fullmatch(r'ai-lab-p15-[0-9a-f]{16}[.]service',unit),'Wymagany przegląd próby')\n        p.gone(unit)\n        path=p.LAB/'results'/unit\n        check(path.resolve()==path and (path/'monitor.jsonl').stat().st_size==0\n              and (path/'probe.log').read_bytes()==b'sudo: interactive authentication is required\\n',\n              'Brak dowodu odmowy sudo przed startem')\n        b['p15_previous']={k:b[k] for k in ('probe_unit','probe','probe_limit','pci','pre')}\n        del b['probe_unit']\n    c.probe(b,describe)"), ("    check(input('Potwierdź wolne okno", "    if op!='p15':check(input('Potwierdź wolne okno")]}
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
    result={}
    for name,pins in PINS.items():
        p=root/name
        raw=content(p)
        idx=pins.index(digest(raw))
        steps=OPS[name]
        text=raw.decode()
        if idx:
            for old,new in reversed(steps):
                need(text.count(new)==1,name)
                text=text.replace(new,old)
        a=text.encode()
        for old,new in steps:
            need(text.count(old)==1,name)
            text=text.replace(old,new)
        b=text.encode()
        need((digest(a),digest(b))==pins,name)
        compile(b,name,'exec')
        result[p]=(a,b,idx)
    return result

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
    need(b['version']==114 and b['phase']=='LAB' and b.get('probe')=='STOP','Stan kampanii')
    need(digest(content(root/'switch.py'))=='1874e4a5bc6528adc5d00f03e781744f202785de842cdc6dfc6f95b3373c26c7','Switch')
    def validate():
        d=runpy.run_path(str(root/'controller.py'))
        s=d['s']
        d['verify_install']()
        need(d['describe'](b)=='LAB','Tryb')
        s.validate(b)
        need(all(s.off(s.unit(n)) for n in s.ORDER),'Usługi')
        d['p'].gone(b['probe_unit'])
        s.power()
        d['stage']()
        s.gpu_errors(0)
        need(content(root/'pending.json')==pending,'Dziennik')
    with open('/srv/ai-data/platform/backup-status/stage-k/run.lock','rb') as guard:
        fcntl.flock(guard,fcntl.LOCK_SH|fcntl.LOCK_NB)
        change(root,fd,1,validate)
    print('V1.22 OK, bez uruchomienia P1.5')
if __name__=='__main__':main()
