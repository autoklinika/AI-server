"""Transakcja operatora. Generator dołącza część administracyjną i dane."""
import ast,base64,fcntl,hashlib,json,runpy,signal,zlib,time
DATA=ast.literal_eval(zlib.decompress(base64.b64decode(PAYLOAD)).decode())
ST='AI-server/deploy/stage-k/'
OLD={
    ST+'k3_openwebui.py':('480c893e78f27f1878d992ae77bea0d2fce592c16bf2c4b68a24934f5cbaf74b',0o700),
    ST+'k5_run.py':('58d5d4d604709f55bf51b1ba706b9ea5e92317cc28c49421047f05ac7867e7c2',0o755),
    ST+'k5_monitor.py':('d3e4d686e521b0db4e636255a623f0caabcea637276c3533384e83ecba353cbd',0o775),
    ST+'restore_validate.py':('fac61e87156e1fbecc17252ce9a91a812b54dd77d3d65fac49ef4d63fc2bf6b5',0o664),
    'ai-lab-p01/campaign.py':('f166572d509c42512a1f4cf1e8525198a66e3b3919782cd16e1043dda58868b7',0o600),
    'lab-p15':('daf885090fac95e12f46faf069fa9e2a0bcc4e7330f2198c5b330c5fd3c75df1',0o700)}
LINK='ai-lab-p01/lab-command'
KEEP={LINK:'aa2756bb6093a78862a88d8f6b1b612e461eb99784979c464458c76f6d211715',
'ai-lab-p01/switch.py':'1cfccb904e15d674e9271f5fc108e1669f7aaaf9c4c80869991bdf9177cac812',
'ai-lab-p01/p15.py':'afc68e47c9e5da3bcb99735a8d7f73d166bff8ae237bb2856f0c46d162bd0182'}
def sha(data):return hashlib.sha256(data).hexdigest()
def state(p):
    if not exists(p):return None
    st=p.lstat()
    require(st.st_uid==os.getuid() and st.st_gid==os.getgid() and st.st_nlink==1,p)
    if stat.S_ISLNK(st.st_mode):return os.readlink(p)
    require(stat.S_ISREG(st.st_mode) and not os.listxattr(p),p)
    return sha(p.read_bytes()),stat.S_IMODE(st.st_mode)
def before(k):
    return OLD.get(k,LINK if k.startswith('lab-') else None)
def after(k):
    return sha(DATA[k]),(0o700 if k.startswith('lab-') or k.startswith(ST) else 0o600)
class Bundle:
    owner=0
    def __init__(self,home,base):
        self.home,self.base=home,base
        self.lab=home/'ai-lab-p01'
        self.j=self.lab/'rollback-114'
        self.d=home/'.config/systemd/user/ai-opencode.service.d'
        self.mode=base/'etc/ai-platform/mode'
    def phase(self,label):
        write(self.j/'state',label.encode(),0o600)
    def step(self):pass
    def admin(self,op):
        subprocess.run(['/usr/bin/sudo','-n','/usr/bin/python3','-ISB','-c',ADMIN,op],check=True)
    def reload(self):
        subprocess.run(['/usr/bin/systemctl','--user','daemon-reload'],check=True,timeout=45)
    def guard(self):
        require(not exists(self.mode/'lab') and not exists(self.lab/'pending.json'),'LAB lub dziennik')
        for k,h in KEEP.items():
            parents(self.home/k,os.getuid())
            require(state(self.home/k)==(h,0o700 if k==LINK else 0o600),k)
        for k in DATA:
            p=self.home/k
            parents(p,os.getuid())
            require(p.parent==self.d or p.parent.is_dir(),p)
    def verify(self,new):
        self.guard()
        for k in DATA:require(state(self.home/k)==(after(k) if new else before(k)),k)
        if new:
            for k,v in ROOT_FILES.items():
                p=self.base/k
                require(not p.is_symlink() and p.stat().st_uid==self.owner and p.read_bytes()==v,p)
        else:
            require(not exists(self.d),self.d)
            root('check',self.base,self.owner,ROOT_FILES,None,None)
    def audit(self,new):
        s=runpy.run_path(str(self.lab/'switch.py'))
        s['stage']()
        s['power']()
        for tier in ('daily','weekly','monitor'):
            t=s['unit']('ai-platform-stage-k-'+tier,True,'.timer')
            due=int(s['cmd']('date','-d',t['NextElapseUSecRealtime'],'+%s'))
            require(time.time()+4*45+120<due,'Blisko kopii lub monitora '+tier)
        for n in s['ORDER']:
            flags=['--user'] if n in s['USER'] else []
            require(s['cmd']('systemctl',*flags,'show',n+'.service','-p','NeedDaemonReload','--value')=='no',n)
        receipt=json.loads((self.lab/'receipt-1797718789.json').read_text())
        if new:
            for key,raw in DATA.items():
                if key.startswith('.config/'):receipt['hashes'][str(self.home/key)]=sha(raw)
            for key,raw in ROOT_FILES.items():
                if key.startswith('etc/systemd/'):receipt['hashes'][str(self.base/key)]=sha(raw)
            runpy.run_path(str(self.lab/'controller.py'))['verify_install']()
        s['validate'](receipt)
        units={}
        for n in s['ORDER']:
            u=s['unit'](n)
            require(s['active'](u) and not u.get('Job'),n)
            units[n]=(u['MainPID'],u['NRestarts'])
        c=runpy.run_path(str(self.lab/'campaign.py'))
        return units,c['snapshot']()
    def check(self):
        require(not exists(self.j),self.j)
        self.verify(False)
        return self.audit(False)
    def undo(self):
        self.guard()
        require(not self.j.is_symlink() and self.j.is_dir() and
                (self.j/'state').read_text() in ('READY','APPLIED','UNDO'),self.j)
        if (self.j/'state').read_text()=='APPLIED':
            self.verify(True)
        root('inspect',self.base,self.owner,ROOT_FILES,None,None)
        for k in DATA:
            require(state(self.home/k) in (before(k),after(k)),k)
            if k in OLD:require(state(self.j/Path(k).name)==(OLD[k][0],0o600),k)
        self.phase('UNDO')
        for k in reversed(DATA):
            p=self.home/k
            if state(p)==before(k):continue
            require(state(p)==after(k),p)
            if k in OLD:
                data=(self.j/p.name).read_bytes()
                require(sha(data)==OLD[k][0],p)
                write(p,data,OLD[k][1])
            elif before(k)==LINK:
                with tempfile.TemporaryDirectory(dir=p.parent) as tmp:
                    link=Path(tmp)/'link'
                    link.symlink_to(LINK)
                    os.replace(link,p)
            else:p.unlink()
            syncdir(p.parent)
        if self.d.exists():
            self.d.rmdir()
            syncdir(self.d.parent)
        self.reload()
        self.guard()
        self.admin('undo')
        self.verify(False)
        result=self.audit(False)
        self.phase('RESTORED')
        return result
    def apply(self):
        orig=self.check()
        self.j.mkdir(0o700)
        syncdir(self.lab)
        for k in OLD:
            data=(self.home/k).read_bytes()
            require(sha(data)==OLD[k][0],k)
            write(self.j/Path(k).name,data,0o600)
        self.phase('READY')
        try:
            self.admin('install')
            self.d.mkdir(0o700)
            syncdir(self.d.parent)
            self.step()
            for k,data in DATA.items():
                p=self.home/k
                require(state(p)==before(k),p)
                write(p,data,after(k)[1])
                self.step()
            self.reload()
            self.verify(True)
            require(orig==self.audit(True),'Zmiana PID, restartu lub WARM')
            self.phase('APPLIED')
        except BaseException:
            require(self.undo()==orig,'Sprawdź PID i WARM po cofnięciu')
            raise

def main():
    os.umask(0o077)
    op,=sys.argv[1:] or ['check']
    require(op in ('check','apply','undo') and os.getuid()==os.getgid()==1000 and
            os.uname().nodename=='harrypotter-AI-Series' and Path.home()==Path('/home/harrypotter'),'Host lub tryb')
    b=Bundle(Path.home(),Path('/'))
    if op!='check':
        require(sys.stdin.isatty() and sys.stdout.isatty() and
                input('Potwierdź zgodę, okno bez zadań i kopii. Wpisz '+op+' V114 > ')==op+' V114','Anulowano')
        subprocess.run(['/usr/bin/sudo','-v'],check=True)
    with open('/srv/ai-data/platform/backup-status/stage-k/run.lock','rb') as guard:
        fd=os.open(b.lab,os.O_DIRECTORY|os.O_NOFOLLOW)
        fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        fcntl.flock(guard,fcntl.LOCK_SH|fcntl.LOCK_NB)
        def stop(*args):
            for sig in signals:signal.signal(sig,signal.SIG_IGN)
            raise InterruptedError()
        signals=(signal.SIGHUP,signal.SIGTERM,signal.SIGINT)
        for sig in signals:signal.signal(sig,stop)
        if op=='undo':
            b.guard()
            s=runpy.run_path(str(b.lab/'switch.py'))
            s['stage']()
            s['power']()
            require(all(s['active'](s['unit'](n)) for n in s['ORDER']),'Stan usług')
            runpy.run_path(str(b.lab/'campaign.py'))['snapshot']()
        getattr(b,op)()
        print('OK',op)
if __name__=='__main__':main()
