"""Część administracyjna. Wyłącznie nowe pliki pod stałymi ścieżkami."""
import os,stat,tempfile,sys,subprocess
from pathlib import Path

def require(ok,why):
    if not ok: raise RuntimeError(str(why))

def syncdir(d):
    fd=os.open(d,os.O_DIRECTORY|os.O_NOFOLLOW)
    try: os.fsync(fd)
    finally: os.close(fd)

def write(p,data,mode):
    fd,name=tempfile.mkstemp(dir=p.parent)
    try:
        with os.fdopen(fd,'wb') as f:
            f.write(data)
            f.flush()
            os.fchmod(fd,mode)
            os.fsync(fd)
        os.replace(name,p)
        syncdir(p.parent)
    finally:
        Path(name).unlink(missing_ok=True)

def exists(p): return os.path.lexists(p)

def parents(p,uid):
    for d in p.parents:
        if exists(d):
            st=d.lstat()
            require(stat.S_ISDIR(st.st_mode) and st.st_uid in (0,uid)
                    and not st.st_mode & (0o022 if not uid else 0o002)
                    and (not st.st_mode&0o020 or st.st_gid==uid),d)

def root(action,base,uid,files,reload,step):
    marker=base/'etc/ai-platform/mode/production'
    dirs=[marker.parent,base/'usr/local/lib/ai-lab']
    require(action in ('check','install','undo','inspect'),action)
    require(not exists(marker.with_name('lab')),'LAB')
    items=[(base/key,value) for key,value in files.items()]
    require(items[0][0]==marker,'Kolejność')
    for d in dirs:
        require(d.parent.is_dir(),d)
        if exists(d):
            require(action in ('undo','inspect') and not d.is_symlink() and d.is_dir()
                    and set(d.iterdir()) <= {p for p,v in items},d)
    for p,data in items:
        parents(p,uid)
        require(p.parent in dirs or p.parent.is_dir(),p)
        if exists(p):
            st=p.lstat()
            require(action in ('undo','inspect') and stat.S_ISREG(st.st_mode) and st.st_uid==uid
                    and st.st_nlink==1 and stat.S_IMODE(st.st_mode)==0o644 and p.read_bytes()==data,p)
    if action in ('check','inspect'):return
    if action=='install':
        for d in dirs:
            d.mkdir(0o755)
            syncdir(d.parent)
            step()
        for p,data in items:
            require(not exists(p),p)
            write(p,data,0o644)
            step()
        reload()
    else:
        for p,data in reversed(items[1:]):
            p.unlink(missing_ok=True)
            if p.parent.exists():syncdir(p.parent)
        reload()
        marker.unlink(missing_ok=True)
        for d in reversed(dirs):
            if d.exists():
                d.rmdir()
                syncdir(d.parent)

if __name__=='__main__':
    os.umask(0o022)
    require(os.geteuid()==0 and sys.stdin.isatty(),'Terminal root')
    root(sys.argv[1],Path('/'),0,ROOT_FILES,
         lambda:subprocess.run(['/usr/bin/systemctl','daemon-reload'],check=True,timeout=45),
         lambda:None)
