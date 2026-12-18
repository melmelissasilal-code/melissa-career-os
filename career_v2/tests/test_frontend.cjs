/* Dependency-free DOM contract tests. Not a substitute for browser visual QA. */
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const source = fs.readFileSync(path.join(__dirname,'../frontend/cockpit/assets/app.js'),'utf8');
class Element {
  constructor(tag='div') { this.tagName=tag; this.children=[]; this.events={}; this.dataset={}; this.value=''; this.textContent=''; this.hidden=false; this.attributes={}; }
  append(...items) { this.children.push(...items); }
  replaceChildren(...items) { this.children=[...items]; }
  addEventListener(name,fn) { this.events[name]=fn; }
  setAttribute(name,value) { this.attributes[name]=value; }
  closest() { return this; }
}
function fixture() {
  const deadline=new Date(Date.now()+3600000).toISOString();
  return {meta:{schema_version:'2.0',build_id:'abcdef0123456789'},revisao:{pendentes:2},avisos_anexos:[],
    experiencias:[],historias_star:[],projetos:[],autopsias:[],
    processos_seletivos:[
      {id:1,empresa:'<img src=x onerror=alert(1)>',cargo_vaga:'Dados',status:'Em andamento',etapa_atual:'Teste',categoria:'ativo',prazo_iso:deadline,autopsia_status:'pendente',curriculo_usado:'javascript:alert(1)'},
      {id:2,empresa:'Simulação',cargo_vaga:'Exemplo',status:'Exemplo',categoria:'exemplo',prazo_iso:deadline,autopsia_status:'pendente'},
      {id:3,empresa:'Encerrada',cargo_vaga:'Estágio',status:'Encerrado',categoria:'encerrado',autopsia_status:'concluida'}]};
}
async function boot(data,fetchImpl) {
  const ids={};
  for (const id of ['data-error','cards','filters','source','review','total','active','urgent','autopsy','autopsy-progress','alerts','search','count','portfolio','reload']) ids[id]=new Element();
  const buttons=['todos','urgentes','ativos','aguardando','encerrados','exemplos','contratados'].map(filter=>{const b=new Element('button');b.dataset.filter=filter;return b;});
  let ready;
  const context={window:{CAREER_DATA:data},document:{getElementById:id=>ids[id],createElement:tag=>new Element(tag),
    addEventListener:(name,fn)=>{if(name==='DOMContentLoaded') ready=fn;},querySelectorAll:()=>buttons},
    fetch:fetchImpl||(async()=>{throw new Error('fetch should not run');}),setInterval:()=>0,location:{reload(){}},console,Intl,Date,Map,String,Number};
  vm.runInNewContext(source,context);ready();
  await new Promise(resolve=>setImmediate(resolve));
  return {ids,buttons};
}
(async()=>{
  const {ids,buttons}=await boot(fixture());
  assert.equal(ids['data-error'].hidden,true);
  assert.equal(ids.cards.children.length,3);
  assert.equal(ids.urgent.textContent,1);
  assert.equal(ids.autopsy.textContent,'1 de 1 concluídas');
  const urgent=buttons.find(b=>b.dataset.filter==='urgentes');
  ids.filters.events.click({target:urgent});
  assert.equal(ids.cards.children.length,1);
  assert.equal(ids.cards.children[0].children[1].textContent,'<img src=x onerror=alert(1)>');
  const linkGroup=ids.cards.children[0].children.at(-1);
  assert.equal(linkGroup.children[1].tagName,'span');
  ids.filters.events.click({target:buttons.find(b=>b.dataset.filter==='exemplos')});
  assert.equal(ids.cards.children.length,1);
  assert.equal(ids.cards.children[0].children[1].textContent,'Simulação');
  ids.search.value='inexistente';ids.search.events.input();
  assert.equal(ids.count.textContent,'0 processos nesta visualização');
  const remote=await boot(undefined,async()=>({ok:true,json:async()=>fixture()}));
  assert.equal(remote.ids['data-error'].hidden,true);
  const broken=await boot(undefined,async()=>{throw new Error('offline');});
  assert.equal(broken.ids['data-error'].hidden,false);
  assert.equal(broken.ids.filters.disabled,true);
  assert.equal(broken.ids.cards.children.length,0);
  const schema=await boot({},async()=>({ok:true,json:async()=>({perfil:{}})}));
  assert.equal(schema.ids['data-error'].hidden,false);
  console.log('Frontend contracts passed: loading, fetch, schema, filters, alerts, autopsies, text rendering and unsafe link rejection.');
})().catch(error=>{console.error(error);process.exitCode=1;});
