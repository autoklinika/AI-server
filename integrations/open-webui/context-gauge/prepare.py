"""Version-pinned, display-only frontend overlay; use stock context estimate."""
from pathlib import Path
import hashlib,json,shutil,re,sys
D=Path(__file__).resolve().parent
SRC=Path("/srv/ai-data/open-webui/venv/lib/python3.11/site-packages/open_webui/frontend")
REL=Path("_app/immutable/chunks/B1EqPYAs.js")
PIN="29d6b2a2e76eff38c3bd7602c006459ed8d19c405eeaa06b28da52b81347e31c"
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(SRC/REL)==PIN,"Original build differs; review before patch"
reg=json.loads(Path("/etc/ai-platform/llama/models.json").read_text())["models"]
ids={
 "qwen4:35b-a3b-ud-iq2-xs-rtx-32k":{"label":"Qwen4 — RTX 64k","limit":65536},
 "qwen4:35b-a3b-q4-k-m-64k":{"label":"Qwen4 — Radeon 64k","limit":65536}
}
assert all(reg[k]["num_ctx"]==v["limit"] for k,v in ids.items())
# Explicit workspace presets: inherit the capacity of their verified base profile.
ids.update({
 "ecu-expert-radeon":{"label":"ECU Expert — Radeon 64k","limit":ids["qwen4:35b-a3b-q4-k-m-64k"]["limit"]},
 "ecu-expert-rtx":{"label":"ECU Expert — RTX 64k","limit":ids["qwen4:35b-a3b-ud-iq2-xs-rtx-32k"]["limit"]},
 "ai-platform-administrator":{"label":"AI Platform Administrator 64k","limit":ids["qwen4:35b-a3b-q4-k-m-64k"]["limit"]}
})
build=D/"frontend"
assert not build.exists()
shutil.copytree(SRC,build)
newdir=build/"_app/immutable-context-v4"
shutil.copytree(build/"_app/immutable",newdir)
index=build/"index.html"
original_index=index.read_text()
assert original_index.count("/_app/immutable/")>2
index.write_text(original_index.replace("/_app/immutable/","/_app/immutable-context-v4/"))
markup='<div data-aiplatform-context-v1="" class="mx-3 mb-2 px-1 text-xs text-base-600 dark:text-base-400" hidden="" title="Szacowane użycie kontekstu na podstawie statystyk modelu i fabrycznego licznika Open WebUI. Nie uruchamia kompakcji."><div class="flex items-center justify-between gap-2"><span data-ctx-label="" class="font-medium"></span><span data-ctx-pct="" class="tabular-nums"></span></div><div data-ctx-track="" class="bg-base-200 dark:bg-base-700" style="height:6px;border-radius:9999px;overflow:hidden;margin:5px 0" role="progressbar" aria-label="Wykorzystanie kontekstu" aria-valuemin="0" aria-valuemax="100"><div data-ctx-fill="" style="height:100%;width:0%;border-radius:9999px;background:#299866"></div></div><div class="flex items-center justify-between gap-2"><span data-ctx-count="" class="tabular-nums"></span><span data-ctx-free="" class="tabular-nums"></span></div></div>'
js='''function aiPlatformContextGaugeV1(el,usage,modelId){
 const known=Object.freeze(MODELS);
 const cfg=Object.hasOwn(known,modelId)?known[modelId]:null;
 el.hidden=!cfg;
 if(!cfg)return;
 const q=name=>el.querySelector("[data-ctx-"+name+"]");
 const tokens=usage?.estimated_tokens??usage?.tokens;
 const valid=typeof tokens==="number"&&Number.isFinite(tokens)&&tokens>=0;
 const used=valid?Math.round(tokens):null;
 const pct=valid?100*used/cfg.limit:null;
 const fmt=n=>n.toLocaleString("pl-PL");
 q("label").textContent=cfg.label;
 q("pct").textContent=valid?"≈ "+pct.toLocaleString("pl-PL",{minimumFractionDigits:1,maximumFractionDigits:1})+"%":"—";
 q("count").textContent=(valid?"≈ "+fmt(used):"—")+" / "+fmt(cfg.limit)+" tokenów";
 q("free").textContent=valid?"Wolne: "+fmt(Math.max(0,cfg.limit-used)):"Po pierwszej wiadomości";
 q("fill").style.width=(valid?Math.min(100,pct):0)+"%";
 q("fill").style.backgroundColor=valid&&pct>=90?"#dc5b56":valid&&pct>=75?"#d18a1c":"#299866";
 const track=q("track");
 if(valid){
  track.setAttribute("aria-valuenow",String(Math.min(100,pct)));
  track.setAttribute("aria-valuetext",q("count").textContent);
 }else{
  track.removeAttribute("aria-valuenow");
  track.setAttribute("aria-valuetext","Brak danych");
 }
}
'''.replace("MODELS",json.dumps(ids,ensure_ascii=False,separators=(",",":")))
original=(SRC/REL).read_text()
s=original
anchor='<form><button type="button" class="hidden generate-message-pair-button"></button> <!> <!> <!> <!> <div>'
replacement=anchor[:-5]+markup+' <div>'
assert s.count(anchor)==1
s=s.replace(anchor,replacement,1)
anchor='var En=i(zo,2),Vo=n(En);'
replacement='var aiContextGaugeEl=i(zo,2);f(()=>{const ids=re(),override=Ze(),usage=U();h(ids),h(override),h(usage);aiPlatformContextGaugeV1(aiContextGaugeEl,usage,override?.id??(ids?.length===1?ids[0]:null))});var En=i(aiContextGaugeEl,2),Vo=n(En);'
assert s.count(anchor)==1
s=s.replace(anchor,replacement,1)
anchor='function Iu(O,o){'
assert s.count(anchor)==1 and "aiPlatformContextGaugeV1" not in original
s=s.replace(anchor,js+anchor,1)
p=newdir/"chunks/B1EqPYAs.js";p.write_text(s)
(D/"gauge.html").write_text(markup)
(D/"gauge.js").write_text(js)
(D/"manifest.json").write_text(json.dumps({"original_chunk_sha256":PIN,"patched_chunk_sha256":sha(p),"original_index_sha256":sha(SRC/"index.html"),"patched_index_sha256":sha(index),"models":ids,"frontend":str(build),"scope":"Display-only, native estimator; no backend or compaction change."},indent=2,ensure_ascii=False)+"\n")
assert sha(build/REL)==PIN
# All versioned modules preserve their relative import paths; only the selected module changes.
assert set(x.relative_to(build/"_app/immutable") for x in (build/"_app/immutable").rglob("*"))==set(x.relative_to(newdir) for x in newdir.rglob("*"))
print("CONTEXT_GAUGE_OVERLAY_READY",sha(p))
