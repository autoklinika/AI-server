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
render(el,{estimated_tokens:49152,tokens:1},RADEON);
assert.equal(nodes.pct.textContent,'≈ 75,0%');
assert.equal(nodes.fill.style.backgroundColor,'#d18a1c');
assert.equal(nodes.label.textContent,'Qwen4 — Radeon 64k');
render(el,{tokens:70000},RADEON);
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
console.log('CONTEXT_GAUGE_LOGIC_PASS');
