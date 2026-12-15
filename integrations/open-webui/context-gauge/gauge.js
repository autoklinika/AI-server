const aiPlatformContextGaugeModels=Object.freeze({"qwen4:35b-a3b-ud-iq2-xs-rtx-32k":{"label":"Qwen4 — RTX 64k","limit":65536},"qwen4:35b-a3b-q4-k-m-64k":{"label":"Qwen4 — Radeon 512k","limit":524288},"ecu-expert-radeon":{"label":"ECU Expert — Radeon 512k","limit":524288},"ecu-expert-rtx":{"label":"ECU Expert — RTX 64k","limit":65536},"ai-platform-administrator":{"label":"AI Platform Administrator 512k","limit":524288}});
function aiPlatformContextGaugeV1(el,usage,modelId){
 const cfg=Object.hasOwn(aiPlatformContextGaugeModels,modelId)?aiPlatformContextGaugeModels[modelId]:null;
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
