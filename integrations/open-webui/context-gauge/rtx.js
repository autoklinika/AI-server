function aiB3Gauge(el,chat,history,mid){
 const id=history?.currentId,msg=history?.messages?.[id],key=JSON.stringify([mid,chat,id,msg?.done]);
 const old=el.__b3;
 if(old?.key===key)return;
 if(old){clearTimeout(old.timer);old.controller?.abort();old.row.remove();delete el.__b3}
 if(mid!=="ecu-expert-radeon--opencode-test")return;
 const row=el.cloneNode(true);
 row.removeAttribute("data-aiplatform-context-v1");
 row.setAttribute("data-b3-rtx","");
 row.className="mt-2";
 row.title="Ostatni zmierzony kontekst OpenCode w tej odpowiedzi. Stan zadania nie potwierdza testów.";
 const state=el.__b3={row,key};
 const icon=row.querySelector("[data-ctx-phase]");
 const phases={IDLE:["💤","Brak zlecenia"],PENDING:["⇣","Oczekiwanie lub przetwarzanie"],THINK:["⟳","Rozumowanie"],TOOL:["🔧︎","Narzędzie"],OUT:["⇡","Generowanie"],DONE:["✓","Zadanie zakończone"],STOP:["■","Przerwano"],ERROR:["✕","Błąd"],UNKNOWN:["?","Brak danych"]};
 function paint(data){
   const phase=Object.hasOwn(phases,data?.phase)?data.phase:"UNKNOWN";
   aiPlatformContextGaugeV1(row,{tokens:data?.tokens},"qwen4:35b-a3b-ud-iq2-xs-rtx-32k");
   row.querySelector("[data-ctx-label]").textContent="OpenCode — RTX 96k";
   row.querySelector("[data-ctx-track]").setAttribute("aria-label","Kontekst RTX");
   if(!Number.isFinite(data?.tokens))row.querySelector("[data-ctx-free]").textContent=phases[phase][1];
   icon.hidden=false;icon.removeAttribute("aria-hidden");icon.style.display="inline-block";
   icon.textContent=phases[phase][0];icon.title=phases[phase][1];icon.setAttribute("aria-label",icon.title);
   icon.style.color=({ERROR:"#dc5b56",THINK:"#c58a16",OUT:"#16a34a",PENDING:"#3b82f6",DONE:"#16a34a"})[phase]||"#64748b";
   icon.classList.toggle("animate-spin",phase==="THINK"&&!globalThis.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches);
 }
 paint({phase:"IDLE"});el.appendChild(row);
 if(!chat||!id||msg?.role!=="assistant"||(msg.selectedModelId??msg.model)!==mid)return;
 async function poll(){
  if(!el.isConnected||el.__b3!==state)return;
  if(!document.hidden){
   state.controller=new AbortController();
   const timeout=setTimeout(()=>state.controller.abort(),4500);
   let data;
   try{
    const response=await fetch("/api/v1/chats/"+encodeURIComponent(chat)+"/b3/rtx/"+encodeURIComponent(id),{credentials:"same-origin",cache:"no-store",signal:state.controller.signal,redirect:"error"});
    if(response.ok)data=await response.json();
   }catch{}finally{clearTimeout(timeout)}
   if(el.__b3!==state)return;
   paint(data);
   if(msg.done===true&&["DONE","STOP","IDLE","ERROR"].includes(data?.phase))return;
  }
  state.timer=setTimeout(poll,3000)
 }
 state.timer=setTimeout(poll,0)
}
