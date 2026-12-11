const assert=require('node:assert/strict');
if(!globalThis.crypto)globalThis.crypto=require('node:crypto').webcrypto;
const engine=require('../web/engine.js');
let input='';process.stdin.setEncoding('utf8');process.stdin.on('data',chunk=>input+=chunk);
process.stdin.on('end',async()=>{
 try {
  const fixtures=JSON.parse(input);
  for(const item of fixtures.texts)assert.deepEqual(await engine.analyzeText(item.text),{signals:item.signals,references:item.references},item.text);
  for(const fixture of fixtures.cases){
   const snapshot=async(obj,label)=>engine.snapshot(Object.entries(obj).map(([path,text])=>{const data=new TextEncoder().encode(text);return {path,data,size:data.length,mode:'100644'};}),label,{modes:true});
   const result=engine.compare(await snapshot(fixture.before,'before'),await snapshot(fixture.after,'after'));
   for(const field of ['verdict','changes','added_signals','removed_signals','reference_changes','issues'])assert.deepEqual(result[field],fixture.expected[field],field);
  }
  const ignored=await engine.snapshot([{path:'.git/config',data:new Uint8Array(),size:0}],'selected');assert.equal(engine.compare(ignored,ignored).verdict,'INCOMPLETE');
  const oversize=await engine.snapshot([{path:'big',size:engine.LIMITS.max_file_bytes+1,arrayBuffer(){throw Error('must not read');}}],'selected');assert.equal(oversize.issues.length,2);
  const duplicate=await engine.snapshot([{path:'a',data:new Uint8Array([1]),size:1},{path:'a',data:new Uint8Array([2]),size:1}],'selected');assert.ok(duplicate.issues.some(s=>s.startsWith('Duplicate')));
  assert.equal((await engine.snapshot([{path:'../x',data:new Uint8Array(),size:0}],'selected')).files['../x'],undefined);
  console.log('Shared engine fixtures and browser coverage checks passed.');
 }catch(error){console.error(error);process.exitCode=1;}
});
