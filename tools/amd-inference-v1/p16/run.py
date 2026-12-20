"""Jednorazowy test P1.6. Bez argumentów tylko odczyt. Wymaga P1.5 OK."""
import fcntl,hashlib,json,os,runpy,signal,stat,subprocess,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parent
LAB=Path('/srv/ai-data/lab/amd-inference-v1')
TOOLS=Path.home()/'ai-lab-p01'
BIN=ROOT/'probe'
PINS={'controller.py':'612b8fcf6e6cb85a48057dedc8413400cd824d51833836ff82b1027a54ff3854',
      'ai_mode.py':'fa48760b8180308465bb5b653a09873288e789275c24da2701a02617eee35a5a',
      'campaign.py':'db91eea63f49211569d5c0251fe077544c7611e66f12fa1e9b0965781cc5b843',
      'p15.py':'280ca7eadad0f2d3d34355f235444d0a732ce48a2269c1aaf61be0179169c011',
      'switch.py':'1874e4a5bc6528adc5d00f03e781744f202785de842cdc6dfc6f95b3373c26c7'}
PROBE_SHA='fae7d7b5c4fa52486d28e11140ad93539486a2eae49457c6254b347c99d4b661'
def need(ok,msg):
    if not ok:raise RuntimeError(msg)
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
def pinned(f,h):
    st=f.lstat()
    need(f.resolve()==f and stat.S_ISREG(st.st_mode) and st.st_uid==os.getuid()
         and st.st_nlink==1 and stat.S_IMODE(st.st_mode)==0o600 and sha(f)==h,'Integralność '+f.name)
def profile(rows):
    need(isinstance(rows,list),'Format profilu')
    ops=[]
    for row in rows:
        if row.get('cat')!='Node':continue
        args=row.get('args',{})
        op=args.get('op_name')
        provider=args.get('provider')
        if op in ('MemcpyFromHost','MemcpyToHost'):continue
        need(provider=='LAB-HIP' and op=='MatMul','Niepotwierdzony GPU lub dodatkowy operator '+str((provider,op)))
        ops.append(row['name'])
    need(len(ops)==3,'Liczba wykonań MatMul '+str(len(ops)))
    return ops
def evidence(work,rc,log):
    lines=log.splitlines()
    need(rc==0 and lines[-1:]==['P16_OK'],'Kod sondy '+str(rc)+', sprawdź probe.log')
    need([x for x in lines if x.startswith('ASSIGN ')]==['ASSIGN LAB-HIP MatMul LAB_MM'],'Przypisanie')
    need([x for x in lines if x.startswith('CHECK ')]==['CHECK %d 65536 0'%i for i in (1,2,3)],'Wynik')
    files=list(work.glob('profile*.json'))
    need(len(files)==1 and not files[0].is_symlink() and 'PROFILE '+files[0].name in lines,'Profil')
    return profile(json.loads(files[0].read_bytes()))
def command(original,u,work,pci,t):
    argv=original(u,work,pci,t)
    need(argv[-3:]==[str(BIN),'P1.5',pci],'Argumenty systemd')
    argv[-2]='P1.6'
    return argv
def pre(d,b):
    s,p=d['s'],d['p']
    need(d['describe'](b)=='LAB' and b.get('probe')=='OK' and b.get('cold'),'Stan LAB i P1.5')
    p.gone(b['probe_unit'])
    d['verify_install']()
    s.validate(b)
    need(all(s.off(s.unit(n)) for n in s.ORDER),'Usługi')
    s.power()
    s.workers()
    s.gpu_errors(0)
    need(not s.ports() and not s.kfd_queues() and s.npu_state()=='suspended','Zajęte zasoby')
    pci=p.topology()
    need(pci==b['pci'],'Zmiana GPU')
    t=s.seconds(s.unit(s.ROUTERS[0])['TimeoutStartUSec'])
    b['limit']=d['stage']()
    need(t>0 and time.time()+4*t+b['reserve']+b['budget']<b['limit'],'Okno Stage K')
    need(os.statvfs(LAB/'results').f_bavail>0,'Dysk')
    return pci,t,p.health()
def run(d,b,prior):
    s,p=d['s'],d['p']
    d['idle']()
    pci,t,health=pre(d,b)
    s.gate(b)
    u='ai-lab-p16-'+os.urandom(8).hex()+'.service'
    work=LAB/'results'/u
    work.mkdir(mode=0o700)
    print('Wyniki',work,flush=True)
    b.update(probe_unit=u,probe_limit=t,pci=pci)
    result={'unit':u,'pci':pci,'before':health,'status':'STARTING','started_ns':time.time_ns()}
    def save():
        tmp=work/'status.tmp'
        tmp.write_text(json.dumps(result,indent=2))
        tmp.replace(work/'status.json')
    save()
    original=p.command
    p.BIN=BIN
    p.command=lambda *args:command(original,*args)
    p.qualify=lambda rc,log:result.update(nodes=evidence(work,rc,log))
    try:
        try:
            pinned(BIN,PROBE_SHA)
            BIN.chmod(0o700)
            p.probe(b,work)
        finally:
            BIN.chmod(0o600)
            s.ready(lambda:p.gone(u),t)
            s.ready(lambda:need(not s.devices(settling=True),'Zajęte urządzenie'),t)
            result['after']=p.health()
            need(s.STATE.read_bytes()==prior,'Zmiana kampanii')
            d['idle']()
            s.validate(b)
            d['verify_install']()
            d['stage']()
        need(len(result['nodes'])==3,'Brak dowodu')
        result['status']='PASS'
    except BaseException as e:
        result.update(status='STOP',reason=str(e)[:300])
        raise
    finally:
        result['ended_ns']=time.time_ns()
        save()
    print('P1.6 PASS. LAB pozostaje aktywny.')
def main():
    os.umask(0o077)
    need(sys.argv[1:] in ([],['test']),'Argument')
    need(os.getuid()==1000 and os.uname().nodename=='harrypotter-AI-Series','Host')
    need(ROOT==LAB/'benchmarks/p16' and TOOLS.resolve()==TOOLS,'Katalog')
    for f in (ROOT,LAB,LAB/'results',TOOLS):
        need(f.resolve()==f and f.is_dir() and f.stat().st_uid==os.getuid() and not f.stat().st_mode&0o077,'Uprawnienia '+str(f))
    fd=os.open(TOOLS,os.O_DIRECTORY|os.O_NOFOLLOW)
    fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
    for k,h in PINS.items():pinned(TOOLS/k,h)
    pinned(BIN,PROBE_SHA)
    d=runpy.run_path(str(TOOLS/'controller.py'))
    s,p=d['s'],d['p']
    prior=s.STATE.read_bytes()
    b=json.loads(prior)
    print('Pliki P1.5',p.verify(),flush=True)
    print('Kontrola',pre(d,b),flush=True)
    if len(sys.argv)==1:return
    need(sys.stdin.isatty() and sys.stdout.isatty(),'Terminal lokalny')
    subprocess.run(['/usr/bin/sudo','-v'],env=s.ENV,check=True)
    def stop(*args):
        for sig in signals:signal.signal(sig,signal.SIG_IGN)
        raise InterruptedError('Przerwanie')
    signals=(signal.SIGINT,signal.SIGTERM,signal.SIGHUP)
    for sig in signals:signal.signal(sig,stop)
    with d['freeze'](),d['c'].local_hooks(stage=d['stage'],stopped_ok=d['allowed_off']):
        need(s.STATE.read_bytes()==prior,'Dziennik')
        run(d,b,prior)
if __name__=='__main__':
    try:main()
    except Exception as e:
        print('STOP P1.6',type(e).__name__,str(e),file=sys.stderr)
        sys.exit(1)
