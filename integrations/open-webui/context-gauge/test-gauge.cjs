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
assert.equal(nodes.label.textContent,'Qwen4 — RTX 64k');
assert.equal(nodes.pct.textContent,'≈ 19,0%');
assert.ok(n(nodes.count.textContent).includes('12480/65536'));
assert.equal(n(nodes.free.textContent),'Wolne:53056');
assert.ok(Math.abs(parseFloat(nodes.fill.style.width)-19.04296875)<.001);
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
 ['ecu-expert-rtx','ECU Expert — RTX 64k',65536],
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
assert.equal(nodes.label.textContent,'Qwen4 — RTX 64k');
console.log('CONTEXT_GAUGE_LOGIC_PASS');
