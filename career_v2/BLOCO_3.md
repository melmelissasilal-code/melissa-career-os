# BLOCO 3 — FRONTEND INTEGRAL


## Arquivo: frontend/assets/app.js

`````javascript
/* Career OS 2.0. No embedded personal data; safe DOM rendering. */
(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const now = () => Date.now();
  const hour = 3600000;
  let data;
  let selected = 'todos';
  function el(tag, value, className) {
    const node = document.createElement(tag);
    if (value !== undefined) node.textContent = String(value ?? '');
    if (className) node.className = className;
    return node;
  }
  function valid(value) {
    return value && value.meta?.schema_version === '2.0' &&
      Array.isArray(value.processos_seletivos) && Array.isArray(value.autopsias);
  }
  function fail(message) {
    $('data-error').hidden = false;
    $('data-error').textContent = message;
    $('cards').replaceChildren();
    $('filters').disabled = true;
  }
  async function load() {
    try {
      if (valid(window.CAREER_DATA)) data = window.CAREER_DATA;
      else {
        const response = await fetch('data.json', {cache: 'no-store'});
        if (!response.ok) throw new Error(`HTTP ${response.status}`);
        data = await response.json();
      }
      if (!valid(data)) throw new Error('Schema incompatível; execute sync da v2.0.');
      $('data-error').hidden = true;
      $('filters').disabled = false;
      $('source').textContent = `SQLite · build ${data.meta.build_id.slice(0,12)} · horários de Brasília`;
      $('review').textContent = `${data.revisao.pendentes} registros aguardam revisão factual. ${data.avisos_anexos.length} vínculos de documentos precisam de revisão.`;
      render();
      renderPortfolio();
    } catch (error) {
      fail(`Dados indisponíveis. ${error.message} Execute career_os.py sync. Não há dados de demonstração substituindo seus registros.`);
    }
  }
  function date(value) {
    if (!value) return null;
    const number = Date.parse(value);
    return Number.isFinite(number) ? number : null;
  }
  function readable(value) {
    return new Intl.DateTimeFormat('pt-BR', {timeZone:'America/Sao_Paulo',dateStyle:'short',timeStyle:'short'}).format(value);
  }
  function state(p) {
    const due = date(p.prazo_iso);
    const active = p.categoria === 'ativo';
    const urgentText = /imediat|urgente/i.test(p.proximo_prazo || '');
    const overdue = active && due !== null && due < now();
    const urgent = active && (urgentText || (due !== null && due-now() <= 48*hour));
    const waiting = active && /aguard|retorno|triagem|submetid|an[aá]lise de perfil/i.test(`${p.status} ${p.etapa_atual}`);
    return {due,active,overdue,urgent,waiting};
  }
  function conflicts(rows) {
    const result = new Map();
    for (let i=0;i<rows.length;i++) {
      const p=rows[i], start=date(p.inicio_evento), end=date(p.fim_evento);
      if (p.categoria!=='ativo'||start===null||end===null||end<=start) continue;
      for (const q of rows.slice(i+1)) {
        const qs=date(q.inicio_evento), qe=date(q.fim_evento);
        if (q.categoria!=='ativo'||qs===null||qe===null||qe<=qs) continue;
        const overlap=Math.max(start,qs), until=Math.min(end,qe);
        if (overlap<until && until>now() && overlap<=now()+48*hour) {
          result.set(p.id,[...(result.get(p.id)||[]),q.empresa]);
          result.set(q.id,[...(result.get(q.id)||[]),p.empresa]);
        }
      }
    }
    return result;
  }
  function attachment(label, path) {
    if (!path || !/^documents\/[a-f0-9]{20}\.(pdf|png|jpe?g|webp)$/.test(path)) {
      return el('span',`${label}: não vinculado/revisado`,'muted');
    }
    const link = el('a',label);
    link.href=path; link.target='_blank'; link.rel='noopener noreferrer';
    return link;
  }
  function render() {
    if (!data) return;
    const rows=data.processos_seletivos, clashes=conflicts(rows);
    const closed=rows.filter(p=>p.categoria==='encerrado');
    const complete=closed.filter(p=>p.autopsia_status==='concluida').length;
    $('total').textContent=rows.length;
    $('active').textContent=rows.filter(p=>p.categoria==='ativo').length;
    $('urgent').textContent=rows.filter(p=>state(p).urgent).length;
    $('autopsy').textContent=closed.length ? `${complete} de ${closed.length} concluídas` : 'Nenhum processo encerrado';
    $('autopsy-progress').max=closed.length||1; $('autopsy-progress').value=complete;
    const alerts=$('alerts'); alerts.replaceChildren();
    for (const p of rows) {
      const s=state(p);
      if (s.urgent) alerts.append(el('p',`${p.empresa}: ${s.overdue?'prazo vencido':s.due===null?'ação imediata sem data':'prazo em até 48h'}${s.due!==null?' · '+readable(s.due):''}`,'warning'));
      if (clashes.has(p.id)) alerts.append(el('p',`${p.empresa}: sobreposição de agenda com ${clashes.get(p.id).join(', ')} nas próximas 48h.`,'danger'));
    }
    if (!alerts.children.length) alerts.append(el('p','Nenhum alerta nas datas registradas. Eventos sem início e fim não permitem verificar sobreposição.','muted'));
    const query=$('search').value.trim().toLocaleLowerCase('pt-BR');
    const filtered=rows.filter(p=>{
      const s=state(p);
      const match=selected==='todos'||(selected==='urgentes'&&s.urgent)||(selected==='aguardando'&&s.waiting)||
        (selected==='encerrados'&&p.categoria==='encerrado')||(selected==='exemplos'&&p.categoria==='exemplo')||
        (selected==='ativos'&&s.active)||(selected==='contratados'&&p.categoria==='contratado');
      return match && `${p.empresa} ${p.cargo_vaga} ${p.status}`.toLocaleLowerCase('pt-BR').includes(query);
    }).sort((a,b)=>(date(a.prazo_iso)??Infinity)-(date(b.prazo_iso)??Infinity)||a.id-b.id);
    $('count').textContent=`${filtered.length} processos nesta visualização`;
    const cards=$('cards'); cards.replaceChildren();
    for (const p of filtered) {
      const s=state(p), card=el('article',undefined,`card ${s.urgent?'urgent':''}`);
      card.append(el('span',p.categoria,'badge'),el('h3',p.empresa),el('p',p.cargo_vaga),el('p',p.status,'status'));
      card.append(el('p',p.etapa_atual||'Etapa a confirmar','muted'));
      card.append(el('p',s.due!==null?`Prazo: ${readable(s.due)}`:`Prazo: ${p.proximo_prazo||'não informado'}`));
      if (p.categoria==='encerrado') card.append(el('p',`Autópsia: ${p.autopsia_status.replaceAll('_',' ')}`));
      const links=el('div',undefined,'links');
      links.append(attachment('Dossiê',p.dossie_usado),attachment('Currículo usado',p.curriculo_usado));
      card.append(links); cards.append(card);
    }
    if (!filtered.length) cards.append(el('p','Nenhum processo corresponde ao filtro.'));
  }
  function renderPortfolio() {
    const area=$('portfolio'); area.replaceChildren();
    const sections=[['Experiências','experiencias','instituicao','resumo_atividades'],
      ['Histórias STAR','historias_star','titulo','resultado'],['Projetos','projetos','titulo','descricao']];
    for (const [title,key,label,body] of sections) {
      area.append(el('h3',title));
      if (!data[key]?.length) area.append(el('p','Aguardando revisão factual e autorização de divulgação.','muted'));
      for (const row of data[key]||[]) {
        const card=el('article',undefined,'card'); card.append(el('h4',row[label]),el('p',row[body])); area.append(card);
      }
    }
  }
  document.addEventListener('DOMContentLoaded',()=>{
    $('filters').addEventListener('click',event=>{
      const button=event.target.closest('button[data-filter]'); if (!button) return;
      selected=button.dataset.filter;
      for (const b of document.querySelectorAll('[data-filter]')) b.setAttribute('aria-pressed',String(b===button));
      render();
    });
    $('search').addEventListener('input',render);
    $('reload').addEventListener('click',()=>location.reload());
    load(); setInterval(render,60000);
  });
})();

`````


## Arquivo: frontend/dashboard_vagas.html

`````html
<!doctype html>
<html lang="pt-BR">
<head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex,nofollow"><title>Melissa · Career OS 2.0</title>
<style>
:root{color-scheme:dark;--bg:#0d1422;--panel:#172237;--border:#314058;--ink:#f4f6fc;--muted:#bac7dc;--accent:#83eed1}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.5 system-ui,sans-serif}
main{max-width:1180px;margin:auto;padding:36px 24px}header{display:flex;justify-content:space-between;align-items:center;gap:24px}
h1{font-size:clamp(2rem,4vw,3.2rem);margin:0;letter-spacing:-.04em}h2{font-size:1.3rem;margin-top:32px}.eyebrow{color:var(--accent);letter-spacing:.16em;font-size:.75rem;text-transform:uppercase}
.muted,small{color:var(--muted)}.metrics{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin:28px 0}.metric,.card,.notice{background:var(--panel);border:1px solid var(--border);border-radius:16px;padding:20px}
.metric strong{display:block;font-size:2rem}.metric:last-child strong{font-size:1rem;margin:8px 0}progress{width:100%;accent-color:var(--accent)}
fieldset{border:0;padding:0;display:flex;gap:8px;flex-wrap:wrap}legend{margin-bottom:10px}button,input{font:inherit;color:inherit;background:var(--panel);border:1px solid var(--border);border-radius:10px;padding:10px 14px}
button{cursor:pointer}button[aria-pressed=true]{background:var(--accent);color:#09231c;border-color:var(--accent)}button:focus-visible,a:focus-visible,input:focus-visible{outline:3px solid var(--accent);outline-offset:3px}
label{display:block;margin:16px 0 6px}input{width:100%}.cards{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px}.card h3{margin:10px 0 4px}.card p{margin:8px 0;overflow-wrap:anywhere}
.badge{font-size:.72rem;letter-spacing:.08em;text-transform:uppercase;color:var(--accent)}.status{font-weight:650}.urgent{border-color:#eeb85d}.links{display:flex;flex-wrap:wrap;gap:14px;margin-top:18px;font-size:.85rem}a{color:var(--accent)}
.warning,.danger{border-left:3px solid #eeb85d;padding:8px 14px;background:#282318}.danger{border-color:#ff8391;background:#311c2b}#data-error{background:#482331;border:1px solid #ff8391;padding:20px;border-radius:12px}#data-error[hidden]{display:none}
details{margin-top:32px}summary{cursor:pointer;font-weight:650}footer{margin-top:36px;border-top:1px solid var(--border);padding-top:16px;color:var(--muted);font-size:.85rem}
@media(max-width:700px){main{padding:24px 16px}.metrics{grid-template-columns:repeat(2,1fr)}.cards{grid-template-columns:1fr}header{align-items:flex-start}header button{font-size:.8rem}.metric{padding:14px}}
</style>
<script defer src="data.js"></script><script defer src="assets/app.js"></script>
</head>
<body><main>
<header><div><div class="eyebrow">Melissa Career OS · v2.0</div><h1>Seu próximo passo.</h1><p id="source" class="muted">Carregando a fonte canônica…</p></div><button id="reload">Recarregar</button></header>
<div id="data-error" role="alert" hidden></div>
<noscript><p>Ative JavaScript para consultar os dados. Nenhum dado de exemplo é exibido.</p></noscript>
<section class="metrics" aria-label="Resumo"><div class="metric">Processos<strong id="total">—</strong></div><div class="metric">Ativos<strong id="active">—</strong></div><div class="metric">Urgentes / vencidos<strong id="urgent">—</strong></div><div class="metric">Progresso de autópsias<strong id="autopsy">—</strong><progress id="autopsy-progress" value="0" max="1" aria-label="Autópsias concluídas"></progress></div></section>
<h2>Atenção agora</h2><section id="alerts" aria-live="polite"></section>
<h2>Processos seletivos</h2>
<fieldset id="filters" disabled><legend>Filtrar processos</legend><button data-filter="todos" aria-pressed="true">Todos</button><button data-filter="urgentes" aria-pressed="false">Ativos urgentes</button><button data-filter="ativos" aria-pressed="false">Todos os ativos</button><button data-filter="aguardando" aria-pressed="false">Aguardando retorno</button><button data-filter="encerrados" aria-pressed="false">Encerrados</button><button data-filter="exemplos" aria-pressed="false">Exemplos</button><button data-filter="contratados" aria-pressed="false">Estágios ativos</button></fieldset>
<label for="search">Buscar empresa, cargo ou status</label><input id="search" type="search" placeholder="Digite para filtrar"><p id="count" aria-live="polite" class="muted"></p><section id="cards" class="cards" aria-label="Vagas"></section>
<details><summary>Portfólio revisado</summary><div id="portfolio"></div></details>
<p id="review" class="notice"></p>
<footer>Prazos sem hora usam o fim do dia em Brasília. Conflitos exigem início e fim registrados. Este cockpit contém informações pessoais de candidatura: uso local; publicar na internet é uma decisão separada.</footer>
</main></body></html>

`````


## Arquivo: frontend/index.html

`````html
<!doctype html>
<html lang="pt-BR"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="refresh" content="0;url=dashboard_vagas.html"><title>Melissa Career OS</title><body><p><a href="dashboard_vagas.html">Abrir o cockpit e o portfólio revisado</a></p></body></html>

`````
