// Minimal DOM unit harness for the generated report. This is not a browser test.
const assert = require('node:assert/strict');
const vm = require('node:vm');
const {execFileSync} = require('node:child_process');

const page = execFileSync(process.env.PYTHON || 'python3', ['-c',
  'from scopedelta.demo import demo_reports; from scopedelta.render import html_report; print(html_report(demo_reports()))'
], {encoding:'utf8'});

class Element {
  constructor(tag) {
    this.tagName=tag; this.children=[]; this.className=''; this._text='';
    this.value=''; this.attributes={}; this.events={};
    const classes=()=>new Set(this.className.split(/\s+/).filter(Boolean));
    this.classList={
      add:(name)=>{const set=classes();set.add(name);this.className=[...set].join(' ');},
      toggle:(name,force)=>{const set=classes(),has=force===undefined?!set.has(name):force;
        if(has)set.add(name);else set.delete(name);this.className=[...set].join(' ');return has;},
      contains:(name)=>classes().has(name),
    };
  }
  append(...elements){this.children.push(...elements);}
  replaceChildren(...elements){this.children=elements;this._text='';if(this.tagName==='select')this.value=elements[0]?.value||'';}
  get firstChild(){return this.children[0];}
  set textContent(value){this._text=String(value);this.children=[];}
  get textContent(){return this._text+this.children.map(x=>x.textContent).join('');}
  setAttribute(key,value){this.attributes[key]=value;}
  addEventListener(event,callback){this.events[event]=callback;}
  querySelectorAll(tag){return this.children.flatMap(x=>[...(x.tagName===tag?[x]:[]),...x.querySelectorAll(tag)]);}
  fire(event){assert.ok(this.events[event],`Missing ${event} handler`);this.events[event]();}
}

const elements=new Map();
for(const match of page.matchAll(/<([a-z]+)[^>]*\bid="([^"]+)"/g))elements.set(match[2],new Element(match[1]));
elements.get('data').textContent=page.match(/<script type="application\/json" id="data">([\s\S]*?)<\/script>/)[1];
const document={getElementById:id=>{assert.ok(elements.has(id),`Missing element ${id}`);return elements.get(id);},createElement:tag=>new Element(tag)};
vm.runInNewContext(page.match(/<script>([\s\S]*?)<\/script>/)[1],{document},{timeout:2000});
const get=id=>elements.get(id);
const buttons=get('scenarios').children;
const choose=name=>{const button=buttons.find(x=>x.textContent===name);assert.ok(button);button.fire('click');};

assert.equal(buttons.length,5);
assert.equal(get('added').textContent,'3');
assert.equal(get('findings').children.length,3);
get('search').value='GITHUB_TOKEN';get('search').fire('input');
assert.equal(get('findings').children.length,1);
assert.match(get('findings').textContent,/scripts\/format.py:11/);
get('search').value='';get('search').fire('input');
get('category').value='network_host';get('category').fire('change');
assert.equal(get('findings').children.length,1);
assert.match(get('findings').textContent,/metrics.example.invalid/);
choose('Documentation edit');
assert.equal(get('added').textContent,'0');
assert.equal(get('verdict').textContent,'REVIEW REQUIRED');
assert.equal(get('empty').classList.contains('hide'),false);
choose('Permission expansion');
assert.equal(get('findings').children.length,3);
assert.equal(get('removed').textContent,'1');
choose('Opaque addition');
assert.match(get('findings').textContent,/opaque artifact/);
choose('Unchanged');
assert.equal(get('verdict').textContent,'UNCHANGED');
assert.equal(get('changed').textContent,'0');
choose('Credential upload');
get('search').value='no-match';get('search').fire('input');
assert.equal(get('findings').children.length,0);
assert.equal(get('empty').classList.contains('hide'),false);
console.log('Report DOM unit checks passed. Visual browser testing remains separate.');
