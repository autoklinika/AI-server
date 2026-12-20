"""Próby wyłącznie w prywatnym katalogu. Zablokowane procesy i sudo."""
import os,runpy,sys,tempfile
from pathlib import Path
from unittest.mock import patch
m=runpy.run_path(sys.argv[1])
B=m['Bundle']
g=B.guard.__globals__
data=m['DATA']
uid=os.getuid()
class Crash(Exception): pass
class Fixture(B):
    owner=uid
    count=0
    fail=0
    def step(self):
        self.count+=1
        if self.count==self.fail:raise Crash()
    def admin(self,op):
        m['root'](op,self.base,uid,m['ROOT_FILES'],self.reload,self.step)
    def reload(self):self.step()
    def audit(self,new):
        if new:self.step()
        return 8
    def seed(self):
        for k in m['ROOT_FILES']:
            p=(self.base/k).parent
            (p if 'systemd' in k else p.parent).mkdir(parents=True,exist_ok=True)
        for k in [*data,*m['KEEP']]:
            p=self.home/k
            if p.parent!=self.d:p.parent.mkdir(parents=True,exist_ok=True)
            if k in m['OLD'] or k in m['KEEP']:
                p.write_text('atrapa '+k)
                h=m['sha'](p.read_bytes())
                if k in m['KEEP']:
                    m['KEEP'][k]=h
                    p.chmod(0o700 if k==m['LINK'] else 0o600)
                else:
                    mode=m['OLD'][k][1]
                    m['OLD'][k]=h,mode
                    p.chmod(mode)
            elif m['before'](k):p.symlink_to(m['LINK'])
        self.check()
def expect_stop(fn):
    try:fn()
    except RuntimeError:return
    raise AssertionError('Brak STOP')
def run(case):
    with tempfile.TemporaryDirectory() as d:
        path=Path(d)
        orig=m['parents']
        def validate(p,owner):
            if not p.is_relative_to(path):raise AssertionError(p)
            for x in p.parents:
                if x==path:break
                if x.is_symlink():raise RuntimeError('Dowiązanie')
        with patch.dict(g,parents=validate),patch('subprocess.Popen',side_effect=AssertionError):
            b=Fixture(path/'home',path/'root')
            b.seed()
            if isinstance(case,int):
                b.fail=case
                try:b.apply()
                except Crash:
                    b.verify(False)
                    assert (b.j/'state').read_text()=='RESTORED'
                    return
                raise AssertionError(case)
            if case=='link':
                p=b.home/'lab-on'
                p.unlink()
                p.symlink_to('inne')
                expect_stop(b.apply)
                assert not b.j.exists()
                return
            if case=='partial':
                b.fail=12
                with patch.object(b,'undo',side_effect=Crash):
                    try:b.apply()
                    except Crash:pass
                b.undo()
                b.verify(False)
                return
            b.apply()
            total=b.count
            b.verify(True)
            if case=='roundtrip':
                b.undo()
                b.verify(False)
                return total
            p={'LAB':b.mode/'lab','campaign':b.lab/'pending.json','backup':b.j/'lab-p15',
               'drift':b.home/'lab-status','root':b.base/list(m['ROOT_FILES'])[-1]}[case]
            p.write_text('zmiana')
            expect_stop(b.undo)
            assert p.read_text()=='zmiana' and (b.mode/'production').exists()
n=run('roundtrip')
for i in range(1,n+1):run(i)
cases=['link','partial','LAB','campaign','backup','drift','root']
for c in cases:run(c)
print('Symulacje',n+1+len(cases),'w tym przerwania',n)
