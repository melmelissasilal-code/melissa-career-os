(() => {
  'use strict';

  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = String(text);
    return node;
  }

  function safeHref(raw) {
    if (!raw || typeof raw !== 'string') return null;
    try {
      const url = new URL(raw);
      return url.protocol === 'https:' ? url.href : null;
    } catch {
      return null;
    }
  }

  function addField(parent, label, value) {
    if (!value) return;
    const p = el('p');
    p.style.margin = '0';
    const strong = el('strong', '', `${label}: `);
    p.appendChild(strong);
    p.appendChild(document.createTextNode(String(value)));
    parent.appendChild(p);
  }

  function renderProfile(perfil) {
    document.getElementById('pf-name').textContent = perfil.nome || 'Portfólio Profissional';
    const subParts = [perfil.curso, perfil.instituicao, perfil.semestre, perfil.localizacao].filter(Boolean);
    document.getElementById('pf-subtitle').textContent = subParts.join(' · ');
    document.getElementById('pf-summary').textContent = perfil.resumo_profissional || '';

    const links = document.getElementById('pf-links');
    links.textContent = '';
    const li = safeHref(perfil.linkedin_url);
    if (li) {
      const a = el('a', 'btn primary', 'LinkedIn');
      a.href = li;
      a.target = '_blank';
      a.rel = 'noopener noreferrer';
      links.appendChild(a);
    }
    const gh = safeHref(perfil.github_url);
    if (gh) {
      const a = el('a', 'btn', 'GitHub');
      a.href = gh;
      a.target = '_blank';
      a.rel = 'noopener noreferrer';
      links.appendChild(a);
    }
  }

  function renderStats(data) {
    const stats = document.getElementById('pf-stats');
    stats.textContent = '';
    const items = [
      [(data.experiencias || []).length, 'Experiências'],
      [(data.projetos || []).length, 'Projetos e cases'],
      [(data.historias_star || []).length, 'Histórias STAR'],
      [(data.competencias || []).length, 'Competências mapeadas'],
    ];
    for (const [num, label] of items) {
      const box = el('div', 'stat');
      box.appendChild(el('strong', '', num));
      box.appendChild(el('span', '', label));
      stats.appendChild(box);
    }
  }

  function renderExperiences(exps) {
    const root = document.getElementById('pf-experiences');
    root.textContent = '';
    for (const exp of exps) {
      const card = el('article', 'card');
      if (exp.tipo) card.appendChild(el('span', 'badge', exp.tipo));
      card.appendChild(el('h3', '', `${exp.cargo || ''} — ${exp.instituicao || ''}`));
      const periodo = [exp.data_inicio, exp.data_fim].filter(Boolean).join(' até ');
      card.appendChild(el('div', 'meta', [periodo, exp.area_principal].filter(Boolean).join(' · ')));
      if (exp.resumo_atividades) card.appendChild(el('p', '', exp.resumo_atividades));
      addField(card, 'Impacto', exp.impacto_quantitativo);
      if (exp.competencias_chave) {
        const chips = el('div', 'chips');
        for (const item of String(exp.competencias_chave).split(',')) {
          const clean = item.trim();
          if (clean) chips.appendChild(el('span', 'chip', clean));
        }
        card.appendChild(chips);
      }
      root.appendChild(card);
    }
  }

  function renderProjects(projects, query) {
    const root = document.getElementById('pf-projects');
    root.textContent = '';
    const q = (query || '').trim().toLowerCase();
    const filtered = projects.filter((p) => {
      if (!q) return true;
      const hay = [p.titulo, p.organizacao, p.tipo_projeto, p.ferramentas_utilizadas, p.descricao]
        .filter(Boolean)
        .join(' ')
        .toLowerCase();
      return hay.includes(q);
    });
    for (const proj of filtered) {
      const card = el('article', 'card');
      if (proj.tipo_projeto) card.appendChild(el('span', 'badge', proj.tipo_projeto));
      card.appendChild(el('h3', '', proj.titulo || 'Projeto'));
      if (proj.organizacao) card.appendChild(el('div', 'meta', proj.organizacao));
      if (proj.descricao) card.appendChild(el('p', '', proj.descricao));
      addField(card, 'Desafio', proj.desafio);
      addField(card, 'Solução', proj.solucao);
      addField(card, 'Resultados', proj.resultados_impacto);
      if (proj.ferramentas_utilizadas) {
        const chips = el('div', 'chips');
        for (const tool of String(proj.ferramentas_utilizadas).split(/[,;|]/)) {
          const clean = tool.trim();
          if (clean) chips.appendChild(el('span', 'chip', clean));
        }
        card.appendChild(chips);
      }
      root.appendChild(card);
    }
  }

  function renderStars(stars, query) {
    const root = document.getElementById('pf-stars');
    root.textContent = '';
    const q = (query || '').trim().toLowerCase();
    const filtered = stars.filter((s) => {
      if (!q) return true;
      const hay = [s.titulo, s.competencia_principal, s.instituicao_origem, s.resultado]
        .filter(Boolean)
        .join(' ')
        .toLowerCase();
      return hay.includes(q);
    });
    for (const st of filtered) {
      const det = el('details', 'star');
      const sum = el('summary');
      sum.appendChild(document.createTextNode(st.titulo || 'História'));
      sum.appendChild(el('span', 'star-sub', [st.competencia_principal, st.instituicao_origem].filter(Boolean).join(' · ')));
      det.appendChild(sum);
      const body = el('div', 'star-body');
      addField(body, 'Situação', st.situacao);
      addField(body, 'Tarefa', st.tarefa);
      addField(body, 'Ação', st.acao);
      addField(body, 'Resultado', st.resultado);
      det.appendChild(body);
      root.appendChild(det);
    }
  }

  function renderRadar(areas) {
    const root = document.getElementById('pf-radar');
    root.textContent = '';
    for (const area of areas) {
      const card = el('article', 'card');
      card.appendChild(el('h3', '', area.area_nome || 'Área'));
      const pct = Number(area.fit_percentual) || 0;
      card.appendChild(el('div', 'meta', `Aderência: ${pct}% · ${area.nivel_afinidade || ''}`));
      const bg = el('div', 'bar-bg');
      const fill = el('div', 'bar-fill');
      fill.style.width = `${Math.max(0, Math.min(100, pct))}%`;
      bg.appendChild(fill);
      card.appendChild(bg);
      addField(card, 'Principais forças', area.principais_forcas);
      root.appendChild(card);
    }
  }

  function renderSkills(skills) {
    const root = document.getElementById('pf-skills');
    root.textContent = '';
    const grouped = new Map();
    for (const sk of skills) {
      const cat = sk.categoria || 'Geral';
      if (!grouped.has(cat)) grouped.set(cat, []);
      grouped.get(cat).push(sk);
    }
    for (const [cat, list] of grouped.entries()) {
      const card = el('article', 'card');
      card.appendChild(el('h3', '', cat));
      const chips = el('div', 'chips');
      for (const sk of list) {
        const label = sk.nivel_proficiencia ? `${sk.nome} (${sk.nivel_proficiencia})` : sk.nome;
        chips.appendChild(el('span', 'chip', label));
      }
      card.appendChild(chips);
      root.appendChild(card);
    }
  }

  function renderAll(data) {
    renderProfile(data.perfil || {});
    renderStats(data);
    renderExperiences(data.experiencias || []);
    const projSearch = document.getElementById('pf-project-search');
    const starSearch = document.getElementById('pf-star-search');
    renderProjects(data.projetos || [], projSearch.value);
    renderStars(data.historias_star || [], starSearch.value);
    projSearch.addEventListener('input', () => renderProjects(data.projetos || [], projSearch.value));
    starSearch.addEventListener('input', () => renderStars(data.historias_star || [], starSearch.value));
    renderRadar(data.radar_areas || []);
    renderSkills(data.competencias || []);
    const buildId = data.meta && data.meta.build_id ? data.meta.build_id : 'local';
    document.getElementById('pf-footer').textContent =
      `Dados revisados factualmente · build ${buildId} · Nenhuma informação privada de candidatura é exibida nesta vitrine.`;
  }

  async function init() {
    if (window.location.protocol !== 'file:') {
      try {
        const res = await fetch('data.json', { cache: 'no-store' });
        if (res.ok) {
          renderAll(await res.json());
          return;
        }
      } catch {
        // Fallback to window.CAREER_DATA
      }
    }
    if (window.CAREER_DATA) renderAll(window.CAREER_DATA);
  }

  init();
})();
