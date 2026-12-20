"""Jednorazowy test P1.7. Bez argumentów tylko odczyt. Wymaga P1.5 OK."""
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
PROBE_SHA='87bc10ec39508bad8cf59ec068407cc97c88794ccc642455a9ad77f0471fb27d'
def need(ok,msg):
    if not ok:raise RuntimeError(msg)
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
def pinned(f,h):
    st=f.lstat()
    need(f.resolve()==f and stat.S_ISREG(st.st_mode) and st.st_uid==os.getuid()
         and st.st_nlink==1 and stat.S_IMODE(st.st_mode)==0o600 and sha(f)==h,'Integralność '+f.name)
REV="ddd740721c058a6cb261f39b37251c7f224fc874"
REPO="amd/Qwen4-35B-A3B-fp16-ve-fp16-int4-rtn-gs32"
MODEL=LAB/'models'/REPO.split('/')[1]/REV
M=LAB/'manifests/p17'
EXE={'clang++':'c7a024f04a32cc52c992ead9f123c7b8ad1edc292578a248d51207db9511bcc1',
     'ld.lld':'4f2427adf4e3681a81a6fda070d42ce0dacb88a6c60e615153de8d4aa172a1c6',
     'hip-compiler':'9937327f7ad1c831b55f1fcb4ce91717cd1e09eda080049676217bc8cb1d0a74'}
def verify_model():
    pinned(M/'origin.json','575b4856c1c517a5456c1b078c208c048637e90d69d567482a1bcffadb366255')
    j=json.loads((M/'origin.json').read_bytes())
    need(j['id']==REPO and j['sha']==REV and MODEL.resolve()==MODEL,'Rewizja')
    files=j['files']
    need(set(files)=={f.name for f in MODEL.iterdir()},'Niepełny lub zmieniony katalog')
    rows=(M/'SHA256SUMS').read_text().splitlines()
    sums={row[66:]:row[:64] for row in rows}
    need(len(rows)==len(files)==len(sums)==16,'Manifest')
    for n,f in files.items():
        path=MODEL/n
        st=path.lstat()
        need(stat.S_ISREG(st.st_mode) and st.st_size==f['size'] and st.st_uid==os.getuid()
             and not st.st_mode&0o077 and st.st_nlink==1,n)
        with path.open('rb') as stream:
            digest=hashlib.sha256()
            while True:
                offset=stream.tell()
                block=stream.read(8<<20)
                if not block:break
                digest.update(block)
                if n.endswith('.onnx.data'):
                    os.posix_fadvise(stream.fileno(),offset,len(block),os.POSIX_FADV_DONTNEED)
            h=digest.hexdigest()
        need(h==sums[n],'SHA256 '+n)
        if 'lfs' in f:need(h==f['lfs']['sha256'],n)
        else:need(hashlib.sha1(b'blob '+str(f['size']).encode()+bytes([0])+path.read_bytes()).hexdigest()==f['blobId'],n)
    cfg=json.loads((MODEL/'genai_config.json').read_bytes())
    for name in ('decoder','embedding','vision','engram'):
        opts=cfg['model'][name]['session_options']
        need(opts['session.disable_cpu_ep_fallback']=='1' and
             opts['provider_options'][0]['AMDGPU']['profile']=='hip','Konfiguracja '+name)
    return sum(f['size'] for f in files.values())
def vm():
    return {r.split()[0]:int(r.split()[1]) for r in Path('/proc/vmstat').read_text().splitlines()
            if r.split()[0] in ('pswpout','oom_kill')}
def budgets():
    mem={r.split(':')[0]:int(r.split()[1])*1024 for r in Path('/proc/meminfo').read_text().splitlines()}
    high=sum(int(r.split()[1]) for r in Path('/proc/zoneinfo').read_text().splitlines() if r.split()[:1]==['high'])*os.sysconf('SC_PAGE_SIZE')
    available=mem['MemAvailable']
    reserve=max(high,mem['MemTotal']-available)
    base=vm()
    need(set(base)=={'pswpout','oom_kill'} and available>reserve+high and high>0,'RAM lub swap')
    time.sleep(1)
    need(vm()==base,'Aktywny swap lub OOM')
    return dict(maximum=available,soft=available-reserve,watermark=high,baseline=base)
def command(original,u,work,pci,t,limits,stop):
    args=original(u,work,pci,t)
    need(args[-3:]==[str(BIN),'P1.5',pci],'Argumenty systemd')
    for i,x in enumerate(args):
        if x.startswith('--property=TimeoutStopSec='):args[i]='--property=TimeoutStopSec='+str(stop)
        if x.startswith('--setenv=LD_LIBRARY_PATH='):args[i]+=':'+str(LAB/'runtimes/xml-tools/usr/lib/x86_64-linux-gnu')
    args[-2]='P1.7'
    return args[:-3]+['--setenv=PATH='+str(ROOT/'bin')+':/usr/bin:/bin',
        '--setenv=AMDGPU_EP_PATH='+str(LAB/'runtimes/hipep-0.5.6/lib/libamdgpu-ep.so'),
        '--property=MemoryAccounting=yes','--property=MemorySwapMax=0','--property=OOMPolicy=kill',
        '--property=MemoryHigh='+str(limits['soft']),'--property=MemoryMax='+str(limits['maximum'])]+args[-3:]
def guard(row,metrics,limits):
    need(row['ram']*1024>limits['watermark'],'Niski zapas RAM')
    need(metrics['swap']==0 and metrics['oom']==0 and metrics['oom_kill']==0,'Swap lub OOM')
    need(metrics['anon']<limits['soft'],'Presja pamięci anonimowej')
    need(row['total']>row['used'] and row['acpi']<row['critical'],'Pamięć GPU lub temperatura')
def watch(original,b,pid,limits):
    row=original(b,pid)
    need(vm()==limits["baseline"],"Nowy zapis swap lub OOM")
    cg=Path('/sys/fs/cgroup/system.slice')/b['probe_unit']
    try:
        events=dict(line.split() for line in (cg/'memory.events').read_text().splitlines())
        stats=dict(line.split() for line in (cg/'memory.stat').read_text().splitlines())
        metrics=dict(swap=int((cg/'memory.swap.current').read_text()),anon=int(stats['anon']),
                     file=int(stats['file']),oom=int(events['oom']),oom_kill=int(events['oom_kill']),
                     peak=int((cg/'memory.peak').read_text()))
        guard(row,metrics,limits)
        row['cgroup']=metrics
    except FileNotFoundError:
        need(not Path('/proc',str(pid)).exists(),'Brak licznika pamięci')
    return row
def evidence(work,rc,log):
    lines=log.splitlines()
    need(rc==0 and lines[-1:]==['P17_OK'],'Kod '+str(rc)+', sprawdź probe.log')
    need(any(x.startswith('Biblioteka '+str(LAB)+'/runtimes/hipep-0.5.6/lib/libamdgpu-ep.so') for x in lines),'Brak mapowania HIP EP')
    need(any(x.startswith('TOKEN ') for x in lines),'Brak tokenów')
    answer=(work/'answer.txt').read_text().strip()
    need(answer=='391','Odpowiedź niezgodna z oczekiwaną')
    return dict(answer_ok=True,profile_files=[f.name for f in work.glob('*.json') if f.name!='status.json'],
                execution_path='WYMAGA_WERYFIKACJI')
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
    row=p.health()
    need(row['total']-row['used']>42049039155,'VRAM poniżej rozmiaru modelu')
    return pci,t,row
def run(d,b,prior):
    s,p=d['s'],d['p']
    d['idle']()
    pci,t,health=pre(d,b)
    s.gate(b)
    u='ai-lab-p17-'+os.urandom(8).hex()+'.service'
    work=LAB/'results'/u
    work.mkdir(mode=0o700)
    print('Wyniki',work,flush=True)
    # Limit operacji wynika z czasu pozostałego do kopii oraz rezerwy kampanii.
    deadline=int(b['limit']-time.time()-b['budget']-b['reserve']-2*t)
    need(deadline>t,'Okno Stage K')
    limits=budgets()
    b.update(probe_unit=u,probe_limit=deadline,pci=pci)
    result={'limits':limits,'revision':REV,'unit':u,'pci':pci,'before':health,'status':'STARTING','started_ns':time.time_ns()}
    def save():
        tmp=work/'status.tmp'
        tmp.write_text(json.dumps(result,indent=2))
        tmp.replace(work/'status.json')
    save()
    original=p.command
    monitor=p.watch
    p.watch=lambda b,pid:watch(monitor,b,pid,limits)
    p.BIN=BIN
    p.command=lambda *args:command(original,*args,limits,t)
    p.qualify=lambda rc,log:result.update(evidence(work,rc,log))
    try:
        try:
            pinned(BIN,PROBE_SHA)
            for name,h in EXE.items():
                pinned(ROOT/'bin'/name,h)
                (ROOT/'bin'/name).chmod(0o700)
            BIN.chmod(0o700)
            p.probe(b,work)
        finally:
            BIN.chmod(0o600)
            for name in EXE:(ROOT/'bin'/name).chmod(0o600)
            s.ready(lambda:p.gone(u),t)
            s.ready(lambda:need(not s.devices(settling=True),'Zajęte urządzenie'),t)
            result['after']=p.health()
            result['vm_after']=vm()
            need(s.STATE.read_bytes()==prior,'Zmiana kampanii')
            d['idle']()
            s.validate(b)
            d['verify_install']()
            d['stage']()
        need(limits['baseline']==result['vm_after'],'Swap lub OOM')
        need(result.get('answer_ok'),'Brak dowodu')
        result['status']='GENERATED_REVIEW'
    except BaseException as e:
        result.update(status='STOP',reason=str(e)[:300])
        raise
    finally:
        result['ended_ns']=time.time_ns()
        save()
    print('P1.7 odpowiedź poprawna. Wymagana kontrola profilu. LAB aktywny.')
def main():
    os.umask(0o077)
    need(sys.argv[1:] in ([],['test']),'Argument')
    need(os.getuid()==1000 and os.uname().nodename=='harrypotter-AI-Series','Host')
    need(ROOT==LAB/'benchmarks/p17' and TOOLS.resolve()==TOOLS,'Katalog')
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
    for name,h in EXE.items():pinned(ROOT/'bin'/name,h)
    need(set(x.name for x in (ROOT/'bin').iterdir())==set(EXE),'Zawartość bin')
    need((ROOT/'lib').resolve()==LAB/'runtimes/hipep-0.5.6/lib','Ścieżka narzędzi')
    print('Weryfikacja 16 plików modelu...',flush=True)
    print('Bajty',verify_model(),flush=True)
    print('Kontrola',pre(d,b),budgets(),flush=True)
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
        print('STOP P1.7',type(e).__name__,str(e),file=sys.stderr)
        sys.exit(1)
