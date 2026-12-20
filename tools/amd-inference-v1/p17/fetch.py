import os,json,urllib.request as url,hashlib,time,shutil,fcntl
from pathlib import Path
os.umask(0o077)
root=Path('/srv/ai-data/lab/amd-inference-v1')
repo='amd/Qwen4-35B-A3B-fp16-ve-fp16-int4-rtn-gs32'
rev='ddd740721c058a6cb261f39b37251c7f224fc874'
work=root/'manifests/p17'
fd=os.open(work,os.O_DIRECTORY|os.O_NOFOLLOW)
fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
dst=root/'models'/repo.split('/')[1]/rev
dst.mkdir(parents=True,exist_ok=True)
assert dst.resolve()==dst and dst.stat().st_uid==os.getuid() and os.getuid()!=0
api='https://huggingface.co/api/models/'+repo
j=json.load(url.urlopen(api+'/revision/'+rev+'?blobs=true',timeout=30))
assert j['id']==repo and j['sha']==rev and not j['private'] and not j['gated']
files={f['rfilename']:f for f in j['siblings']}
assert set(files)==set('.gitattributes README.md chat_template.jinja embedding.onnx embedding.onnx.data engram.onnx engram.onnx.data genai_config.json processor_config.json runtime_compatibility.json text.onnx text.onnx.data tokenizer.json tokenizer_config.json vision.onnx vision.onnx.data'.split())
assert sum(f['size'] for f in files.values())==42049039155 and shutil.disk_usage(dst).free>43000000000
(work/'origin.json').write_text(json.dumps(dict(id=repo,sha=rev,files=files),sort_keys=True))
def transfer(n,f):
    final=dst/n
    part=dst/(n+'.part')
    size=f['size']
    assert not part.is_symlink() and not final.is_symlink()
    for attempt in range(6):
        offset=part.stat().st_size if part.exists() else 0
        if final.exists() or offset==size:break
        print(time.strftime('%T'),n,offset,size,flush=True)
        try:
            req=url.Request('https://huggingface.co/'+repo+'/resolve/'+rev+'/'+n+'?download=true',headers={'Range':'bytes=%d-'%offset} if offset else {})
            with url.urlopen(req,timeout=90) as r:
                assert r.geturl().startswith('https://')
                if r.status==206: assert r.headers.get('Content-Range','').startswith('bytes %d-'%offset)
                elif r.status==200:offset=0
                else:raise ValueError(r.status)
                with part.open('ab' if offset else 'wb') as out:
                    while True:
                        block=r.read(4<<20)
                        if not block:break
                        assert out.tell()+len(block)<=size
                        out.write(block)
                    out.flush()
                    os.fsync(out.fileno())
            if part.stat().st_size==size:break
        except (OSError,ValueError) as e:
            print('retry',type(e).__name__,getattr(e,'code',None),flush=True)
        time.sleep(2**attempt)
    path=final if final.exists() else part
    assert path.stat().st_size==size,n
    with path.open('rb') as src: digest=hashlib.file_digest(src,'sha256').hexdigest()
    if 'lfs' in f:assert digest==f['lfs']['sha256'],n
    else:assert hashlib.sha1(b'blob '+str(size).encode()+b'\0'+path.read_bytes()).hexdigest()==f['blobId'],n
    if path!=final:part.replace(final)
    print(time.strftime('%T'),'OK',n,flush=True)
    return digest+'  '+n+'\n'
rows=[transfer(n,files[n]) for n in sorted(files,key=lambda n:files[n]['size'])]
(work/'SHA256SUMS').write_text(''.join(sorted(rows)))
print('DONE',len(rows),flush=True)

