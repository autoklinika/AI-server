"""Budowa pojedynczego, odłączonego instalatora dla sprawdzonego planu."""
import base64,zlib,sys,hashlib
from pathlib import Path
src=Path(__file__).parent
def build(plan,out):
    expected=(plan/'SHA256SUMS').read_text()
    actual=''.join(hashlib.sha256(f.read_bytes()).hexdigest()+'  '+str(f.relative_to(plan))+'\n'
                   for f in sorted(plan.rglob('*')) if f.is_file() and f.name!='SHA256SUMS')
    if actual!=expected:raise ValueError('Niespójny plan')
    root={'etc/ai-platform/mode/production':b'','usr/local/lib/ai-lab/ai_mode.py':(plan/'operator/ai_mode.py').read_bytes()}
    user={'lab-p15':b'#!/bin/sh\necho "STOP. Stare polecenie P1.5 zablokowane." >&2\nexit 1\n'}
    for _,key in map(lambda line:line.split('  '),expected.splitlines()):
        f=plan/key
        if key.startswith('rules/system/'):root['etc/systemd/system/'+key[13:]]=f.read_bytes()
        elif key.startswith('rules/user/'):user['.config/systemd/user/'+key[11:]]=f.read_bytes()
        elif key.startswith('stage/'):user['AI-server/deploy/stage-k/'+f.name]=f.read_bytes()
        elif f.name not in ('p15.py','switch.py'):
            user[('' if f.name.startswith('lab-') else 'ai-lab-p01/')+f.name]=f.read_bytes()
    user['lab-on']=user.pop('lab-on')
    if len(root)!=7 or len(user)!=18:raise ValueError('Liczba plików')
    code=(src/'root_part.py').read_text()
    header='ROOT_FILES='+repr(root)+'\n'
    blob=base64.b64encode(zlib.compress(repr(user).encode(),9))
    result=header+code.split("if __name__==")[0]+'\nADMIN='+repr(header+code)+'\nPAYLOAD='+repr(blob)+'\n'+(src/'transaction.py').read_text()
    compile(result,str(out),'exec')
    with out.open('x') as f:f.write(result)
if __name__=='__main__':build(*map(Path,sys.argv[1:]))
