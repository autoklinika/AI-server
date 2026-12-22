const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const run=vm.runInThisContext(fs.readFileSync('gauge.js','utf8')+'\n'+fs.readFileSync('rtx.js','utf8')+'\naiB3Gauge');
const el={isConnected:true,cloneNode(){let nodes={};return {remove(){},removeAttribute(){},setAttribute(){},querySelector(k){return nodes[k]??={style:{},setAttribute(){},removeAttribute(){},classList:{toggle(){}}}}}},appendChild(row){this.row=row}};
const model='ecu-expert-radeon--opencode-test',h={currentId:'m',messages:{m:{role:'assistant',model,done:true}}};
global.document={hidden:false};global.fetch=async()=>({ok:true,json:async()=>({phase:'DONE',tokens:49152})});
run(el,null,null,model);assert.equal(el.row.querySelector('[data-ctx-phase]').textContent,'💤');
run(el,'chat',h,model);
setTimeout(()=>{assert.equal(el.row.querySelector('[data-ctx-phase]').textContent,'✓');assert.ok(el.row.querySelector('[data-ctx-pct]').textContent.includes('50,0'));run(el,'chat',h,'ecu-expert-radeon');assert.ok(!el.__b3);console.log('RTX gauge state, tokens and cleanup PASS')},40)
