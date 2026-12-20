"""Wspólne reguły kontrolera i Stage K. Import nie zmienia systemu."""
import os
import stat
import subprocess
from pathlib import Path

MODE = Path("/etc/ai-platform/mode")
LOCK = Path("/srv/ai-data/platform/backup-status/stage-k/run.lock")
USER = ("open-webui","hermes-gateway","ai-opencode")
SYSTEM = ("ai-bridge","ai-gateway","ai-platform-radio","ai-llama@radeon","ai-llama@rtx")
PORTS = {3000,8642,14096,8080,11435,11437,11438}
DROP = "zzzzzz-lab-mode.conf"
RULE = "[Unit]\nConditionPathExists=/etc/ai-platform/mode/production\nConditionPathExists=!/etc/ai-platform/mode/lab\n"

def need(ok,msg):
    if not ok:
        raise RuntimeError(msg)

def mode(folder=MODE,owner=0):
    for directory in (folder.parent,folder):
        info=directory.lstat()
        need(stat.S_ISDIR(info.st_mode) and info.st_uid==owner and not info.st_mode&0o022,
             "Niezaufany katalog trybu")
    names=[name for name in ("lab","production") if os.path.lexists(folder/name)]
    need(len(names)==1,"Brak lub konflikt znaczników trybu")
    st=(folder/names[0]).lstat()
    need(stat.S_ISREG(st.st_mode) and st.st_uid==owner and not st.st_mode&0o022
         and st.st_nlink==1 and st.st_size==0,"Nieprawidłowy znacznik")
    return names[0]

def commit(expected,target,folder=MODE,owner=0):
    need({expected,target}=={"production","lab"} and mode(folder,owner)==expected,"Zmiana trybu")
    fd=os.open(folder,os.O_DIRECTORY|os.O_NOFOLLOW)
    try:
        os.rename(expected,target,src_dir_fd=fd,dst_dir_fd=fd)
        os.fsync(fd)
        need(mode(folder,owner)==target,"Niepotwierdzony zapis")
    finally:
        os.close(fd)

def cmd(*args):
    return subprocess.check_output(args,timeout=12,text=True).strip()

def unit(name):
    flags=["--user"] if name in USER else []
    out=cmd("/usr/bin/systemctl",*flags,"show","--all",name+".service","-p",
            "LoadState,ActiveState,SubState,MainPID,Job,DropInPaths,NeedDaemonReload,ControlGroup,Result,ExecMainStatus")
    return dict(row.split("=",1) for row in out.splitlines() if "=" in row)

def verify_rules():
    for name in USER+SYSTEM:
        u=unit(name)
        parent=Path.home()/".config/systemd/user" if name in USER else Path("/etc/systemd/system")
        f=parent/(name+".service.d")/DROP
        need(u["LoadState"]=="loaded" and u["NeedDaemonReload"]=="no"
             and u["DropInPaths"].split()[-1:]==[str(f)] and not f.is_symlink()
             and f.read_text()==RULE,"Brak aktywnego warunku "+name)

def stopped(name,u):
    regular=u["ActiveState"]=="inactive" and u["SubState"]=="dead" and u["Result"]=="success"
    oc=(name=="ai-opencode" and u["ActiveState"]=="failed" and u["SubState"]=="failed"
        and u["Result"]=="exit-code" and u["ExecMainStatus"]=="143")
    need(u["LoadState"]=="loaded" and not u.get("Job") and u["MainPID"]=="0"
         and (regular or oc),"Niepotwierdzone zatrzymanie "+name)
    if u.get("ControlGroup"):
        group=Path("/sys/fs/cgroup"+u["ControlGroup"])
        if group.exists():
            need(dict(x.split() for x in (group/"cgroup.events").read_text().splitlines())["populated"]=="0",
                 "Pozostał proces "+name)

def offline_gate():
    need(mode()=="lab","Brak LAB")
    verify_rules()
    for name in SYSTEM+USER:
        stopped(name,unit(name))
    for user in ([],["--user"]):
        need(not cmd("/usr/bin/systemctl",*user,"list-units","--no-legend","--plain",
                     "ai-lab-*.service","ai-lab-*.scope","ai-lab-*.timer","ai-radio-*.service"),
             "Aktywna jednostka LAB lub RADIO")
    for row in cmd("/usr/bin/ss","-Hltn").splitlines():
        need(int(row.split()[3].rsplit(":",1)[1]) not in PORTS,"Port produkcyjny")
    need(not any(Path("/sys/class/kfd/kfd/proc").iterdir()),"Klient KFD")
    need(not cmd("/usr/bin/nvidia-smi","--query-compute-apps=pid","--format=csv,noheader,nounits"),"Aktywne CUDA")
    need(Path("/sys/class/accel/accel0/device/power/runtime_status").read_text().strip()=="suspended",
         "Aktywne NPU")
    need(mode()=="lab","Zmiana trybu w trakcie kontroli")

if __name__=="__main__":
    import sys
    need(os.geteuid()==0 and len(sys.argv)==3 and sys.stdin.isatty(),"Wymagany terminal administratora")
    commit(*sys.argv[1:])
