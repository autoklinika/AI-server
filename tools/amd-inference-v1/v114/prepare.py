"""Generator odłączonego zestawu. Nie modyfikuje źródeł, /etc, usług ani statusów."""
import hashlib,importlib.util,json,os,sys
from pathlib import Path
src=Path(__file__).resolve().parent
def get(name):
    spec=importlib.util.spec_from_file_location(name,src/(name+'.py'))
    m=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m
def build(stage,tools,dst):
    if dst.exists() or dst.is_symlink():raise FileExistsError(dst)
    dst.mkdir(mode=0o700)
    a=get('ai_mode')
    if a.RULE!=(src/'production.conf').read_text():raise RuntimeError('Wzorzec')
    for mgr,names in [('system',a.SYSTEM),('user',a.USER)]:
        for name in names:
            d=dst/'rules'/mgr/(name+'.service.d')
            d.mkdir(parents=True)
            (d/a.DROP).write_text(a.RULE)
    get('build_stage').build(stage,dst/'stage')
    pins={f.name:hashlib.sha256(f.read_bytes()).hexdigest() for f in (dst/'stage').glob('*.py')}
    lab=dst/'operator'
    lab.mkdir(mode=0o700)
    for n,h in [('campaign','f166572d509c42512a1f4cf1e8525198a66e3b3919782cd16e1043dda58868b7'),
                ('p15','afc68e47c9e5da3bcb99735a8d7f73d166bff8ae237bb2856f0c46d162bd0182'),
                ('switch','1cfccb904e15d674e9271f5fc108e1669f7aaaf9c4c80869991bdf9177cac812')]:
        raw=(tools/(n+'.py')).read_bytes()
        if hashlib.sha256(raw).hexdigest()!=h:raise RuntimeError(n)
        if n=='campaign':
            # Importujemy tylko potrzebne funkcje. Bez starego timera i starego CLI.
            code=raw.decode()
            raw=(code[:code.index('def timer_code')]+code[code.index('@contextmanager'):code.index('def start(')]+
                 code[code.index('def probe(b):'):code.index('def reconcile(')]).replace(
                 "def probe(b):","def probe(b,state):").encode()
        (lab/(n+'.py')).write_bytes(raw)
    (lab/'ai_mode.py').write_bytes((src/'ai_mode.py').read_bytes())
    (lab/'stage-pins.json').write_text(json.dumps(pins,sort_keys=True))
    digest=hashlib.sha256((lab/'campaign.py').read_bytes()).hexdigest()
    code=(src/'controller.py').read_text().replace('f166572d509c42512a1f4cf1e8525198a66e3b3919782cd16e1043dda58868b7',digest)
    (lab/'controller.py').write_text(code)
    for f in dst.rglob('*.py'):compile(f.read_bytes(),str(f),'exec')
    for cmd,arg in [('lab-on','on'),('lab-off','off'),('lab-review','review'),('lab-status','status'),('lab-test-p15','p15')]:
        (lab/cmd).write_text('#!/bin/sh\nset -eu\ntest "$#" -eq 0\nexec /usr/bin/python3 -IB "$HOME/ai-lab-p01/controller.py" '+arg+'\n')
    (dst/'SHA256SUMS').write_text(''.join(hashlib.sha256(f.read_bytes()).hexdigest()+'  '+str(f.relative_to(dst))+'\n'
                                        for f in sorted(dst.rglob('*')) if f.is_file()))
if __name__=='__main__':
    os.umask(0o077)
    build(*map(Path,sys.argv[1:]))
