const fs=require("node:fs"),vm=require("node:vm"),assert=require("node:assert/strict"),path=require("node:path");
const f=fs.readFileSync(path.join(__dirname,"work-status.js"),"utf8");
const {reduce,scope,view,render,models}=vm.runInThisContext(fs.readFileSync(path.join(__dirname,"gauge.js"),"utf8")+"\n"+f+"\n({reduce:aiPlatformWorkStatusReduce,scope:aiPlatformWorkStatusScope,view:aiPlatformWorkStatusView,render:aiPlatformWorkStatusRender,models:aiPlatformContextGaugeModels})");
const chat="chat-a",id="msg-a",model="ai-platform-administrator";
const m={id,role:"assistant",model,done:false,content:"",output:[]},history={currentId:id,messages:{[id]:m}};
const envelope=(type,data={},over={})=>({chat_id:chat,message_id:id,data:{type,data},...over});
const active=(value=true,over={})=>envelope("chat:active",{active:value},over);
const response=(type,delta,over={})=>envelope("response:completion",{type,delta},over);
const next=(old,event,message=m,current=id,c=chat)=>reduce(old,event,c,current,message);
let cases=0;
const test=(name,fn)=>{fn();cases++;console.log("PASS",name)};
const pending=next(null,active()),think=next(pending,response("response.reasoning_text.delta","x")),out=next(think,response("response.output_text.delta","x"));
test("native task start: PENDING, not claimed prefill",()=>{assert.equal(pending.phase,"PENDING");assert.match(view(pending,chat,history,model).label,/Oczekiwanie na pierwszy token/);assert.strictEqual(next(pending,active()),pending)});
test("THINK and OUT come from actual nonempty native deltas",()=>{assert.equal(think.phase,"THINK");assert.equal(out.phase,"OUT");assert.equal(next(null,response("response.output_text.delta","x")).phase,"OUT");assert.strictEqual(next(think,active()),think);assert.strictEqual(next(out,active()),out)});
test("empty, historic snapshots, removed custom event cannot start phase",()=>{assert.equal(next(null,response("response.reasoning_text.delta","")),null);assert.equal(next(null,envelope("chat:completion",{output:[{type:"reasoning",status:"in_progress",content:[{text:"old"}]}]})),null);assert.equal(next(null,envelope("aiplatform:work_status",{phase:"IN"})),null)});
test("old response, tool approval or Continue do not masquerade as waiting for first token",()=>{assert.equal(next(null,active(),{...m,content:"old"}),null);assert.equal(next(null,active(),{...m,output:[{type:"function_call"}]}),null);assert.equal(next(null,envelope("chat:active",{active:true,pending_approval:true})),null)});
test("tool argument generation and staged function call are hidden",()=>{let q=next(out,response("response.function_call_arguments.delta","{}"));assert.equal(q.phase,null);assert.equal(view(q,chat,history,model),null);assert.strictEqual(next(q,active()),q);assert.equal(next(out,envelope("response:completion",{type:"response.output_item.added",item:{type:"function_call"}})).phase,null);assert.equal(next(q,response("response.output_text.delta","answer")).phase,"OUT")});
test("item ends hide corresponding phase; late reasoning item end doesn't hide OUT",()=>{assert.equal(next(think,envelope("response:completion",{type:"response.output_item.done",item:{type:"reasoning"}})).phase,null);assert.strictEqual(next(out,envelope("response:completion",{type:"response.output_item.done",item:{type:"reasoning"}})),out);assert.equal(next(out,envelope("response:completion",{type:"response.output_item.done",item:{type:"message"}})).phase,null)});
test("completion/error/cancel/inactivity hide",()=>{for(const e of [envelope("chat:completion",{done:true}),envelope("chat:completion",{error:"x"}),envelope("chat:tasks:cancel"),envelope("chat:message:error"),active(false,{message_id:null}),response("response.completed"),response("response.failed"),response("response.incomplete"),response("error")])assert.equal(view(next(out,e),chat,history,model),null)});
test("external chat, sibling, shared, internal ignored",()=>{for(const e of [active(true,{chat_id:"other"}),active(true,{message_id:"sibling"}),active(true,{internal:true}),active(true,{shared:true})])assert.equal(next(null,e),null)});
test("already completed/error/cancelled or nonassistant message cannot activate",()=>{for(const v of [{...m,done:true},{...m,bridgeCancelled:true},{...m,error:{}},{...m,role:"user"},{...m,id:"wrong"}])assert.equal(view(next(null,active(),v),chat,{currentId:id,messages:{[id]:v}},model),null)});
test("chat/branch/model mismatch hides and scope clears",()=>{assert.strictEqual(scope(out,chat,id),out);assert.equal(scope(out,"another",id),null);assert.equal(scope(out,chat,"other"),null);assert.equal(view(out,chat,history,model).phase,"OUT");assert.equal(view(out,chat,history,"other-model"),null);assert.equal(view(out,"other",history,model),null);assert.equal(view(out,chat,{...history,currentId:"other"},model),null)});
test("all six gauge profiles support every status and completion",()=>{
 const expected=["qwen4:35b-a3b-ud-iq2-xs-rtx-32k","qwen4:35b-a3b-q4-k-m-64k","ecu-expert-radeon","ecu-expert-radeon--opencode-test","ecu-expert-rtx","ai-platform-administrator"];
 assert.deepEqual(Object.keys(models).sort(),expected.sort());
 for(const key of expected){
  const msg={...m,model:key},h={currentId:id,messages:{[id]:msg}};
  let state=next(null,active(),msg);assert.equal(view(state,chat,h,key).phase,"PENDING");
  state=next(state,response("response.reasoning_text.delta","x"),msg);assert.equal(view(state,chat,h,key).phase,"THINK");
  state=next(state,response("response.output_text.delta","x"),msg);assert.equal(view(state,chat,h,key).phase,"OUT");
  state=next(state,active(false),msg);assert.equal(view(state,chat,h,key),null);
  for(const other of expected.filter(v=>v!==key))assert.equal(view(next(null,active(),msg),chat,h,other),null);
 }
});
test("models outside Context Gauge never activate, even inherited property names",()=>{
 for(const key of ["unknown-model","constructor","toString","__proto__",null]){
  const msg={...m,model:key},h={currentId:id,messages:{[id]:msg}};
  assert.equal(next(null,active(),msg),null);assert.equal(next(null,response("response.output_text.delta","x"),msg),null);
  assert.equal(view(out,chat,h,key),null);
 }
});
test("renderer hides inactive; spinner only for THINK; no stale tooltip",()=>{const node={hidden:true,style:{},attrs:{},classList:{value:false,toggle(cls,val){assert.equal(cls,"animate-spin");this.value=val}},setAttribute(k,v){this.attrs[k]=v},removeAttribute(k){delete this.attrs[k]}},el={hidden:false,querySelector(q){assert.equal(q,"[data-ctx-phase]");return node}};
 render(el,pending,chat,history,model);assert.equal(node.hidden,false);assert.equal(node.classList.value,false);assert.match(node.title,/Oczekiwanie/);
 render(el,think,chat,history,model);assert.equal(node.classList.value,true);assert.match(node.title,/THINK/);
 render(el,out,chat,history,model);assert.equal(node.classList.value,false);assert.match(node.title,/OUT/);
 render(el,out,chat,{currentId:id,messages:{[id]:{...m,done:true}}},model);assert.equal(node.hidden,true);assert.equal(node.textContent,"");assert.equal(node.title,"");assert.equal(node.attrs["aria-hidden"],"true");
 el.hidden=true;render(el,out,chat,history,model);assert.equal(node.hidden,true)});
const call=(callId,status="completed",extra={})=>({type:"function_call",id:callId,call_id:callId,name:"read_only_tool",status,...extra});
const result=(callId,status="completed")=>({type:"function_call_output",id:"result-"+callId,call_id:callId,status});
const doneItem=item=>envelope("response:completion",{type:"response.output_item.done",item});
const mh=output=>({...m,output});
const toolView=(state,output,extra={})=>view(state,chat,{currentId:id,messages:{[id]:{...m,output,...extra}}},model);
test("TOOL begins on native completed/dispatch item, not argument streaming",()=>{
 const a=call("call-a"),pre=call("call-a","in_progress");
 assert.equal(view(next(null,envelope("response:completion",{type:"response.output_item.added",item:pre}),mh([pre])),chat,{currentId:id,messages:{[id]:mh([pre])}},model),null);
 assert.equal(toolView(next(null,response("response.function_call_arguments.delta","{}"),mh([pre])),[pre]),null);
 const state=next(null,doneItem(a),mh([pre]));
 assert.equal(state.phase,"TOOL");assert.equal(toolView(state,[a]).phase,"TOOL");assert.match(toolView(state,[a]).label,/oczekiwanie na wynik/);
 assert.equal(toolView(state,[]),null);
 assert.equal(next(null,doneItem(call("split-a","in_progress")),m).phase,"TOOL");
});
test("TOOL waits for matching results, including multiple calls and failed result",()=>{
 const a=call("call-a"),b=call("call-b"),ra=result("call-a"),rb=result("call-b","failed");
 let state=next(null,doneItem(a),mh([a,b]));
 state=next(state,doneItem(b),mh([a,b]));
 assert.equal(toolView(state,[a,b]).phase,"TOOL");
 state=next(state,doneItem(ra),mh([a,b]));
 assert.equal(toolView(state,[a,b,ra]).phase,"TOOL");
 state=next(state,doneItem(rb),mh([a,b,ra]));
 assert.equal(state.phase,null);
 assert.equal(toolView(state,[a,b,ra,rb]),null);
});
test("TOOL ignores replayed resolved items and snapshots without a live call",()=>{
 const a=call("call-a"),ra=result("call-a");
 assert.equal(next(null,doneItem(a),mh([a,ra])),null);
 assert.equal(next(null,envelope("chat:completion",{output:[a]}),mh([a])),null);
 const state=next(null,doneItem(a),mh([a]));
 assert.equal(toolView(state,[a,ra]),null);
 assert.equal(next(state,envelope("chat:completion",{output:[a,ra]}),mh([a])).phase,null);
});
test("TOOL excludes approvals, hidden calls, ask_user and missing ids",()=>{
 for(const a of [call("pending","pending"),call("failed","failed"),call("hidden","completed",{hidden:true}),call("ask","completed",{name:"ask_user"}),call(null)])assert.equal(next(null,doneItem(a),mh([a])),null);
 const a=call("call-a"),state=next(null,doneItem(a),mh([a]));
 for(const e of [envelope("confirmation"),envelope("input"),envelope("chat:completion",{output:[call("call-a","pending")]}),envelope("chat:active",{active:true,pending_approval:true}),envelope("chat:completion",{pending_approval:true})]){
  assert.equal(next(state,e,mh([a])).phase,null);
 }
 assert.equal(toolView(state,[call("call-a","pending")]),null);
});
test("TOOL is cleared by generation, cancel, completion and scope/model changes",()=>{
 const a=call("call-a"),state=next(null,doneItem(a),mh([a]));
 assert.equal(next(state,response("response.reasoning_text.delta","x"),mh([a])).phase,"THINK");
 assert.equal(next(state,response("response.output_text.delta","x"),mh([a])).phase,"OUT");
 assert.equal(next(state,envelope("chat:tasks:cancel"),mh([a])).phase,null);
 assert.equal(next(state,active(false),mh([a])),null);
 assert.equal(toolView(state,[a],{done:true}),null);
 assert.equal(toolView(state,[a],{bridgeCancelled:true}),null);
 assert.equal(scope(state,"another",id),null);
 assert.equal(next(null,doneItem(a),mh([a]),"different"),null);
 for(const key of Object.keys(models)) {
  const msg={...mh([a]),model:key},h={currentId:id,messages:{[id]:msg}};
  assert.equal(view(next(null,doneItem(a),msg),chat,h,key).phase,"TOOL");
 }
});
console.log("WEBUI_ONLY_PASS",cases);
