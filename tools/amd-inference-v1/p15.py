"""P1.5. Tylko lokalne okno serwisowe. Bez argumentów nie uruchamia próby."""
import argparse, fcntl, hashlib, importlib.util, json, os, re, signal, subprocess, sys, time
from pathlib import Path

R = Path(__file__).resolve().parent
LAB = Path('/srv/ai-data/lab/amd-inference-v1')
BIN = LAB/'benchmarks/p15/probe'
DRM = Path('/sys/class/drm/renderD128/device')
PIN = '1cfccb904e15d674e9271f5fc108e1669f7aaaf9c4c80869991bdf9177cac812'
LINKS = '0de8369cecd9ac806c63a1a7e24e2f0533592314612ccc764459dbd853b9d565'

def sha(p):
    with p.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()

if sha(R/'switch.py') != PIN:
    raise RuntimeError('Zmienione P0.1')
spec=importlib.util.spec_from_file_location('switch',R/'switch.py')
s=importlib.util.module_from_spec(spec)
spec.loader.exec_module(s)
check=s.check

def verify():
    check(LAB.resolve()==LAB and LAB.stat().st_uid==os.getuid() and
          not LAB.stat().st_mode & 0o077,'Katalog LAB')
    for p,d in [(BIN,'8c9c4354d917bffdc7ddf8eb83e3a01b88de6e59b5aaafd56805815415d9ee6b'),
                (LAB/'config/rocm-10.2.json','c1a66b00b4108965c282f7176d3b896c615a7b019fd8ea3522b84b66f1273768')]:
        check(p.resolve()==p and sha(p)==d,'Integralność '+p.name)
    files=set()
    for name,d in [('files.sha256','1097b3cefefa22e9216b497fe91eaf83ae4a0155f8554421bd432d11003fe020'),
                   ('rocm/runtime.sha256','1477811671b7d8735a6095a69ab4dffaa385aae5d0c470ad5cbf1dbb92bb14e9')]:
        p=LAB/'manifests'/name
        check(sha(p)==d,'Manifest '+name)
        for row in p.read_text().splitlines():
            h,n=row.split('  ',1)
            f=LAB/n
            check(f.resolve()==f and sha(f)==h,'SHA256 '+f.name)
            files.add(f)
    check(sha(LAB/'manifests/p15/links.json')==LINKS,'Manifest dowiązań')
    links=json.loads((LAB/'manifests/p15/links.json').read_text())
    for base in ['hipep-0.5.6','core-10.2']:
        for p in (LAB/'runtimes'/base).rglob('*'):
            if p.is_symlink() or p.is_file():
                dest=p.resolve(strict=True)
                check(dest in files and (not p.is_symlink() or str(p.relative_to(LAB)) in links),'Obcy plik '+p.name)
    for k,v in links.items():
        check(os.readlink(LAB/k)==v,'Zmiana dowiązania')
    return len(files)

def topology():
    nodes=[]
    for f in Path('/sys/class/kfd/kfd/topology/nodes').glob('*/properties'):
        d=dict(l.split() for l in f.read_text().splitlines() if len(l.split())==2)
        if int(d.get('gfx_target_version','0')): nodes.append(d)
    check(len(nodes)==1,'Wymagany jeden GPU KFD')
    d=nodes[0]
    pci=DRM.resolve(strict=True).name
    check(d['gfx_target_version']=='110500' and d['drm_render_minor']=='128'
          and (DRM/'vendor').read_text().strip()=='0x1002'
          and int((DRM/'device').read_text(),16)==int(d['device_id'])
          and re.fullmatch('[0-9a-f]{4}:[0-9a-f]{2}:[0-9a-f]{2}\\.[0-7]',pci),'Topologia gfx1150')
    return pci

def health():
    zone=Path('/sys/class/thermal/thermal_zone0')
    check((zone/'trip_point_0_type').read_text().strip()=='critical','Brak progu ACPI')
    read=lambda p:int(p.read_text())
    row=dict(acpi=read(zone/'temp'),critical=read(zone/'trip_point_0_temp'),
             edge=read(next(DRM.glob('hwmon/*/temp1_input'))),
             used=read(DRM/'mem_info_vram_used'),total=read(DRM/'mem_info_vram_total'),
             psi=Path('/proc/pressure/memory').read_text().strip(),
             ram=int(re.search(r'MemAvailable:\s+(\d+)',Path('/proc/meminfo').read_text())[1]))
    check(row['acpi']<row['critical'] and row['used']<row['total'] and row['ram']>0,'ACPI lub pamięć')
    return row

def command(unit,work,pci,limit):
    cfg=json.loads((LAB/'config/rocm-10.2.json').read_text())
    env=dict(HOME=work,TMPDIR=work,XDG_CACHE_HOME=work,ROCR_VISIBLE_DEVICES='0',
             ROCM_PATH=LAB/cfg['ROCM_PATH'],HIP_PATH=LAB/cfg['HIP_PATH'],
             LD_LIBRARY_PATH=':'.join(str(LAB/p) for p in cfg['ścieżki_bibliotek']))
    props=['DevicePolicy=closed','DeviceAllow=/dev/kfd rw','DeviceAllow=/dev/dri/renderD128 rw',
           'NoNewPrivileges=yes','PrivateNetwork=yes','ProtectSystem=strict','ProtectHome=yes',
           'ReadWritePaths='+str(work),'PrivateTmp=yes','KillMode=control-group','UMask=0077',
           'LimitCORE=0','Restart=no','RuntimeMaxSec='+str(limit),'TimeoutStopSec='+str(limit),
           'UnsetEnvironment=LD_PRELOAD HSA_OVERRIDE_GFX_VERSION HIP_VISIBLE_DEVICES CUDA_VISIBLE_DEVICES']
    return ['sudo','-n','/usr/bin/systemd-run','--quiet','--wait','--collect','--pipe',
            '--service-type=exec','--unit='+unit,'--uid='+str(os.getuid()),'--working-directory='+str(work),
            *['--property='+p for p in props],*['--setenv='+k+'='+str(v) for k,v in env.items()],
            str(BIN),'P1.5',pci]

def status(u):
    return dict(l.split('=',1) for l in s.cmd('systemctl','show',u,'-p',
                'ActiveState,LoadState,MainPID,SubState').splitlines() if '=' in l)

def gone(u):
    d=status(u)
    check(d.get('ActiveState') in ('failed','inactive') and d.get('MainPID','0')=='0','Sonda nadal działa')

def watch(b,pid):
    s.power()
    s.gpu_errors(b['since'])
    check(time.time()+b['budget']+b['reserve']<min(s.stage(),b['limit']),'Okno Stage K')
    check(set(s.kfd_queues())<={pid} and not s.ports(),'Obce obciążenie lub port')
    check(s.npu_state() in ('suspended','active','resuming','suspending'),'Nieznany stan NPU')
    owners=s.cmd('sudo','-n','/usr/bin/python3','-I','-S','-B','-c',s.FD_PROBE).split()
    persistent=s.unit('nvidia-persistenced')
    allowed={pid}
    if s.active(persistent):allowed.add(int(persistent['MainPID']))
    check(owners[:1]==['OK'] and set(map(int,owners[1:]))<=allowed,'Obcy właściciel urządzenia')
    s.workers()
    return health()

def qualify(rc,log):
    check(rc==0 and 'P15_OK' in log.splitlines(),'Niepotwierdzony wynik sondy '+str(rc))

def probe(b,work):
    u=b['probe_unit']
    t=b['probe_limit']
    check(status(u).get('LoadState')=='not-found','Konflikt nazwy sondy')
    start=time.monotonic()
    out=work/'probe.log'
    with out.open('xb') as log,(work/'monitor.jsonl').open('x') as mon:
        p=subprocess.Popen(command(u,work,b['pci'],t),env=s.ENV,stdin=subprocess.PIPE,
                           stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
        try:
            while True:
                d=status(u)
                if d.get('ActiveState')=='active' and int(d.get('MainPID',0))>0:break
                check(p.poll() is None and time.monotonic()-start<t,'Start sondy')
                time.sleep(.2)
            pid=int(d['MainPID'])
            check(Path('/proc',str(pid),'exe').resolve()==BIN,'Obcy proces')
            s.gate(b)
            check(topology()==b['pci'],'Zmiana urządzenia')
            print(json.dumps(dict(time=time.time_ns(),**watch(b,pid))),file=mon,flush=True)
            p.stdin.write(b'G')
            p.stdin.close()
            while p.poll() is None:
                check(time.monotonic()-start<t,'Timeout P1.5')
                print(json.dumps(dict(time=time.time_ns(),**watch(b,pid))),file=mon,flush=True)
                time.sleep(.5)
        finally:
            if not p.stdin.closed:p.stdin.close()
            if p.poll() is None:
                try:p.wait(timeout=1)
                except subprocess.TimeoutExpired:
                    s.cmd('sudo','-n','/usr/bin/systemctl','stop',u,timeout=t+5)
                    p.wait(timeout=t)
    qualify(p.returncode,out.read_text(errors='replace'))

def cycle(b,work):
    check(not s.STATE.exists(),'Oczekujące przywrócenie')
    b.update(lab_completed=False,probe='NOT_RUN')
    s.save(b)
    try:
        s.enter(b)
        s.mark('P1.5')
        check(set(b['stopped'])==set(s.ORDER) and not s.ports(),'Niepełne LAB')
        s.gate(b)
        b.update(probe='STARTING',pre=health())
        s.save(b)
        probe(b,work)
        b['probe']='OK'
        s.save(b)
    except Exception as e:
        s.report_stop(e,b)
        if b['probe']=='STARTING':b['probe']='STOP'
        raise
    finally:
        try:
            if b['probe']!='NOT_RUN':
                s.ready(lambda:gone(b['probe_unit']),b['probe_limit'])
                s.ready(lambda:check(not s.devices(settling=True),'Urządzenia nadal zajęte'),b['probe_limit'])
                s.gpu_errors(b['since'])
                s.sample(b,'LAB/po sondzie')
                b['lab_completed']=b['probe']=='OK'
                s.save(b)
        except Exception as e:
            s.report_stop(e,b)
            raise
        s.restore(json.loads(s.STATE.read_text()))

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--reserve-min',type=int,required=True)
    args=parser.parse_args()
    check(args.reserve_min>0 and os.getuid()!=0 and sys.stdin.isatty() and sys.stdout.isatty()
          and os.uname().nodename==(R/'host').read_text().strip() and R.stat().st_uid==os.getuid()
          and not R.stat().st_mode&0o077,'Host, konsola, operator lub rezerwa')
    check(R==Path.home()/'ai-lab-p01','Wymagana wspólna blokada P0.1')
    lock=os.open(R,os.O_DIRECTORY)
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    os.umask(0o077)
    check(not s.STATE.exists() and os.access(BIN,os.X_OK),'Blokada próby lub nieprzywrócona produkcja')
    verify()
    check(input('Zatwierdzone okno, brak prac zewnętrznych, przerwa AI i Bridge. Wpisz LAB P1.5 > ')=='LAB P1.5','Anulowano')
    subprocess.run(['sudo','-v'],env=s.ENV,check=True)
    b=s.inspect()
    check(set(b['before'])==set(s.ORDER),'Niepełna produkcja')
    t=s.seconds(s.unit(s.ROUTERS[0])['TimeoutStartUSec'])
    b.update(probe_unit='ai-lab-p15-'+os.urandom(8).hex()+'.service',probe_limit=t,
             pci=topology(),reserve=args.reserve_min*60,budget=b['budget']+4*t)
    health()
    work=LAB/'results'/b['probe_unit']
    work.mkdir(mode=0o700)
    check(os.statvfs(work).f_bavail>0,'Brak miejsca na dowody')
    s.gate(b)
    s.WRITE_DIAG=True
    def interrupt(sig,frame):
        raise InterruptedError('Przerwanie próby')
    for sig in (signal.SIGINT,signal.SIGTERM,signal.SIGHUP):signal.signal(sig,interrupt)
    cycle(b,work)

if __name__=='__main__':main()
