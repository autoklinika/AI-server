import os
from pathlib import Path
import tempfile,subprocess
conf=Path(__file__).with_name('production.conf').read_text().splitlines()[1:]
with tempfile.TemporaryDirectory() as work:
    args=[s.replace('/etc/ai-platform/mode',work) for s in conf]
    for prod,lab,want in [(True,False,True),(False,True,False),(False,False,False),(True,True,False)]:
        for name,state in [('production',prod),('lab',lab)]:
            p=Path(work)/name
            if state:p.touch()
            else:p.unlink(missing_ok=True)
        for user in [False,True]:
            r=subprocess.run(['systemd-analyze']+(['--user'] if user else [])+['condition',*args],capture_output=True,env={'XDG_RUNTIME_DIR':'/run/user/'+str(os.getuid()),'HOME':str(Path.home()),'PATH':'/usr/bin:/bin','LC_ALL':'C'},text=True)
            print(prod,lab,user,r.returncode,(r.stderr+r.stdout).splitlines()[-1])
            assert (r.returncode==0)==want and ('Conditions succeeded.' if want else 'Conditions failed.') in r.stderr+r.stdout
