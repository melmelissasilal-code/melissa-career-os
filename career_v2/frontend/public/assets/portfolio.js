/* Melissa Career OS — Vitrine Pública (v2.1 · Visual v1 resgatado, renderização segura) */
(() => {
  'use strict';

  const THEME_KEY = 'career-theme';
  const TAB_HASHES = {
    overview: 'visao',
    experience: 'experiencia',
    projects: 'portfolio',
    star: 'star',
    radar: 'radar',
  };
  const HASH_TO_TAB = Object.fromEntries(Object.entries(TAB_HASHES).map(([k, v]) => [v, k]));

  const BANNER_GRADIENTS = {
    ia: 'linear-gradient(135deg, #312e81 0%, #6366f1 60%, #8b5cf6 100%)',
    dados: 'linear-gradient(135deg, #1e3a8a 0%, #2563eb 60%, #0ea5e9 100%)',
    financas: 'linear-gradient(135deg, #78350f 0%, #d97706 60%, #f59e0b 100%)',
    rh: 'linear-gradient(135deg, #064e3b 0%, #059669 60%, #10b981 100%)',
    esg: 'linear-gradient(135deg, #134e4a 0%, #0d9488 60%, #14b8a6 100%)',
    produto: 'linear-gradient(135deg, #831843 0%, #db2777 60%, #ec4899 100%)',
    lideranca: 'linear-gradient(135deg, #1e1b4b 0%, #4f46e5 60%, #7c3aed 100%)',
    ops: 'linear-gradient(135deg, #0f172a 0%, #1e40af 60%, #3b82f6 100%)',
  };

  const PROJECT_AXES = [
    { id: 'todos', label: 'Todos' },
    { id: 'ia', label: 'IA & Automação' },
    { id: 'dados', label: 'Dados & Finanças' },
    { id: 'rh', label: 'RH, DEI & ESG' },
    { id: 'lideranca', label: 'Liderança & Produto' },
  ];

  const VERIFIED_CERTS = [
    {
      badge: 'Premiação Nacional · Out/2026',
      title: 'Prêmio Nacional Calouro do Semestre',
      org: 'Students For Liberty Brasil (SFLB)',
      desc: 'Destaque nacional à frente do Dragão do Mar (20 eventos realizados / 329 participantes).',
    },
    {
      badge: 'Credencial Oficial · Dez/2026',
      title: 'Microsoft Applied Skills: Generate reports with AI research agents',
      org: 'Microsoft Learn',
      desc: 'Habilidade prática verificada em orquestração e geração de relatórios com agentes de pesquisa de IA.',
      href: 'https://learn.microsoft.com/en-us/credentials/applied-skills/generate-reports-with-ai-research-agents/?wt.mc_id=studentamb_700331',
      linkLabel: 'Verificar credencial ↗',
    },
    {
      badge: 'Premiação Corporativa · Out/2026',
      title: 'Vittude Awards 2026 — Empresa Revelação (Enterprises)',
      org: 'Banco do Nordeste (Programa De Bem com o Trabalho)',
      desc: 'Apoio na estruturação do case e evidências que compuseram a conquista nacional do BNB.',
    },
    {
      badge: 'Desafio Quant · 2026',
      title: 'Desafio Quant AI 2026 — Aequitas Value Robot',
      org: 'Itaú Asset Management',
      desc: 'Desenvolvimento individual de robô quantitativo de Value Investing com certificado oficial emitido.',
    },
    {
      badge: 'Formação · Out–Dez/2026',
      title: 'Coletivo Online (11h) & Coletivo Coca-Cola Jovem',
      org: 'Instituto Coca-Cola Brasil',
      desc: 'Trilhas concluídas de desenvolvimento profissional, tecnologia e empregabilidade.',
    },
    {
      badge: 'IA Corporativa · 2026',
      title: 'IA para Todos',
      org: 'Banco do Nordeste · FIAP · Alura',
      desc: 'Certificação corporativa em fundamentos de IA generativa e engenharia de prompt.',
    },
    {
      badge: 'Idiomas · C1',
      title: 'Inglês Avançado (C1)',
      org: 'Wizard Maraponga (280h) · PET ADM Speak Up UFC (64h)',
      desc: 'Fluência avançada comprovada para leitura técnica, apresentações e projetos internacionais.',
    },
    {
      badge: 'Mercado Financeiro · 2026',
      title: 'Introdução a Fundos de Investimento & Carreira de Excelência',
      org: 'Universidade Corporativa BNB · Filantropia BTG Pactual',
      desc: 'Capacitação em mercado de capitais, alocação de fundos e desenvolvimento executivo.',
    },
  ];

  let currentAxis = 'todos';
  let starsExpanded = false;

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

  function norm(value) {
    return String(value || '')
      .toLowerCase()
      .normalize('NFD')
      .replace(/[\u0300-\u036f]/g, '');
  }

  function projectAxis(proj) {
    const tipo = norm(proj.tipo_projeto || '');
    const title = norm(proj.titulo || '');
    const combined = `${tipo} ${title}`;
    if (/\b(rh|pessoas|dei|esg|saude|inclusao|diversidade|vittude|malote|cordoes)\b/.test(combined)) return 'rh';
    if (/\b(financas|valuation|quant|quantitativas|dcf|ouro|setorial|auditoria|conciliacao|cvm)\b/.test(combined)) return 'dados';
    if (/\b(ia|inteligencia artificial|agente|agentes|multi-agente|prompt|prompts|n8n|gemini|automacao|software|fullstack|algoritmos|heuristicas)\b/.test(combined)) return 'ia';
    if (/\b(dados|bi|analytics)\b/.test(combined)) return 'dados';
    return 'lideranca';
  }

  function projectGradient(proj, idx) {
    const txt = norm([proj.tipo_projeto, proj.titulo].join(' '));
    if (/esg|inclusao|diversidade/.test(txt)) return BANNER_GRADIENTS.esg;
    if (/pessoas|saude|vittude|qualidade de vida/.test(txt)) return BANNER_GRADIENTS.rh;
    if (/financa|valuation|dcf|setorial/.test(txt)) return BANNER_GRADIENTS.financas;
    if (/quant|bi|dados|auditoria|analytics/.test(txt)) return BANNER_GRADIENTS.dados;
    if (/ia|agente|gemini|prompt|n8n|software|automacao/.test(txt)) return BANNER_GRADIENTS.ia;
    if (/produto|socrates|marketing|nestle|campus/.test(txt)) return BANNER_GRADIENTS.produto;
    if (/lideranca|dragao|governanca/.test(txt)) return BANNER_GRADIENTS.lideranca;
    const keys = Object.keys(BANNER_GRADIENTS);
    return BANNER_GRADIENTS[keys[idx % keys.length]];
  }

  function addLabeledText(parent, label, value) {
    if (!value) return;
    const p = el('p', 'card-synopsis');
    const strong = el('strong', '', `${label}: `);
    p.append(strong, document.createTextNode(String(value)));
    parent.appendChild(p);
  }

  function applyTheme(theme) {
    const isLight = theme === 'light';
    document.body.classList.toggle('light-mode', isLight);
    const btn = document.getElementById('themeToggle');
    if (btn) btn.textContent = isLight ? '🌙 Escuro' : '☀️ Claro';
    try { localStorage.setItem(THEME_KEY, isLight ? 'light' : 'dark'); } catch { /* ignore */ }
  }

  function activateTab(tabId, updateHash = true) {
    const target = document.getElementById(`tab-${tabId}`) ? tabId : 'overview';
    for (const btn of document.querySelectorAll('.nav-btn[data-tab]')) {
      const active = btn.dataset.tab === target;
      btn.classList.toggle('active', active);
      btn.setAttribute('aria-selected', String(active));
    }
    for (const pane of document.querySelectorAll('.tab-pane')) {
      pane.classList.toggle('active', pane.id === `tab-${target}`);
    }
    if (updateHash && TAB_HASHES[target]) {
      const nextHash = `#${TAB_HASHES[target]}`;
      if (window.location.hash !== nextHash) {
        try { window.history.replaceState(null, '', nextHash); } catch { /* ignore */ }
      }
    }
  }

  function setupNavigation() {
    for (const btn of document.querySelectorAll('.nav-btn[data-tab]')) {
      btn.addEventListener('click', () => {
        activateTab(btn.dataset.tab);
        window.scrollTo({ top: 0, behavior: 'smooth' });
      });
    }
    document.addEventListener('click', (event) => {
      const trigger = event.target.closest('[data-goto]');
      if (!trigger) return;
      activateTab(trigger.dataset.goto);
      window.scrollTo({ top: 0, behavior: 'smooth' });
    });
    const brand = document.getElementById('brand-link');
    if (brand) {
      brand.addEventListener('click', (event) => {
        event.preventDefault();
        activateTab('overview');
        window.scrollTo({ top: 0, behavior: 'smooth' });
      });
    }
    const rawHash = window.location.hash.replace(/^#/, '').toLowerCase();
    if (HASH_TO_TAB[rawHash]) activateTab(HASH_TO_TAB[rawHash], false);
  }

  function renderProfile(perfil, experiencias = []) {
    document.getElementById('pf-name').textContent = perfil.nome || 'Melissa Almeida';
    const subParts = [perfil.curso, perfil.instituicao, perfil.semestre, perfil.localizacao].filter(Boolean);
    document.getElementById('pf-subtitle').textContent = subParts.join(' · ');
    document.getElementById('pf-summary').textContent = perfil.resumo_profissional || '';

    const tagsRoot = document.getElementById('pf-hero-tags');
    tagsRoot.textContent = '';
    const hasPublicCoca = experiencias.some((exp) =>
      /coca-cola|fresh\s*minds/i.test(`${exp.instituicao || ''} ${exp.cargo || ''}`),
    );
    const highlightTags = [
      hasPublicCoca ? 'Fresh Minds Coca-Cola 2027' : 'Administração UFC (IRA 7,57)',
      'Ex-BNB (DEI & Analytics)',
      'Dragão do Mar · SFLB',
      'Ceará Finance',
      'Power BI & SQL',
      'IA & Automação',
      'Inglês C1',
    ];
    for (const label of highlightTags) {
      tagsRoot.appendChild(el('span', 'tag', label));
    }

    const links = document.getElementById('pf-links');
    links.textContent = '';
    const li = safeHref(perfil.linkedin_url);
    const headerLi = document.getElementById('header-linkedin');
    if (li) {
      if (headerLi) headerLi.href = li;
      const a = el('a', 'btn primary', 'LinkedIn ↗');
      a.href = li;
      a.target = '_blank';
      a.rel = 'noopener noreferrer';
      links.appendChild(a);
    }
    const gh = safeHref(perfil.github_url);
    if (gh) {
      const a = el('a', 'btn', 'GitHub ↗');
      a.href = gh;
      a.target = '_blank';
      a.rel = 'noopener noreferrer';
      links.appendChild(a);
    }
    const projBtn = el('button', 'btn soft', 'Ver Projetos →');
    projBtn.type = 'button';
    projBtn.dataset.goto = 'projects';
    links.appendChild(projBtn);
  }

  function renderStats(data) {
    const stats = document.getElementById('pf-stats');
    stats.textContent = '';
    const projs = (data.projetos || []).length;
    const stars = (data.historias_star || []).length;
    const skills = (data.competencias || []).length;
    const welcome = document.getElementById('pf-welcome-text');
    if (welcome) {
      welcome.textContent =
        `Explore meus ${projs} projetos práticos, matriz com ${skills} competências, banco com ${stars} histórias STAR e o dashboard interativo de People Analytics & DEI.`;
    }
    const items = [
      [(data.experiencias || []).length, 'Experiências', ''],
      [projs, 'Projetos e cases', ''],
      [stars, 'Histórias STAR', ''],
      [skills, 'Competências', ''],
      ['+4.480', 'Registros auditados', 'accent-green'],
      ['C1', 'Inglês avançado', 'accent-green'],
    ];
    for (const [num, label, cls] of items) {
      const box = el('div', cls ? `stat-card ${cls}` : 'stat-card');
      box.append(el('div', 'stat-val', num), el('div', 'stat-label', label));
      stats.appendChild(box);
    }
  }

  function renderRadarTop(areas) {
    const root = document.getElementById('pf-radar-top');
    root.textContent = '';
    const sorted = [...areas].sort((a, b) => (Number(b.fit_percentual) || 0) - (Number(a.fit_percentual) || 0));
    for (const area of sorted.slice(0, 4)) {
      const card = el('div', 'radar-item');
      const head = el('div', 'radar-header');
      const pct = Math.max(0, Math.min(100, Number(area.fit_percentual) || 0));
      head.append(el('span', 'radar-title', area.area_nome || 'Área'), el('span', 'radar-badge', `${pct}% Match`));
      const bg = el('div', 'progress-bar-bg');
      const fill = el('div', 'progress-bar-fill');
      fill.style.width = `${pct}%`;
      bg.appendChild(fill);
      card.append(head, bg);
      if (area.principais_forcas) card.appendChild(el('p', 'radar-desc', area.principais_forcas));
      root.appendChild(card);
    }
  }

  function renderHighlights(projects) {
    const root = document.getElementById('pf-highlights');
    root.textContent = '';

    // Highlight 1: Dashboard Interativo
    const dashCard = el('article', 'netflix-card');
    const dashBanner = el('div', 'card-banner featured-compact');
    dashBanner.style.background = 'linear-gradient(135deg, #1e40af 0%, #3b82f6 65%, #06b6d4 100%)';
    dashBanner.append(el('span', 'banner-org', 'SIMULAÇÃO INTERATIVA · DADOS SINTÉTICOS'), el('span', 'banner-title', 'Dashboard de People Analytics & DEI'));
    const dashBody = el('div', 'card-body');
    dashBody.appendChild(el('p', 'card-synopsis', 'Filtre por unidade e eixo temático para explorar adesão, eNPS e campanhas corporativas em tempo real.'));
    const dashLink = el('a', 'btn primary', '📊 Abrir Dashboard Interativo →');
    dashLink.href = 'dashboard_people_analytics_interativo.html';
    dashBody.appendChild(dashLink);
    dashCard.append(dashBanner, dashBody);
    root.appendChild(dashCard);

    // Pick 2 standout projects from data
    const preferredIds = [18, 17, 23, 1];
    const picked = [];
    for (const id of preferredIds) {
      const found = projects.find((p) => Number(p.id) === id);
      if (found && picked.length < 2) picked.push(found);
    }
    if (picked.length < 2) {
      for (const p of projects) {
        if (!picked.includes(p) && picked.length < 2) picked.push(p);
      }
    }

    picked.forEach((proj, idx) => {
      const card = el('article', 'netflix-card');
      const banner = el('div', 'card-banner featured-compact');
      banner.style.background = projectGradient(proj, idx);
      banner.append(el('span', 'banner-org', proj.organizacao || 'Projeto'), el('span', 'banner-title', proj.titulo || 'Projeto'));
      const body = el('div', 'card-body');
      if (proj.descricao) body.appendChild(el('p', 'card-synopsis', proj.descricao));
      if (proj.resultados_impacto) {
        const imp = el('div', 'impact-box');
        imp.append(el('strong', '', 'Impacto: '), document.createTextNode(proj.resultados_impacto));
        body.appendChild(imp);
      }
      const goBtn = el('button', 'btn soft', 'Ver no Portfólio Vivo →');
      goBtn.type = 'button';
      goBtn.dataset.goto = 'projects';
      body.appendChild(goBtn);
      card.append(banner, body);
      root.appendChild(card);
    });
  }

  function renderExperiences(exps) {
    const root = document.getElementById('pf-experiences');
    root.textContent = '';
    for (const exp of exps) {
      const card = el('article', 'timeline-card');
      const top = el('div', 'timeline-top');
      const heading = el('div');
      heading.appendChild(el('h3', '', `${exp.cargo || ''} — ${exp.instituicao || ''}`));
      const periodo = [exp.data_inicio, exp.data_fim].filter(Boolean).join(' até ');
      heading.appendChild(el('div', 'meta', [periodo, exp.area_principal].filter(Boolean).join(' · ')));
      top.appendChild(heading);
      if (exp.tipo) top.appendChild(el('span', 'tag', exp.tipo));
      card.appendChild(top);
      if (exp.resumo_atividades) card.appendChild(el('p', 'card-synopsis', exp.resumo_atividades));
      if (exp.impacto_quantitativo) {
        const imp = el('div', 'impact-box');
        imp.append(el('strong', '', 'Impacto: '), document.createTextNode(exp.impacto_quantitativo));
        card.appendChild(imp);
      }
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

  function renderProjectFilters(projects) {
    const root = document.getElementById('pf-project-filters');
    root.textContent = '';
    for (const axis of PROJECT_AXES) {
      const count = axis.id === 'todos'
        ? projects.length
        : projects.filter((p) => projectAxis(p) === axis.id).length;
      if (axis.id !== 'todos' && count === 0) continue;
      const btn = el('button', currentAxis === axis.id ? 'pill-btn active' : 'pill-btn', `${axis.label} (${count})`);
      btn.type = 'button';
      btn.addEventListener('click', () => {
        currentAxis = axis.id;
        for (const b of root.querySelectorAll('.pill-btn')) b.classList.remove('active');
        btn.classList.add('active');
        const q = document.getElementById('pf-project-search').value;
        renderProjects(projects, q);
      });
      root.appendChild(btn);
    }
  }

  function renderProjects(projects, query) {
    const root = document.getElementById('pf-projects');
    root.textContent = '';
    const q = norm(query).trim();
    const filtered = projects.filter((p) => {
      if (currentAxis !== 'todos' && projectAxis(p) !== currentAxis) return false;
      if (!q) return true;
      const hay = norm([p.titulo, p.organizacao, p.tipo_projeto, p.ferramentas_utilizadas, p.descricao, p.solucao, p.resultados_impacto].join(' '));
      return hay.includes(q);
    });
    const counter = document.getElementById('pf-project-count');
    if (counter) counter.textContent = `${filtered.length} de ${projects.length} projetos exibidos`;

    if (!filtered.length) {
      root.appendChild(el('div', 'empty-state', 'Nenhum projeto corresponde ao filtro atual. Tente limpar a busca ou selecionar "Todos".'));
      return;
    }

    filtered.forEach((proj, idx) => {
      const card = el('article', 'netflix-card');
      const banner = el('div', 'card-banner');
      banner.style.background = projectGradient(proj, idx);
      banner.append(
        el('span', 'banner-org', proj.organizacao || 'Projeto'),
        el('span', 'banner-title', proj.titulo || 'Projeto'),
      );
      const body = el('div', 'card-body');
      addLabeledText(body, 'Desafio', proj.desafio);
      addLabeledText(body, 'Solução', proj.solucao);
      if (proj.resultados_impacto) {
        const imp = el('div', 'impact-box');
        imp.append(el('strong', '', 'Resultados: '), document.createTextNode(proj.resultados_impacto));
        body.appendChild(imp);
      }
      const chips = el('div', 'chips');
      if (proj.tipo_projeto) chips.appendChild(el('span', 'chip type-chip', proj.tipo_projeto));
      if (proj.ferramentas_utilizadas) {
        for (const tool of String(proj.ferramentas_utilizadas).split(/[,;|]/)) {
          const clean = tool.trim();
          if (clean) chips.appendChild(el('span', 'chip', clean));
        }
      }
      body.appendChild(chips);
      card.append(banner, body);
      root.appendChild(card);
    });
  }

  function populateStarCompetences(stars) {
    const select = document.getElementById('pf-star-comp');
    if (!select) return;
    const comps = [...new Set(stars.map((s) => s.competencia_principal).filter(Boolean))].sort((a, b) => a.localeCompare(b, 'pt-BR'));
    while (select.options.length > 1) select.remove(1);
    for (const c of comps) {
      const opt = el('option', '', c);
      opt.value = c;
      select.appendChild(opt);
    }
  }

  function renderStars(stars, query, comp) {
    const root = document.getElementById('pf-stars');
    root.textContent = '';
    const q = norm(query).trim();
    const filtered = stars.filter((s) => {
      if (comp && s.competencia_principal !== comp) return false;
      if (!q) return true;
      const hay = norm([s.titulo, s.competencia_principal, s.competencias_secundarias, s.instituicao_origem, s.situacao, s.acao, s.resultado].join(' '));
      return hay.includes(q);
    });

    const counter = document.getElementById('pf-star-count');
    if (counter) counter.textContent = `${filtered.length} de ${stars.length} histórias exibidas`;

    if (!filtered.length) {
      root.appendChild(el('div', 'empty-state', 'Nenhuma história STAR corresponde à busca atual.'));
      return;
    }

    for (const st of filtered) {
      const det = el('details', 'star-card');
      det.open = starsExpanded;
      const sum = el('summary');
      const head = el('div');
      head.appendChild(el('div', 'star-head-title', st.titulo || 'História'));
      head.appendChild(el('div', 'star-head-meta', [st.competencia_principal, st.instituicao_origem].filter(Boolean).join(' · ')));
      sum.append(head, el('span', 'star-chevron', '▼'));
      det.appendChild(sum);

      const body = el('div', 'star-body');
      const blocks = [
        ['s', '📍 Situação', st.situacao],
        ['t', '🎯 Tarefa', st.tarefa],
        ['a', '⚙️ Ação', st.acao],
        ['r', '🏆 Resultado', st.resultado],
      ];
      for (const [cls, label, val] of blocks) {
        if (!val) continue;
        const b = el('div', `star-block ${cls}`);
        b.append(el('strong', '', label), document.createTextNode(String(val)));
        body.appendChild(b);
      }
      det.appendChild(body);
      root.appendChild(det);
    }
  }

  function renderRadarFull(areas) {
    const root = document.getElementById('pf-radar');
    root.textContent = '';
    const sorted = [...areas].sort((a, b) => (Number(b.fit_percentual) || 0) - (Number(a.fit_percentual) || 0));
    for (const area of sorted) {
      const card = el('article', 'radar-item');
      card.style.marginBottom = '0';
      const head = el('div', 'radar-header');
      const pct = Math.max(0, Math.min(100, Number(area.fit_percentual) || 0));
      head.append(
        el('span', 'radar-title', area.area_nome || 'Área'),
        el('span', 'radar-badge', `${pct}% · ${area.nivel_afinidade || 'Match'}`),
      );
      const bg = el('div', 'progress-bar-bg');
      const fill = el('div', 'progress-bar-fill');
      fill.style.width = `${pct}%`;
      bg.appendChild(fill);
      card.append(head, bg);
      if (area.principais_forcas) card.appendChild(el('p', 'radar-desc', area.principais_forcas));
      root.appendChild(card);
    }
  }

  function renderCerts() {
    const root = document.getElementById('pf-certs');
    root.textContent = '';
    for (const c of VERIFIED_CERTS) {
      const card = el('article', 'cert-card');
      card.append(
        el('span', 'cert-badge', c.badge),
        el('h3', '', c.title),
        el('div', 'meta', c.org),
        el('p', '', c.desc),
      );
      const href = safeHref(c.href);
      if (href) {
        const a = el('a', 'cert-link', c.linkLabel || 'Ver comprovante ↗');
        a.href = href;
        a.target = '_blank';
        a.rel = 'noopener noreferrer';
        card.appendChild(a);
      }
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
      const card = el('article', 'skill-card');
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
    const projects = data.projetos || [];
    const stars = data.historias_star || [];
    const areas = data.radar_areas || [];

    renderProfile(data.perfil || {}, data.experiencias || []);
    renderStats(data);
    renderRadarTop(areas);
    renderHighlights(projects);
    renderExperiences(data.experiencias || []);
    renderProjectFilters(projects);

    const projSearch = document.getElementById('pf-project-search');
    renderProjects(projects, projSearch.value);
    projSearch.addEventListener('input', () => renderProjects(projects, projSearch.value));

    populateStarCompetences(stars);
    const starSearch = document.getElementById('pf-star-search');
    const starComp = document.getElementById('pf-star-comp');
    const starToggle = document.getElementById('pf-star-toggle-all');
    const updateStars = () => renderStars(stars, starSearch.value, starComp.value);
    updateStars();
    starSearch.addEventListener('input', updateStars);
    starComp.addEventListener('change', updateStars);
    starToggle.addEventListener('click', () => {
      starsExpanded = !starsExpanded;
      starToggle.textContent = starsExpanded ? 'Recolher todas' : 'Expandir todas';
      for (const det of document.querySelectorAll('#pf-stars details.star-card')) {
        det.open = starsExpanded;
      }
    });

    renderRadarFull(areas);
    renderCerts();
    renderSkills(data.competencias || []);

    const buildId = data.meta && data.meta.build_id ? String(data.meta.build_id).slice(0, 12) : 'local';
    const footer = document.getElementById('pf-footer');
    footer.textContent = '';
    footer.append(
      el('span', '', `Melissa Career OS · Vitrine Pública Sanitizada · build ${buildId}`),
      el('span', '', 'Dados revisados factualmente · Nenhuma informação privada de candidatura é exibida aqui.'),
    );
  }

  async function init() {
    let savedTheme = 'dark';
    try { savedTheme = localStorage.getItem(THEME_KEY) || 'dark'; } catch { /* ignore */ }
    applyTheme(savedTheme);

    const themeBtn = document.getElementById('themeToggle');
    if (themeBtn) {
      themeBtn.addEventListener('click', () => {
        const next = document.body.classList.contains('light-mode') ? 'dark' : 'light';
        applyTheme(next);
      });
    }

    setupNavigation();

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
    if (window.CAREER_DATA) {
      renderAll(window.CAREER_DATA);
    } else {
      document.getElementById('pf-name').textContent = 'Dados indisponíveis';
      document.getElementById('pf-summary').textContent = 'Execute career_os.py sync para gerar os dados públicos do portfólio.';
    }
  }

  init();
})();
