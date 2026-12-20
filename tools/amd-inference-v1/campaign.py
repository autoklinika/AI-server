"""Kampania LAB. Domyślna operacja wyłącznie odczytowa."""
import datetime, fcntl, hashlib, importlib.util, json, os, re, signal, subprocess, sys, time
from pathlib import Path
from contextlib import contextmanager

ROOT=Path(__file__).resolve().parent
def module():
    f=ROOT/'p15.py'
    if hashlib.sha256(f.read_bytes()).hexdigest()!='afc68e47c9e5da3bcb99735a8d7f73d166bff8ae237bb2856f0c46d162bd0182':
        raise RuntimeError('Wersja P1.5')
    spec=importlib.util.spec_from_file_location('p15',f)
    m=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m
p=module()
s=p.s
check=s.check
STACK=(s.GW,*s.BACK)
EXPECTED={'radeon':'DIRECT-QWEN4','rtx':'DIRECT-BGE'}
def residents(d):
    r=d['gpu_residency']
    check(not d['admission_blocked'] and not r['recovery_required'] and not r['fence_persisted']
          and not d['active'] and not d['queued'] and d['active_count']==d['queued_count']==0
          and d['resource_leases']['lease_count']==0 and d['resource_manager']['state']=='IDLE'
          and set(r['resources'])==set(EXPECTED),'RM nie jest wolny')
    result={}
    for k,v in r['resources'].items():
        name=v['native_model']
        check(v['state']=='llm' and not v['recovery_required'] and not v.get('fence_persisted')
              and not v['native_inference_active'] and d['resource_manager']['resources'][k]['state']=='IDLE',
              'Aktywny zasób '+k)
        if name is None:
            check(not v['native_warm'],'Niespójna rezydentność')
        else:
            proof=v['cleanup_evidence'] or {}
            check(v['native_warm'] and name==EXPECTED[k] and proof.get('native_slot_idle') is True
                  and proof.get('native_model_resident')==name,'Brak dowodu WARM IDLE '+k)
            result[k]=name
    return result

def children(models):
    result={}
    for name in s.ROUTERS:
        k=name.split('@')[1]
        d=s.unit(name)
        check(s.active(d) and d['ControlGroup'].startswith('/system.slice/'),'Cgroup '+name)
        main=int(d['MainPID'])
        group=set(map(int,(Path('/sys/fs/cgroup'+d['ControlGroup'])/'cgroup.procs').read_text().split()))
        check(main in group and len(group)==1+int(k in models),'Obcy proces '+name)
        for pid in group-{main}:
            stat=Path('/proc',str(pid),'stat').read_text().split()
            check(stat[1]=='(llama-server)' and int(stat[3])==main,'Nieznane dziecko')
            result[k]=[pid,int(stat[21])]
    return result

base_rm=s.rm
def snapshot():
    base_rm(False)
    m=residents(s.get(11435,'/status'))
    return dict(models=m,children=children(m))

def check_owners(w):
    ids={int(s.unit(n)['MainPID']) for n in s.ROUTERS}
    warm={a[0] for a in w['children'].values()}
    nv=s.unit('nvidia-persistenced')
    allowed=ids|warm
    if s.active(nv):allowed.add(int(nv['MainPID']))
    raw=s.cmd('sudo','-n','/usr/bin/python3','-I','-S','-B','-c',s.FD_PROBE).split()
    check(raw[:1]==['OK'] and set(map(int,raw[1:]))<=allowed,'Obcy uchwyt')
    q=s.kfd_queues()
    amd=w['children'].get('radeon',[None])[0]
    check(set(q)<=ids|{amd} and all(not n or pid==amd for pid,n in q.items()),'Obce kolejki KFD')
    cuda=set(map(int,s.cmd('nvidia-smi','--query-compute-apps=pid','--format=csv,noheader').split()))
    check(cuda<={w['children'].get('rtx',[None])[0]} and s.npu_state()=='suspended','Obce CUDA lub NPU')

def policy():
    keys='Type,Restart,RestartForceExitStatus,ExecStop,ExecStopPost,KillSignal,WatchdogUSec,Requires,After'
    info=dict(l.split('=',1) for l in s.cmd('systemctl','show','--all',s.GW,'-p',keys).splitlines())
    check(info['Type']=='simple' and info['Restart']=='on-failure' and info['KillSignal']=='15'
          and info['WatchdogUSec']=='0' and not any(info.get(k) for k in ('ExecStop','ExecStopPost','RestartForceExitStatus')),
          'Inna semantyka zamknięcia Gateway')
    for key in ('Requires','After'):
        check(all(n+'.service' in info[key].split() for n in s.BACK),'Niepełne zależności Gateway')

def graceful(b,expected):
    policy()
    d=s.unit(s.GW)
    check(s.active(d) and d['InvocationID']==b['before'][s.GW][0],'Zmiana Gateway')
    s.quiet()
    check(snapshot()==expected,'Zmiana WARM')
    check_owners(expected)
    check(residents(s.get(11435,'/status'))==expected['models'],'Nowe zadanie')
    # SIGTERM do procesu głównego uruchamia lifespan. Bez joba stop i eskalacji SIGKILL.
    b['term_sent']=True
    s.save(b)
    s.cmd('sudo','-n','/usr/bin/systemctl','kill','--kill-whom=main','--signal=SIGTERM',s.GW+'.service')
    end=time.monotonic()+s.seconds(d['TimeoutStopUSec'])+30*len(expected['models'])
    while True:
        cur=s.unit(s.GW)
        check(cur['NRestarts']==d['NRestarts'],'Restart Gateway')
        if s.off(cur):break
        check(s.active(cur) and cur['InvocationID']==d['InvocationID'] and time.monotonic()<end,
              'Niepewne zwalnianie Gateway')
        time.sleep(.5)
    logs=s.cmd('journalctl','-b','--no-pager','-o','cat','--since','@'+str(b['since']),
               '_SYSTEMD_INVOCATION_ID='+d['InvocationID'])
    check('Application shutdown complete.' in logs and not re.search('Native shutdown blocked|warm_shutdown|Application shutdown failed',logs,re.I),'Brak potwierdzenia shutdown')
    s.shutdown_ok(b)
    children({})
    s.devices()
    b['warm_released']=True
    s.save(b)

# Kod planowany jednorazowo w pamięci systemd. Wyłącznie stałe operacje na usługach systemowych.
def timer_code(since,deadline):
    return s.FD_PROBE+'''
import subprocess,time,json,pathlib,re
def run(*a):
    return subprocess.check_output(a,text=True,timeout=20).strip()
def require(ok):
    if not ok: raise SystemExit("LAB STOP przed kopią")
ctl="/usr/bin/systemctl"
require(time.time()<DEADLINE)
require(not os.path.lexists("/run/ai-ups-rm/power_failure"))
flags=set(json.loads(run("/usr/bin/python3","-IB","/usr/local/lib/ai-ups-rm/coordinator.py","--probe"))["flags"])
require("OL" in flags and not flags.intersection(["OB","LB","FSD"]))
require(not run(ctl,"list-units","--no-legend","--plain","ai-lab-p15-*.service"))
for n in ("ai-gateway","ai-llama@radeon","ai-llama@rtx","ai-platform-radio","ai-bridge"):
    require(run(ctl,"show",n,"-p","ActiveState","--value")=="inactive")
require(owners<={int(run(ctl,"show","nvidia-persistenced","-p","MainPID","--value"))})
require(not os.listdir("/sys/class/kfd/kfd/proc"))
require(pathlib.Path("/sys/class/accel/accel0/device/power/runtime_status").read_text().strip()=="suspended")
data=run("/usr/bin/journalctl","-b","-k","--no-pager","--since","@SINCE")
require(not re.search(r"amdgpu.*(fault|reset|timeout|hang)|MES.*(failed|timeout)|NVRM: Xid|amdxdna.*(error|timeout|reset)|out of memory: killed",data,re.I))
require(time.time()<DEADLINE)
subprocess.run([ctl,"start","ai-gateway.service"],check=True,timeout=DEADLINE-time.time())
import urllib.request
opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
while time.time()<DEADLINE:
    try:
        h=json.load(opener.open("http://127.0.0.1:11435/health",timeout=4))
        if h["status"]=="ok" and h["resource_manager"]["state"]=="IDLE" and not h["maintenance"]:
            print("Gateway gotowy dla Stage K")
            break
    except Exception:pass
    time.sleep(1)
else:raise SystemExit("Brak gotowości przed Stage K")
'''.replace('SINCE',str(int(since))).replace('DEADLINE',str(int(deadline)))

def arm(b):
    due=b['limit']-b['reserve']
    check(time.time()+b['budget']<due,'Brak czasu przed Stage K')
    unit='ai-lab-k-'+os.urandom(8).hex()
    b.update(timer=unit,phase='ARMING')
    s.save(b)
    s.cmd('sudo','-n','/usr/bin/systemd-run','--unit='+unit,'--collect','--expand-environment=no',
          '--on-calendar=@'+str(due),'--timer-property=AccuracySec=1s','--property=Restart=no',
          '/usr/bin/python3','-ISB','-c',timer_code(b['since'],b['limit']))
    timer_check(b)

def timer_check(b):
    unit=b['timer']
    check(re.fullmatch('ai-lab-k-[a-f0-9]{16}',unit),'Nazwa timera')
    t=s.unit(unit,False,'.timer')
    check(t['SubState']=='waiting' and t['ActiveState']=='active' and
          int(s.cmd('date','-d',t['NextElapseUSecRealtime'],'+%s'))==b['limit']-b['reserve'],'Timer Stage K')

def inactive(name):
    fields=s.cmd('systemctl','show',name,'-p','ActiveState,Job,MainPID')
    d=dict(l.split('=',1) for l in fields.splitlines())
    check(d['ActiveState']=='inactive' and not d.get('Job') and d.get('MainPID','0')=='0','Trwa praca '+name)

def disarm(b):
    if not b.get('timer'):return
    u=b['timer']
    check(re.fullmatch('ai-lab-k-[a-f0-9]{16}',u),'Nazwa timera')
    if s.cmd('systemctl','show',u+'.timer','-p','ActiveState','--value')=='active':
        s.cmd('sudo','-n','/usr/bin/systemctl','stop',u+'.timer')
    inactive(u+'.timer')
    inactive(u+'.service')
    b.pop('timer')
    s.save(b)

@contextmanager
def local_hooks(**hooks):
    saved={k:getattr(s,k) for k in hooks}
    try:
        for k,v in hooks.items():setattr(s,k,v)
        yield
    finally:
        for k,v in saved.items():setattr(s,k,v)

def entry_checks(expected):
    def idle(empty=True):
        check(snapshot()==expected,'Zmiana rezydentności')
    def guarded(settling=False):
        if s.active(s.unit(s.GW)) and expected['models']:
            idle()
            check_owners(expected)
            return []
        return normal(settling)
    normal=s.devices
    return idle,guarded

def preflight():
    check(not s.STATE.exists(),'Zapisana kampania lub przywracanie')
    check(not s.cmd('systemctl','list-units','--no-legend','--plain','ai-lab-*.service','ai-lab-*.timer'),'Pozostała jednostka LAB')
    policy()
    w=snapshot()
    idle,_=entry_checks(w)
    with local_hooks(rm=idle):
        b=s.inspect()
    check(set(b['before'])==set(s.ORDER),'Niepełna produkcja')
    s.quiet()
    t=sum(s.seconds(s.unit(n)['TimeoutStartUSec']) for n in STACK)
    b.update(campaign=1,phase='OPENING',reserve=max(t*2,1800),warm=w,
             budget=b['budget']+60,lab_completed=False,history=[])
    check(time.time()+b['budget']+b['reserve']<b['limit'],'Za blisko Stage K')
    return b

def transition(b,resuming=False):
    w=b['warm']
    idle,guarded=entry_checks(w)
    change=s.change
    def action(n,a):
        if n==s.GW and a=='stop' and w['models']:
            b['term_sent']=False
            b['warm_released']=False
            s.save(b)
            graceful(b,w)
        else:
            change(n,a)
    with local_hooks(devices=guarded,change=action):
        with local_hooks(rm=idle):
            s.gate(b)
            if resuming:
                for n in STACK:
                    s.gate(b)
                    if n==s.GW:
                        idle()
                        s.quiet()
                        idle()
                    s.stop_one(b,n)
                    if n==s.GW:s.shutdown_ok(b)
                s.gate(b)
                check(not s.ports(),'Pozostał port produkcji')
                s.sample(b,'LAB/wznowienie')
            else:
                s.enter(b)
    check(set(b['stopped'])==set(s.ORDER),'Niepełne zatrzymanie')
    s.gate(b)

def start(b,resuming=False):
    s.validate(b)
    check_owners(b['warm'])
    s.save(b)
    try:
        # Timer jest wymagany, zanim pierwsza usługa zostanie zatrzymana.
        arm(b)
        transition(b,resuming)
        timer_check(b)
        b['phase']='LAB'
        s.save(b)
        s.log('LAB otwarty. Pauza przed Stage K '+time.ctime(b['limit']-b['reserve']))
    except Exception as e:
        s.report_stop(e,b)
        if b.get('warm_released') is False and b.get('term_sent'):
            s.log('STOP. Zwolnienie WARM niepotwierdzone. Kontrola ręczna.')
            raise
        if not b['pending']:
            disarm(b)
            b['phase']='ABORTED'
            s.save(b)
            s.STATE.replace(ROOT/('aborted-'+str(b['since'])+'.json'))
        elif not resuming:
            finish(b)
        raise

def stage_proof(b):
    reports=[]
    for tier in ('daily','weekly'):
        d=json.loads((s.STAGE/(tier+'.json')).read_text())
        if d['status']=='PASS':
            start=datetime.datetime.fromisoformat(d['started_at']).timestamp()
            end=datetime.datetime.fromisoformat(d['completed_at']).timestamp()
            if b['limit']<=start<=end<=time.time():reports.append((tier,start,end))
    check(reports,'Brak świeżego PASS kopii')
    return max(reports,key=lambda item:item[1])

def state(b):
    check(b.get('campaign')==1,'Zapis innej procedury')
    if b['boot']!=s.BOOT.read_text().strip():return 'REBOOT_REVIEW'
    s.validate(b)
    if b['phase']!='LAB':return b['phase']
    check(all(s.stopped_ok(b,n,s.unit(n)) for n in s.FRONT),'Nieoczekiwany start klienta')
    if time.time()>=b['limit']-b['reserve']:
        if all(s.active(s.unit(n)) for n in STACK):return 'K_PAUSE'
        return 'K_CHECK'
    check(all(s.off(s.unit(n)) for n in STACK) and not s.ports(),'Obca usługa')
    timer_check(b)
    return 'LAB'

def resume(b):
    check(state(b)=='K_PAUSE','Wznowienie wymaga pauzy Stage K')
    deadline=s.stage()
    proof=stage_proof(b)
    check(time.time()+b['budget']+b['reserve']<deadline,'Za blisko kolejnej kopii')
    s.power()
    s.gpu_errors(b['since'])
    s.workers()
    policy()
    w=snapshot()
    check_owners(w)
    s.quiet()
    disarm(b)
    b['history'].append(dict(stage=proof,warm=b['warm'],before=b['before'].copy()))
    for n in STACK:
        d=s.unit(n)
        check(s.active(d),'Niepełny backend')
        b['before'][n]=[d['InvocationID'],d['UnitFileState']]
        for field in ('pending','stopped','ack'):b[field].remove(n)
    b.update(limit=deadline,warm=w,phase='RESUMING')
    start(b,True)

def finish(b):
    check(b.get('campaign')==1 and b['boot']==s.BOOT.read_text().strip(),'Inny start hosta')
    s.validate(b)
    if b.get('warm_released') is False:
        check(s.active(s.unit(s.GW)) and s.unit(s.GW)['InvocationID']==b['before'][s.GW][0]
              and not b.get('term_sent'),'Niepotwierdzone WARM')
    if b.get('probe_unit'):
        p.gone(b['probe_unit'])
    s.stage()
    s.power()
    s.gpu_errors(b['since'])
    s.workers()
    if s.active(s.unit(s.GW)):
        w=snapshot()
        check_owners(w)
        check(all(s.active(s.unit(n)) for n in s.BACK),'Niepełny backend')
    else:
        w=dict(models={},children={})
        s.devices()
    _,guarded=entry_checks(w)
    disarm(b)
    b.update(lab_completed=b['phase']=='LAB' and b.get('probe','OK')=='OK',phase='RETURN')
    s.save(b)
    with local_hooks(devices=guarded):
        s.restore(b)

def probe(b):
    check(state(b)=='LAB','Brak wyłącznego LAB')
    check(not b.get('probe_unit'),'Próba już zapisana')
    p.verify()
    t=s.seconds(s.unit(s.ROUTERS[0])['TimeoutStartUSec'])
    check(time.time()+4*t+b['reserve']+b['budget']<b['limit'],'Brak okna dla sondy')
    s.gate(b)
    b.update(probe_unit='ai-lab-p15-'+os.urandom(8).hex()+'.service',probe_limit=t,
             pci=p.topology(),pre=p.health(),probe='STARTING',phase='P15')
    work=p.LAB/'results'/b['probe_unit']
    work.mkdir(mode=0o700)
    check(os.statvfs(work).f_bavail>0 and p.BIN.stat().st_mode&0o777==0o600,'Dysk lub tryb sondy')
    s.save(b)
    try:
        p.BIN.chmod(0o700)
        p.probe(b,work)
        b['probe']='OK'
    except Exception as e:
        b['probe']='STOP'
        s.report_stop(e,b)
        raise
    finally:
        p.BIN.chmod(0o600)
        s.save(b)
        s.ready(lambda:p.gone(b['probe_unit']),t)
        s.ready(lambda:check(not s.devices(settling=True),'Zajęte urządzenie'),t)
        s.gpu_errors(b['since'])
        s.sample(b,'P1.5/po')
        b['phase']='LAB'
        s.save(b)
        s.log('P1.5 '+b['probe']+'. Kampania pozostaje otwarta.')

def reconcile(b):
    # Po restarcie nie uruchamiamy ani nie wyłączamy żadnej usługi.
    check(state(b)=='REBOOT_REVIEW','Brak restartu')
    check(b['hashes']==s.digest(),'Zmiana konfiguracji po restarcie')
    for n,(old,autostart) in b['before'].items():
        d=s.unit(n)
        check(s.active(d) and d['InvocationID']!=old and d['UnitFileState']==autostart,'Autostart '+n)
    check(set(b['before'])==set(s.ORDER),'Niepełna baza')
    check(not s.cmd('systemctl','list-units','--no-legend','--plain','ai-lab-*.service','ai-lab-*.timer'),'Pozostała jednostka LAB')
    if b.get('probe_unit'):p.gone(b['probe_unit'])
    s.power()
    s.stage()
    s.workers()
    s.gpu_errors(0)
    s.restored_web()
    check(s.ports()==s.PORTS and all(not s.service_probe(n) for n in s.BACK),'Niepełna gotowość')
    w=snapshot()
    check_owners(w)
    b.update(phase='REBOOT_RECONCILED',lab_completed=False,production_verified=True,
             reviewed_boot=s.BOOT.read_text().strip())
    s.save(b)
    s.STATE.replace(ROOT/('reboot-review-'+str(b['since'])+'.json'))
    s.syncdir()
    print('Zweryfikowana produkcja. Stara kampania zamknięta.')

def main():
    mode=sys.argv[1:] or ['status']
    check(len(mode)==1 and mode[0] in ('status','on','off','p15','review'),'Nieznana operacja')
    op=mode[0]
    check(os.getuid()!=0 and ROOT==Path.home()/'ai-lab-p01' and ROOT.stat().st_uid==os.getuid()
          and not ROOT.stat().st_mode&0o077 and os.uname().nodename==(ROOT/'host').read_text().strip(),'Operator lub host')
    os.umask(0o077)
    lock=os.open(ROOT,os.O_DIRECTORY)
    fcntl.flock(lock,(fcntl.LOCK_SH if op=='status' else fcntl.LOCK_EX)|fcntl.LOCK_NB)
    b=json.loads(s.STATE.read_text()) if s.STATE.exists() else None
    if op=='status':
        if b:
            print(state(b),'Stage K',time.ctime(b['limit']),'P1.5',b.get('probe','NOT_RUN'))
        else:
            print('Brak kampanii. Aktywne usługi',sum(s.active(s.unit(n)) for n in s.ORDER),'/',len(s.ORDER))
            print('WARM',snapshot()['models'])
        return
    check(sys.stdin.isatty() and sys.stdout.isatty(),'Terminal lokalny')
    if b and op!='review':check(state(b)!='REBOOT_REVIEW','Zmiana startu hosta. Tylko kontrola.')
    if op!='on':check(b is not None,'Brak kampanii')
    word={'review':'KONTROLA','on':'LAB START','off':'PRODUKCJA','p15':'LAB P1.5'}[op]
    check(input('Potwierdź wolne okno, brak prac zewnętrznych i dostęp do konsoli. Wpisz '+word+' > ')==word,'Anulowano')
    subprocess.run(['sudo','-v'],env=s.ENV,check=True)
    s.WRITE_DIAG=True
    def interrupted(sig,frame):raise InterruptedError('Przerwanie')
    for sig in (signal.SIGTERM,signal.SIGINT,signal.SIGHUP):signal.signal(sig,interrupted)
    if op=='on':
        if b:resume(b)
        else:start(preflight())
    elif op=='review':reconcile(b)
    elif op=='off':finish(b)
    else:probe(b)

if __name__=='__main__':
    try:main()
    except Exception as e:
        s.report_stop(e)
        print('STOP',type(e).__name__,str(e) if isinstance(e,s.GuardError) else '',file=sys.stderr)
        sys.exit(1)
