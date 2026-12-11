/* Browser-local byte comparison. No candidate code is evaluated or executed. */
(function (root) {
'use strict';
const cfg = typeof module !== 'undefined' && module.exports ? require('../scopedelta/rules.json') : JSON.parse(document.getElementById('rules').textContent);
const LIMITS = {max_files:2000,max_entries:5000,max_file_bytes:1048576,max_total_bytes:16777216,max_depth:32};
const order = (a,b) => a < b ? -1 : a > b ? 1 : 0;
const utf8 = new TextEncoder();
const clean = value => String(value).replace(/[\p{Cc}\p{Cf}\p{Cs}]/gu, c=>'\\u'+c.codePointAt(0).toString(16).padStart(4,'0'));
const validPath = path => typeof path === 'string' && path !== '' && !path.startsWith('/') && !/[\\\x00]/.test(path) && path.split('/').every(x=>x && x!=='.' && x!=='..');
const hash = async data => Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',data)),x=>x.toString(16).padStart(2,'0')).join('');
const rules = cfg.rules.map(([kind,value,level,pattern])=>({kind,value,level,re:new RegExp(pattern,'i')}));
const urlRe = new RegExp(cfg.url_pattern,'gi'), envRe = new RegExp(cfg.env_pattern,'g'), declarationRe = new RegExp(cfg.declaration_pattern);
const nsMapRe = new RegExp(cfg.ns_map_pattern,'i'), nsValueRe = new RegExp(cfg.ns_value_pattern,'i'), xmlnsRe = new RegExp(cfg.xmlns_pattern,'i');
const signalKey = s => JSON.stringify([s.kind,s.value]);
const keyOrder = (a,b) => order(a.kind,b.kind)||order(a.value,b.value);
async function analyzeText(text) {
 const found = new Map(), references = new Map();
 const lines = text.split(/\r\n|[\n\r\v\f\x1c-\x1e\x85\u2028\u2029]/);if(lines.at(-1)==='')lines.pop();
 let namespaceIndent = null;
 for(let index=0;index<lines.length;index++) {
  const line=lines[index], number=index+1, indent=line.length-line.trimStart().length;
  const add=(kind,value,level)=>{const s={kind,value,line:number,level};if(!found.has(signalKey(s)))found.set(signalKey(s),s);};
  if(namespaceIndent!==null && line.trim() && indent<=namespaceIndent && !nsMapRe.test(line))namespaceIndent=null;
  const isMap=nsMapRe.test(line), namespace=isMap||namespaceIndent!==null||nsValueRe.test(line)||xmlnsRe.test(line);
  if(isMap && !line.includes('}'))namespaceIndent=indent;
  const networkCall=rules.some(r=>r.kind==='network_code'&&r.re.test(line))||/\b(?:curl|wget)\b/i.test(line);
  for(const match of line.matchAll(urlRe)) {
   try {
    const raw=match[0].replace(/[.,;:]+$/,'');
    const authority=raw.slice(raw.indexOf('://')+3).split(/[/?#]/)[0].split('@').at(-1);
    if(/[\p{Cc}\p{Cf}\p{Cs}]/u.test(authority))throw Error('control');
    const parsed=new URL(raw);let host=parsed.hostname.toLowerCase();
    if(host.startsWith('[')&&host.endsWith(']'))host=host.slice(1,-1);
    if(!host)throw Error('host');
    if(namespace&&!networkCall){const s={kind:'namespace_reference',value:host,line:number,level:'info'};if(!references.has(signalKey(s)))references.set(signalKey(s),s);}
    else add('network_host',host,'medium');
   } catch {add('unparsed_url','URL requires manual review','medium');}
  }
  for(const match of line.matchAll(envRe)){const name=match[0];if(name.split('_').some(x=>['TOKEN','SECRET','PASSWORD','PASSWD','CREDENTIALS'].includes(x))||['API_KEY','PRIVATE_KEY','ACCESS_KEY'].some(x=>name.includes(x)))add('credential_reference',name,'high');}
  for(const rule of rules)if(rule.re.test(line))add(rule.kind,rule.value,rule.level);
  const segments=line.split('|');for(let i=0;i+1<segments.length;i++)if(/\b(?:curl|wget)\b/i.test(segments[i])&&/^\s*(?:bash|sh|zsh|python\d*|node)\b/i.test(segments[i+1]))add('download_execute','download piped to interpreter','high');
  const declaration=line.match(declarationRe);
  if(declaration){let value=declaration[3];if(['','|','>','|-','>-','|+','>+'].includes(value.trim())){const parts=[value];for(let j=index+1;j<lines.length;j++){const next=lines[j];if(next.trim()&&next.length-next.trimStart().length<=declaration[1].length)break;parts.push(next);}value=parts.join('\n');}add('permission_declaration',declaration[2]+' [sha256:'+(await hash(utf8.encode(value.trim()))).slice(0,16)+']','high');}
  for(const c of line)if(/[\p{Cf}\p{Cs}]/u.test(c))add('hidden_unicode','U+'+c.codePointAt(0).toString(16).toUpperCase().padStart(4,'0'),'high');
 }
 const sort=(a,b)=>a.line-b.line||keyOrder(a,b);
 return {signals:[...found.values()].sort(sort),references:[...references.values()].sort(sort)};
}
async function fileRecord(data,mode=null){
 const bytes=data instanceof Uint8Array?data:new Uint8Array(data);
 const result={sha256:await hash(bytes),size:bytes.length,mode,binary:false,signals:[],references:[]};
 try{if(bytes.includes(0))throw Error('binary');Object.assign(result,await analyzeText(new TextDecoder('utf-8',{fatal:true,ignoreBOM:true}).decode(bytes)));}catch{result.binary=true;}
 return result;
}
async function snapshot(inputs,label,options={}) {
 const snap={label:clean(label),files:Object.create(null),issues:[],excluded:[],digest:''};let total=0;
 const entries=Array.from(inputs);
 if(entries.length>LIMITS.max_entries){snap.issues.push('Selection exceeds the directory-entry limit');return finish(snap);}
 const paths=entries.map(file=>({file,path:file.path??(file.webkitRelativePath?file.webkitRelativePath.split('/').slice(1).join('/'):file.name)})).sort((a,b)=>order(a.path,b.path));
 for(const {file,path} of paths){
  if(!validPath(path)||path.split('/').length>LIMITS.max_depth+1){snap.issues.push('Unsupported path: '+clean(path));continue;}
  if(path.split('/').some(x=>cfg.ignored.includes(x))){snap.excluded.push(clean(path));continue;}
  if(Object.hasOwn(snap.files,path)){snap.issues.push('Duplicate path: '+clean(path));continue;}
  if(Object.keys(snap.files).length>=LIMITS.max_files){snap.issues.push('File limit reached');break;}
  if(!Number.isSafeInteger(file.size)||file.size<0||file.size>LIMITS.max_file_bytes||total+file.size>LIMITS.max_total_bytes){snap.issues.push('Byte limit: '+clean(path));continue;}
  try {
   const data=new Uint8Array(file.data??await file.arrayBuffer());
   if(data.length!==file.size||data.length>LIMITS.max_file_bytes||total+data.length>LIMITS.max_total_bytes){snap.issues.push('File size changed or exceeded limit: '+clean(path));continue;}
   total+=data.length;snap.files[path]=await fileRecord(data,options.modes?file.mode:null);
  } catch {snap.issues.push('Unreadable file: '+clean(path));}
 }
 if(!Object.keys(snap.files).length)snap.issues.push('No reviewable selected files found');
 return finish(snap);
}
async function finish(snap){snap.digest=await hash(utf8.encode(JSON.stringify(Object.keys(snap.files).sort(order).map(path=>[path,snap.files[path].sha256,snap.files[path].size,snap.files[path].mode]))));return snap;}
const suffix=path=>{const name=path.split('/').at(-1);const n=name.lastIndexOf('.');return n>0?name.slice(n).toLowerCase():'';};
function compare(before,after,scope='selected-file-bytes') {
 const a=before.files,b=after.files,changes=[],added_signals=[],removed_signals=[],reference_changes=[];
 const removed=new Map(),moved=new Map();
 for(const path of Object.keys(a).filter(p=>!Object.hasOwn(b,p)).sort(order)){const sha=a[path].sha256;if(!removed.has(sha))removed.set(sha,[]);removed.get(sha).push(path);}
 for(const path of Object.keys(b).filter(p=>!Object.hasOwn(a,p)).sort(order)){const matches=removed.get(b[path].sha256);if(matches?.length)moved.set(path,matches.shift());}
 const previousPaths=new Set(moved.values());
 for(const path of [...new Set([...Object.keys(a),...Object.keys(b)])].filter(p=>!previousPaths.has(p)).sort(order)) {
  const previous=moved.get(path)??path,old=a[previous],next=b[path];
  if(old&&next&&old.sha256===next.sha256&&old.mode===next.mode&&!moved.has(path))continue;
  const metadata=record=>record?Object.fromEntries(['sha256','size','mode','binary'].map(k=>[k,record[k]])):null;
  const change={path:clean(path),status:moved.has(path)?'renamed':!old?'added':!next?'removed':'modified',before:metadata(old),after:metadata(next)};if(moved.has(path))change.previous_path=clean(previous);changes.push(change);
  const oldKeys=new Map((old?.signals??[]).map(s=>[signalKey(s),s])),newKeys=new Map((next?.signals??[]).map(s=>[signalKey(s),s]));
  for(const s of [...newKeys.values()].filter(s=>!oldKeys.has(signalKey(s))).sort(keyOrder))added_signals.push({path:clean(path),...s});
  for(const s of [...oldKeys.values()].filter(s=>!newKeys.has(signalKey(s))).sort(keyOrder))removed_signals.push({path:clean(previous),...s});
  for(const [status,record,other,referencePath] of [['added',next,old,path],['removed',old,next,previous]]){const keys=new Set((other?.references??[]).map(signalKey));for(const s of record?.references??[])if(!keys.has(signalKey(s)))reference_changes.push({status,path:clean(referencePath),...s});}
  if(next&&(!old||old.mode!==next.mode)&&next.mode==='100755')added_signals.push({path:clean(path),kind:'executable_file',value:'Executable bit added',line:1,level:'high'});
  if(next&&(!old||(moved.has(path)&&!cfg.code_suffixes.includes(suffix(previous))))&&cfg.code_suffixes.includes(suffix(path)))added_signals.push({path:clean(path),kind:'new_code_file',value:'New code artifact; inspect the full file',line:1,level:'medium'});
  if(next&&next.binary&&(!old||next.sha256!==old.sha256))added_signals.push({path:clean(path),kind:'opaque_artifact',value:'Changed binary or non-UTF-8 content; not semantically inspected',line:1,level:'high'});
 }
 const issues=[];for(const [side,snap] of [['before',before],['after',after]]){for(const message of snap.issues)issues.push({side,message});if(snap.excluded.length)issues.push({side,message:'Excluded '+snap.excluded.length+' paths; content was not inspected'});}
 return {schema:'scopedelta.report.v1',scope,verdict:issues.length?'INCOMPLETE':changes.length?'REVIEW_REQUIRED':'UNCHANGED',before:{label:before.label,digest:before.digest,files:Object.keys(a).length},after:{label:after.label,digest:after.digest,files:Object.keys(b).length},changes,added_signals,removed_signals,reference_changes,issues,limits:LIMITS,notice:'Static text matches are review prompts, not observed behavior, effective permissions, or safety certification. UNCHANGED means selected paths and bytes match. Browser coverage excludes executable modes, symlink metadata, empty directories and unselected files. Use the CLI for a filesystem or Git comparison. Identical-byte moves still require review. Source lines and URL secrets are omitted; filenames, hostnames and credential variable names remain. Review exports before sharing.'};
}
const api={analyzeText,fileRecord,snapshot,compare,hash,clean,validPath,LIMITS,version:cfg.version};
if(typeof module!=='undefined'&&module.exports)module.exports=api;else root.ScopeDelta=Object.freeze(api);
})(globalThis);
