const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const render=vm.runInThisContext(fs.readFileSync('gauge.js','utf8')+'\naiPlatformContextGaugeV1');
const nodes=Object.fromEntries(['label','pct','track','fill','count','free'].map(k=>[k,{
 textContent:'',style:{},attrs:{},setAttribute(n,v){this.attrs[n]=v},removeAttribute(n){delete this.attrs[n]}
}]));
const el={hidden:true,querySelector(q){return nodes[q.match(/^\[data-ctx-(.+)\]$/)[1]]}};
const RTX='qwen4:35b-a3b-ud-iq2-xs-rtx-32k',RADEON='qwen4:35b-a3b-q4-k-m-64k';
const n=s=>s.replace(/\s/g,'');
render(el,{tokens:12480},RTX);
assert.equal(el.hidden,false);
assert.equal(nodes.label.textContent,'Qwen4 — RTX 96k');
assert.equal(nodes.pct.textContent,'≈ 12,7%');
assert.ok(n(nodes.count.textContent).includes('12480/98304'));
assert.equal(n(nodes.free.textContent),'Wolne:85824');
assert.ok(Math.abs(parseFloat(nodes.fill.style.width)-12.6953125)<.001);
render(el,{estimated_tokens:393216,tokens:1},RADEON);
assert.equal(nodes.pct.textContent,'≈ 75,0%');
assert.equal(nodes.fill.style.backgroundColor,'#d18a1c');
assert.equal(nodes.label.textContent,'Qwen4 — Radeon 512k');
render(el,{tokens:560000},RADEON);
assert.equal(nodes.fill.style.width,'100%');
assert.equal(nodes.fill.style.backgroundColor,'#dc5b56');
assert.equal(nodes.free.textContent,'Wolne: 0');
assert.equal(nodes.track.attrs['aria-valuenow'],'100');
for(const u of [null,{}, {tokens:-1},{tokens:NaN},{tokens:'123'}]){
 render(el,u,RTX);
 assert.equal(nodes.pct.textContent,'—');
 assert.ok(!Object.hasOwn(nodes.track.attrs,'aria-valuenow'));
}
render(el,{tokens:0},RTX);
assert.equal(nodes.pct.textContent,'≈ 0,0%');
assert.equal(nodes.fill.style.width,'0%');
render(el,{tokens:10},'unknown-model');
assert.equal(el.hidden,true);
render(el,{tokens:10},null);
assert.equal(el.hidden,true);
// Workspace presets use the same estimator, capacity and threshold rules.
for(const [id,label,limit] of [
 ['ecu-expert-radeon','ECU Expert — Radeon 512k',524288],
 ['ecu-expert-radeon--opencode-test','OpenCode TEST — Radeon 512k',524288],
 ['ecu-expert-rtx','ECU Expert — RTX 96k',98304],
 ['ai-platform-administrator','AI Platform Administrator 512k',524288]
]){
 render(el,null,id);
 assert.equal(el.hidden,false);
 assert.equal(nodes.label.textContent,label);
 assert.equal(nodes.pct.textContent,'—');
 assert.ok(n(nodes.count.textContent).includes('/'+limit));
 assert.equal(nodes.free.textContent,'Po pierwszej wiadomości');
 assert.ok(!Object.hasOwn(nodes.track.attrs,'aria-valuenow'));
 render(el,{tokens:limit/4},id);
 assert.equal(nodes.pct.textContent,'≈ 25,0%');
 assert.ok(n(nodes.count.textContent).includes((limit/4)+'/'+limit));
 assert.equal(n(nodes.free.textContent),'Wolne:'+(3*limit/4));
 assert.equal(nodes.fill.style.width,'25%');
 assert.equal(nodes.fill.style.backgroundColor,'#299866');
 render(el,{estimated_tokens:3*limit/4,tokens:1},id);
 assert.equal(nodes.pct.textContent,'≈ 75,0%');
 assert.equal(nodes.fill.style.backgroundColor,'#d18a1c');
 render(el,{tokens:Math.ceil(.92*limit)},id);
 assert.equal(nodes.fill.style.backgroundColor,'#dc5b56');
 render(el,{tokens:limit+1024},id);
 assert.equal(nodes.fill.style.width,'100%');
 assert.equal(nodes.free.textContent,'Wolne: 0');
 assert.equal(nodes.track.attrs['aria-valuenow'],'100');
 render(el,{tokens:10},null);
 assert.equal(el.hidden,true);
 render(el,{tokens:10},'unknown-model');
 assert.equal(el.hidden,true);
}
render(el,{tokens:12480},RTX);
assert.equal(el.hidden,false);
assert.equal(nodes.label.textContent,'Qwen4 — RTX 96k');
// Synthetic measurement cases; no live profile, network or backend.
const measure=vm.runInThisContext('aiLatestContext');
const estimate={estimated_tokens:600};
const message={role:'assistant',model:RTX,usage:{prompt_tokens:120,completion_tokens:9,total_tokens:99999}};
const history={currentId:'a',messages:{a:message}};
const read=()=>measure(history,RTX,estimate);
assert.deepEqual(read(),{tokens:129,measured:true,input:120,output:9});
render(el,read(),RTX);
assert.equal(nodes.pct.textContent,'0,1%');
assert.match(n(nodes.count.textContent),/^129\/98304tokenów·ostatnipomiar/);
message.usage={cache_n:100,prompt_n:20,predicted_n:9};
assert.equal(read().tokens,129);
message.usage={prompt_tokens:120,completion_tokens:0};
assert.equal(read().tokens,120);
message.usage={prompt_tokens:120,completion_tokens:9,total_tokens:99999};
message.model=RADEON;assert.strictEqual(read(),estimate);message.model=RTX;
message.usage={total_tokens:99999};assert.strictEqual(read(),estimate);
message.usage={prompt_n:120,predicted_n:9};assert.strictEqual(read(),estimate);
message.usage={prompt_tokens:120,completion_tokens:9};message.role='user';assert.strictEqual(read(),estimate);
message.role='assistant';history.currentId='missing';assert.strictEqual(read(),estimate);
console.log('CONTEXT_GAUGE_LOGIC_AND_MEASUREMENT_PASS');
