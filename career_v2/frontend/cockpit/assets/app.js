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
