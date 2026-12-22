function aiLatestContext(history,mid,estimate){
 const m=history?.messages?.[history?.currentId];
 if(m?.role!=="assistant" || (m.selectedModelId??m.model??m.model_id)!==mid) return estimate;
 const u=m.usage??m.info?.usage;
 const ok=n=>Number.isSafeInteger(n)&&n>=0;
 const input=ok(u?.prompt_tokens)&&u.prompt_tokens>0?u.prompt_tokens:
   (ok(u?.prompt_n)&&ok(u?.cache_n)?u.prompt_n+u.cache_n:null);
 const output=ok(u?.completion_tokens)?u.completion_tokens:u?.predicted_n;
 if(!ok(input)||!input||!ok(output)||!ok(input+output))return estimate;
 return {tokens:input+output,measured:true,input,output};
}
const aiPlatformContextGaugeModels=Object.freeze({"qwen4:35b-a3b-ud-iq2-xs-rtx-32k":{"label":"Qwen4 — RTX 96k","limit":98304},"qwen4:35b-a3b-q4-k-m-64k":{"label":"Qwen4 — Radeon 512k","limit":524288},"ecu-expert-radeon":{"label":"ECU Expert — Radeon 512k","limit":524288},"ecu-expert-radeon--opencode-test":{"label":"OpenCode TEST — Radeon 512k","limit":524288},"ecu-expert-rtx":{"label":"ECU Expert — RTX 96k","limit":98304},"ai-platform-administrator":{"label":"AI Platform Administrator 512k","limit":524288}});
function aiPlatformContextGaugeV1(el,usage,modelId){
 const cfg=Object.hasOwn(aiPlatformContextGaugeModels,modelId)?aiPlatformContextGaugeModels[modelId]:null;
 el.hidden=!cfg;
 if(!cfg)return;
 const q=name=>el.querySelector("[data-ctx-"+name+"]");
 const measured=usage?.measured===true;
 const prefix=measured?"":"≈ ";
 const tokens=usage?.estimated_tokens??usage?.tokens;
 const valid=typeof tokens==="number"&&Number.isFinite(tokens)&&tokens>=0;
 const used=valid?Math.round(tokens):null;
 const pct=valid?100*used/cfg.limit:null;
 const fmt=n=>n.toLocaleString("pl-PL");
 q("label").textContent=cfg.label;
 q("count").title=measured?"Ostatnie wywołanie llama.cpp · wejście z cache "+fmt(usage.input)+" · wyjście "+fmt(usage.output):"Szacunek WebUI do czasu otrzymania pomiaru";
 q("pct").textContent=valid?prefix+pct.toLocaleString("pl-PL",{minimumFractionDigits:1,maximumFractionDigits:1})+"%":"—";
 q("count").textContent=(valid?prefix+fmt(used):"—")+" / "+fmt(cfg.limit)+" tokenów"+(measured?" · ostatni pomiar":"");
 q("free").textContent=valid?(measured?"Wolne po pomiarze: ":"Wolne: ")+fmt(Math.max(0,cfg.limit-used)):"Po pierwszej wiadomości";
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
