"""Symulacje P2 bez obliczeń GPU."""
import json,unittest,runpy,tempfile,os
from pathlib import Path
from unittest.mock import patch,Mock
r=runpy.run_path(str(Path(__file__).with_name('run.py')))
g=r['run'].__globals__
class Campaign(unittest.TestCase):
    def simulate(self,kind):
        with tempfile.TemporaryDirectory() as tmp:
            lab=Path(tmp)
            root=lab/'benchmarks/p2'
            (root/'bin').mkdir(parents=True)
            (lab/'results').mkdir()
            state=lab/'state'
            prior=json.dumps(dict(probe_unit='old',limit=9999999999,budget=1,reserve=1,since=0)).encode()
            state.write_bytes(prior)
            real=r['ROOT']
            for f in real.glob('input*'):(root/f.name).write_bytes(f.read_bytes())
            binaries=[root/'probe']+[root/'bin'/x for x in r['EXE']]
            for f in binaries:f.touch(mode=0o600)
            s=Mock(STATE=state)
            s.ready=lambda fn,t:fn()
            s.devices.return_value=[]
            s.kfd_queues.return_value={}
            s.npu_state.return_value='suspended'
            p=Mock()
            d=dict(s=s,p=p,idle=Mock(),verify_install=Mock(),stage=Mock())
            count=[]
            def fake(b,work):
                ctx=int(g['MODE'])
                count.append(ctx)
                args=p.command('unit',work,'0000:c6:00.0',90)
                self.assertEqual(args[-2],str(ctx))
                self.assertIn('--property=MemorySwapMax=0',args)
                self.assertIn('--property=PrivateNetwork=yes',args)
                self.assertEqual(len([v for v in args if 'DeviceAllow=' in v]),2)
                if ctx==16384 and kind=='stop':
                    d['stage'].side_effect=RuntimeError('test Stage K')
                    raise RuntimeError('test STOP')
                item=r['prompt'](ctx)
                lib=lab/'runtimes/hipep-0.5.6-blas150/lib'
                lines=['Biblioteka '+str(lib/x) for x in ('libamdgpu-ep.so','libhipblaslt.so.1')]
                lines.extend([f'CONTEXT {ctx}','LOAD_S 10'])
                for i in range(4):
                    k=50 if kind=='short' and ctx==16384 else 256
                    n=ctx-256+(kind=='length')
                    lines.append(f'MEASURE {i} {n} {k} 1 1 {(k-1)/25} 15')
                    lines.extend(f'TOKEN {j+1} {1+j/25}' for j in range(k))
                    keys=' '.join(item['codes']) if kind!='recall' else '0 0 0'
                    (work/f'answer{i}.txt').write_text(keys+'\n'+('1, 2' if kind!='unequal' or i!=2 else '2, 1'))
                sample=dict(used=10,ram=20,edge=42000,psi='full total=5',ppt_uw=10000000)
                (work/'monitor.jsonl').write_text(''.join(json.dumps(dict(sample,time=j*10**9))+'\n' for j in (1,2)))
                if kind=='timestamp':lines[6]='TOKEN 9 1'
                if kind=='blas':lines.pop(1)
                p.qualify(0,'\n'.join(lines+['P2_OK']))
            p.probe.side_effect=fake
            def command(u,w,pci,t):
                return ['--setenv=LD_LIBRARY_PATH='+str(lab/'runtimes/hipep-0.5.6/lib')+':/lib','--property=PrivateNetwork=yes','--property=DeviceAllow=/dev/kfd rw','--property=DeviceAllow=/dev/dri/renderD128 rw',str(root/'probe'),'P1.5',pci]
            p.command=command
            p.health.return_value={'used':1}
            limits=dict(soft=100,maximum=200,baseline={})
            with patch.dict(g,LAB=lab,ROOT=root,BIN=root/'probe',verify_blas=Mock(),verify_model=lambda:42049039155,
                    pre=lambda d,b:('0000:c6:00.0',90,{}),budgets=lambda:limits,vm=lambda:{},cache=lambda m:{},PROBE_SHA=r['sha'](root/'probe'),EXE={f.name:r['sha'](f) for f in binaries[1:]}):
                if kind in ('short','length','stop','timestamp','blas'):
                    self.assertRaises(RuntimeError,r['series'],d,prior)
                else:r['series'](d,prior)
            data=json.loads(next((lab/'results').glob('p2-*/summary.json')).read_bytes())
            self.assertEqual(state.read_bytes(),prior)
            self.assertTrue(all(x.stat().st_mode&0o777==0o600 for x in binaries))
            self.assertIs(p.command,command)
            if data['status']=='REVIEW':
                self.assertEqual(count,list(r['SIZES']))
                for row in data['runs']:
                    self.assertEqual(row['recall'],0 if kind=='recall' else 4)
                    self.assertEqual(row['sensors']['ppt_sampled_j'],10)
                    if kind=='unequal':self.assertIsNone(row['warm_median'])
                    else:self.assertEqual(row['warm_median']['decode_tps'],25)
            else:
                self.assertEqual(len(count),2 if kind in ('stop','short') else 1)
                if kind=='stop':
                    self.assertEqual(data['reason'],'test STOP')
                    self.assertEqual(data['runs'][-1]['cleanup_errors'][0]['step'],'Stage K')
for case in ['clean','short','stop','unequal','length','timestamp','recall','blas']:
    setattr(Campaign,'test_'+case,lambda self,c=case:self.simulate(c))
if __name__=='__main__':unittest.main()
