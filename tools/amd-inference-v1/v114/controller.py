"""Kandydat V1.14. Import i status bez przełączania."""
import fcntl, hashlib, importlib.util, json, os, signal, stat, subprocess, sys, time
from pathlib import Path
from contextlib import contextmanager

ROOT=Path(__file__).resolve().parent
def load(name,pin=None):
    f=ROOT/(name+'.py')
    if pin and hashlib.sha256(f.read_bytes()).hexdigest()!=pin:raise RuntimeError('Wersja '+name)
    spec=importlib.util.spec_from_file_location(name,f)
    obj=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(obj)
    return obj

c=load('campaign','f166572d509c42512a1f4cf1e8525198a66e3b3919782cd16e1043dda58868b7')
a=load('ai_mode')
s,p,check=c.s,c.p,c.check
HELPER=Path('/usr/local/lib/ai-lab/ai_mode.py')
STAGE_CODE=Path.home()/'AI-server/deploy/stage-k'
VERSION=114

def verify_install():
    a.verify_rules()
    st=HELPER.lstat()
    check(stat.S_ISREG(st.st_mode) and st.st_uid==0 and not st.st_mode&0o022,'Właściciel kontrolera')
    check(HELPER.read_bytes()==(ROOT/'ai_mode.py').read_bytes(),'Wersja pomocnika')
    pins=json.loads((ROOT/'stage-pins.json').read_text())
    check(set(pins)=={'k3_openwebui.py','k5_run.py','k5_monitor.py','restore_validate.py','ai_mode.py'},'Lista Stage K')
    for f,h in pins.items():
        check(hashlib.sha256((STAGE_CODE/f).read_bytes()).hexdigest()==h,'Wersja Stage K '+f)

@contextmanager
def freeze():
    # K5 posiada LOCK_EX przez cały cykl. SH jest zgodna z kontrolami P0.1.
    with a.LOCK.open('rb') as guard:
        fcntl.flock(guard,fcntl.LOCK_SH|fcntl.LOCK_NB)
        yield

def choose(old,new):
    check(a.mode()==old,'Nieoczekiwany tryb')
    s.cmd('sudo','-n','/usr/bin/python3','-ISB',str(HELPER),old,new)
    check(a.mode()==new,'Niepotwierdzony wybór operatora')

def stage():
    times=[]
    for tier in ('daily','weekly','monitor'):
        name='ai-platform-stage-k-'+tier
        u=s.unit(name,True)
        t=s.unit(name,True,'.timer')
        check(t['SubState']=='waiting' and t['ActiveState']=='active' and s.off(u),'Trwa Stage K '+tier)
        report=json.loads((s.STAGE/(tier+'.json')).read_text())
        ok=report['status']=='PASS'
        if report['status']=='DEFERRED_AI':
            if tier=='weekly':
                ack=json.loads((s.STAGE/'weekly-backup.json').read_text())
                ok=(report.get('backup')=='PASS' and report.get('restore_offline')=='OFFLINE_VERIFIED'
                    and ack.get('status')=='PASS' and report['backup_id']==ack['backup_id']
                    and report['started_at']==ack['started_at'])
            if tier=='monitor':
                ok=report['phases']['backup']=='PASS' and report['phases']['restore']=='DEFERRED_AI'
        check(ok,'Niewiarygodna kopia '+tier)
        if tier!='monitor':times.append(int(s.cmd('date','-d',t['NextElapseUSecRealtime'],'+%s')))
    return min(times)

def describe(b):
    mode=a.mode()
    if not b:return 'PRODUKCJA' if mode=='production' else 'LAB_BRAK_DZIENNIKA'
    check(b.get('version')==VERSION,'Obcy dziennik')
    if mode=='production':return 'PRODUKCJA_KONTROLA'
    if b['boot']!=s.BOOT.read_text().strip():return 'LAB_PO_RESTARCIE'
    return 'LAB' if b['phase']=='LAB' else 'LAB_KONTROLA'

def idle():
    a.offline_gate()
    s.power()
    s.workers()
    s.devices()
    s.gpu_errors(0)
    check(not s.ports(),'Nieoczekiwany nasłuch')

def begin():
    check(describe(None)=='PRODUKCJA' and not s.STATE.exists(),'Tryb wejściowy')
    b=c.preflight()
    c.check_owners(b['warm'])
    s.validate(b)
    b.update(version=VERSION,phase='OPENING')
    s.save(b)
    # Zamknięcie autostartu następuje przed pierwszą zmianą usług.
    choose('production','lab')
    c.transition(b)
    idle()
    b['phase']='LAB'
    s.save(b)

def review(b):
    state=describe(b)
    check(state in ('LAB_PO_RESTARCIE','LAB_KONTROLA','LAB'),'Wymagana kontrola produkcji')
    check(b['hashes']==s.digest() and set(b['before'])==set(s.ORDER),'Zmiana konfiguracji')
    if b.get('probe_unit'):p.gone(b['probe_unit'])
    idle()
    for n in s.ORDER:
        check(s.unit(n)['UnitFileState']==b['before'][n][1],'Autostart '+n)
    if state=='LAB_PO_RESTARCIE':
        check(all(s.off(s.unit(n)) for n in s.ORDER),'Niepotwierdzony zimny start LAB')
        b['history'].append(dict(boot=b['boot'],since=b['since'],phase=b['phase']))
        b.update(boot=s.BOOT.read_text().strip(),since=int(time.time()),cold=True,term_sent=False)
    else:
        check(all(s.stopped_ok(b,n,s.unit(n)) for n in s.ORDER),'Niepewne zatrzymanie')
    if b.get('probe')=='STARTING':b['probe']='INTERRUPTED'
    b.update(stopped=list(s.ORDER),pending=list(s.ORDER),ack=list(s.ORDER),phase='LAB',limit=stage())
    s.save(b)

def back(b):
    state=describe(b)
    if state=='LAB_PO_RESTARCIE':
        review(b)
    check(b['boot']==s.BOOT.read_text().strip(),'Zmieniony start hosta')
    check(b.get('version')==VERSION,'Zapis innej procedury')
    if b.get('probe_unit'):p.gone(b['probe_unit'])
    s.validate(b)
    s.power()
    s.gpu_errors(b['since'])
    s.workers()
    if s.active(s.unit(s.GW)):
        w=c.snapshot()
        c.check_owners(w)
        check(all(s.active(s.unit(n)) for n in s.BACK),'Niepełny backend')
    else:
        w=dict(models={},children={})
        s.devices()
        s.shutdown_ok(b)
    if b.get('term_sent') and not b.get('warm_released'):
        check(s.off(s.unit(s.GW)) and all(s.active(s.unit(n)) for n in s.ROUTERS),'Niepewne WARM')
        c.children({})
    if b['phase']=='LAB':idle()
    for n in b['pending']:
        if n not in b['stopped']:
            u=s.unit(n)
            check((s.active(u) and u['InvocationID']==b['before'][n][0])
                  or (n in b.get('ack',[]) and s.stopped_ok(b,n,u)),
                  'Niepewne zatrzymanie '+n)
    check(time.time()+b['budget']<stage(),'Trwa okno kopii')
    b.update(phase='RETURN',lab_completed=b['phase']=='LAB' and b.get('probe','OK')=='OK')
    s.save(b)
    if a.mode()=='lab':choose('lab','production')
    _,devices=c.entry_checks(w)
    with c.local_hooks(devices=devices):s.restore(b)

def confirm_production(b):
    check(describe(b)=='PRODUKCJA_KONTROLA','Nie wybrano produkcji')
    check(s.digest()==b['hashes'],'Konfiguracja')
    check(set(b['before'])==set(s.ORDER),'Niepełny zapis')
    for n in s.ORDER:
        u=s.unit(n)
        check(s.active(u) and u['UnitFileState']==b['before'][n][1],'Usługa '+n)
    s.power()
    s.gpu_errors(0)
    s.workers()
    check(s.ports()==s.PORTS and all(not s.service_probe(n) for n in s.BACK),'Niepełne porty')
    s.restored_web()
    c.check_owners(c.snapshot())
    b.update(phase='PRODUCTION_VERIFIED',production_verified=True,finished=int(time.time()))
    s.save(b)
    s.STATE.replace(ROOT/('review-'+str(b['since'])+'.json'))
    s.syncdir()

def trial(b):
    check(describe(b)=='LAB','Brak zatwierdzonego LAB')
    idle()
    b['limit']=stage()
    s.validate(b)
    c.probe(b,describe)

def allowed_off(b,n,d):
    if b.get('cold') and s.off(d):return True
    return original_off(b,n,d)
original_off=s.stopped_ok

def main():
    args=sys.argv[1:] or ['status']
    words={'on':'LAB START','off':'PRODUKCJA','review':'KONTROLA','p15':'LAB P1.5'}
    check(len(args)==1 and args[0] in (*words,'status'),'Polecenie')
    check(ROOT==Path.home()/'ai-lab-p01' and ROOT.stat().st_uid==os.getuid() and os.getuid()!=0
          and not ROOT.stat().st_mode&0o077 and (ROOT/'host').read_text().strip()==os.uname().nodename,'Katalog lub host')
    os.umask(0o077)
    fd=os.open(ROOT,os.O_DIRECTORY)
    fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
    b=json.loads(s.STATE.read_text()) if s.STATE.exists() else None
    op=args[0]
    if op=='status':
        print(describe(b),'Aktywne',sum(s.active(s.unit(n)) for n in s.ORDER),'z',len(s.ORDER))
        return
    verify_install()
    check(sys.stdin.isatty() and sys.stdout.isatty(),'Terminal lokalny')
    check(input('Potwierdź wolne okno, brak prac zewnętrznych i dostęp do konsoli. Wpisz '+words[op]+' > ')==words[op],'Anulowano')
    subprocess.run(['sudo','-v'],env=s.ENV,check=True)
    s.WRITE_DIAG=True
    def interrupt(sig,frame):raise InterruptedError('Przerwanie')
    for sig in (signal.SIGTERM,signal.SIGINT,signal.SIGHUP):signal.signal(sig,interrupt)
    with freeze(), c.local_hooks(stage=stage,stopped_ok=allowed_off):
        if op=='on' and not b:
            check((ROOT/'rollback-114/state').read_text()=='APPLIED','Instalacja niepotwierdzona')
            begin()
        else:
            check(b is not None,'Brak zapisanej kampanii')
            if op=='off':back(b)
            elif op=='p15':trial(b)
            elif op=='review' and describe(b)=='PRODUKCJA_KONTROLA':confirm_production(b)
            else:review(b)
if __name__=='__main__':
    try:main()
    except Exception as e:
        s.report_stop(e)
        print('STOP',type(e).__name__,str(e) if isinstance(e,(s.GuardError,RuntimeError)) else '',file=sys.stderr)
        sys.exit(1)
