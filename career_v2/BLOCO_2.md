# BLOCO 2 — SCRIPTS PYTHON INTEGRAIS


## Arquivo: career_os.py

`````python
"""Melissa Career OS 2.0: canonical SQLite -> reproducible local publication."""
from __future__ import annotations

import argparse
import csv
import hashlib
import html
import io
import json
import math
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from collections import Counter
from contextlib import contextmanager
from datetime import datetime, time, timedelta, timezone
from pathlib import Path
from urllib.parse import quote

from migrate_v2 import REVIEW_QUERIES, category, connect, digest, normalized

HERE = Path(__file__).resolve().parent
DEFAULT_REPO = HERE.parent
DEFAULT_ROOT = DEFAULT_REPO.parent / 'MELISSA_CAREER_OS'
LOCAL_TZ = timezone(timedelta(hours=-3), 'America/Sao_Paulo (UTC-03)')
STOP = set('a o as os um uma de da do das dos e em no na nos nas para por com que se ao aos ou sua seu suas seus the and or of to in for with is are an on you your we our'.split())
PROHIBITED = re.compile(r'(70\s*%[^\n.]{0,80}assiduidade|assiduidade[^\n.]{0,80}70\s*%)', re.I)


def dumps(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + '\n'


def confined(base, rel):
    base = Path(base).resolve()
    rel = Path(rel)
    if rel.is_absolute() or rel.drive or '..' in rel.parts:
        raise ValueError(f'Caminho relativo inseguro: {rel}')
    target = (base / rel).resolve()
    if not target.is_relative_to(base):
        raise ValueError(f'Caminho fora da raiz: {rel}')
    return target


def atomic_write(path, content):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = content.encode('utf-8') if isinstance(content, str) else content
    fd, temporary = tempfile.mkstemp(prefix='.writing-', dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as file:
            file.write(raw)
            file.flush()
            os.fsync(file.fileno())
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)


@contextmanager
def lock(root):
    folder = Path(root) / '.career-build'
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / 'operation.lock'
    try:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError as exc:
        raise RuntimeError(f'Operação concorrente ou interrompida. Verifique o PID em {path}.') from exc
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as file:
            file.write(str(os.getpid()))
        yield
    finally:
        path.unlink(missing_ok=True)


def parse_date(raw):
    """ISO or dd/mm/yyyy within legacy prose. Dates without hour end at 23:59:59."""
    if not raw:
        return None
    value = str(raw).strip()
    match = re.search(r'\d{4}-\d{2}-\d{2}(?:[T ]\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}:\d{2})?)?', value)
    try:
        if match:
            token = match.group().replace('Z', '+00:00')
            dt = datetime.fromisoformat(token)
            if len(token) == 10:
                dt = datetime.combine(dt.date(), time(23, 59, 59))
            return dt.replace(tzinfo=LOCAL_TZ) if dt.tzinfo is None else dt
        match = re.search(r'(\d{2})/(\d{2})/(\d{4})(?:\s+(\d{2}):(\d{2}))?', value)
        if match:
            d, m, y, h, minute = match.groups()
            return datetime(int(y), int(m), int(d), int(h or 23), int(minute or 59),
                            0 if h else 59, tzinfo=LOCAL_TZ)
    except ValueError:
        return None
    return None


def require_v2(con):
    exists = con.execute('SELECT name FROM sqlite_master WHERE type=? AND name=?', ('table', 'schema_migrations')).fetchone()
    if not exists or not con.execute('SELECT version FROM schema_migrations WHERE version=?', ('2.0',)).fetchone():
        raise ValueError('Execute migrate_v2.py --db <banco> antes de operar a v2.0.')
    if con.execute('PRAGMA integrity_check').fetchone()[0] != 'ok' or con.execute('PRAGMA foreign_key_check').fetchall():
        raise ValueError('Falha de integridade SQLite; nenhuma saída foi alterada.')


def read_snapshot(db):
    con = connect(db, readonly=True)
    try:
        con.execute('BEGIN')
        require_v2(con)
        tables = {r[0] for r in con.execute('SELECT name FROM sqlite_master WHERE type=?', ('table',))}
        snapshot = {'processos_seletivos': [dict(r) for r in con.execute('SELECT * FROM processos_seletivos ORDER BY id')]}
        queries = {
            'meta': 'SELECT * FROM processo_meta ORDER BY processo_id',
            'autopsias': 'SELECT * FROM autopsias_reprovacoes ORDER BY id',
            'autopsia_slots': 'SELECT * FROM autopsia_slots ORDER BY processo_id',
            'cases_antes_do_case': 'SELECT * FROM cases_antes_do_case ORDER BY id',
            'checklists_etapa': 'SELECT * FROM checklists_etapa ORDER BY id',
            'revisoes_factuais': 'SELECT * FROM revisoes_factuais ORDER BY entidade,registro_id',
        }
        for key, query in queries.items():
            snapshot[key] = [dict(r) for r in con.execute(query)]
        for key, query in REVIEW_QUERIES.items():
            snapshot[key] = [dict(r) for r in con.execute(query)] if key in tables else []
        return snapshot
    finally:
        con.close()


def operational(snapshot, now=None):
    now = now or datetime.now(LOCAL_TZ)
    metas = {p['processo_id']: p for p in snapshot['meta']}
    slots = {p['processo_id']: p for p in snapshot['autopsia_slots']}
    autopsies = {p['processo_id'] for p in snapshot['autopsias']}
    rows = []
    for original in snapshot['processos_seletivos']:
        p = dict(original)
        meta = metas.get(p['id'], {})
        p['categoria'] = meta.get('categoria_override') or category(p['status'])
        due = parse_date(p.get('proximo_prazo'))
        hours = (due - now).total_seconds() / 3600 if due else None
        active = p['categoria'] == 'ativo'
        immediate = any(word in normalized(p.get('proximo_prazo')) for word in ('imediat', 'urgente'))
        p.update(prazo_iso=due.isoformat() if due else None,
                 prazo_vencido=active and hours is not None and hours < 0,
                 urgente=active and (immediate or (hours is not None and hours <= 48)),
                 proximos_7_dias=active and hours is not None and 0 <= hours <= 168,
                 prazo_indefinido=active and bool(p.get('proximo_prazo')) and due is None,
                 inicio_evento=meta.get('inicio_evento'), fim_evento=meta.get('fim_evento'),
                 dossie_usado=meta.get('dossie_usado'), conflitos=[],
                 autopsia_status=slots.get(p['id'], {}).get('status',
                     'em_revisao' if p['id'] in autopsies else 'pendente'))
        rows.append(p)
    for i, p in enumerate(rows):
        if p['categoria'] != 'ativo':
            continue
        start, end = parse_date(p['inicio_evento']), parse_date(p['fim_evento'])
        if not start or not end or end <= start:
            continue
        for q in rows[i+1:]:
            qs, qe = parse_date(q['inicio_evento']), parse_date(q['fim_evento'])
            if q['categoria'] == 'ativo' and qs and qe and qe > qs and max(start, qs) < min(end, qe):
                if max(start, qs) <= now + timedelta(hours=48) and min(end, qe) > now:
                    p['conflitos'].append(q['id'])
                    q['conflitos'].append(p['id'])
    return rows


def status(db):
    snapshot = read_snapshot(db)
    rows = operational(snapshot)
    print('MELISSA CAREER OS 2.0 | horário de Brasília')
    print('Categorias:', dict(Counter(p['categoria'] for p in rows)))
    print('Cadastros:', {k: len(snapshot[k]) for k in REVIEW_QUERIES})
    for p in rows:
        flags = []
        if p['prazo_vencido']: flags.append('PRAZO VENCIDO')
        if p['proximos_7_dias']: flags.append('PRÓXIMOS 7 DIAS')
        if p['urgente']: flags.append('URGENTE')
        if p['conflitos']: flags.append('CONFLITO DE AGENDA')
        if p['prazo_indefinido']: flags.append('DATA A CONFIRMAR')
        if p['categoria'] == 'encerrado' and p['autopsia_status'] != 'concluida': flags.append('AUTÓPSIA ' + p['autopsia_status'])
        print(f"[{p['id']}] {p['empresa']} | {p['cargo_vaga']} | {p['status']} | {p['etapa_atual'] or '-'}")
        if flags: print('  ' + ' / '.join(flags))
    pending = sum(r['decisao'] != 'aprovado' for r in snapshot['revisoes_factuais'])
    print(f'Revisões factuais pendentes/rejeitadas: {pending}')
    return rows


def approved_records(snapshot, table):
    reviews = {(r['entidade'], r['registro_id']): r for r in snapshot['revisoes_factuais']}
    out = []
    for row in snapshot[table]:
        review = reviews.get((table, row['id']))
        if (review and review['decisao'] == 'aprovado' and review['source_hash'] == digest(row)
                and review.get('evidencia') and not PROHIBITED.search(dumps(row))):
            out.append(row)
    return out


def publication_assets(root, repo):
    manifest = Path(root) / '18_PRIVACIDADE_E_PUBLICACAO' / 'publish_assets.json'
    assets, links = {}, {}
    if not manifest.exists():
        return assets, links
    for entry in json.loads(manifest.read_text(encoding='utf-8')):
        rel = entry['source']
        source = confined(root, rel)
        raw = source.read_bytes()
        if not entry.get('evidencia_revisao') or hashlib.sha256(raw).hexdigest() != entry['sha256']:
            raise ValueError(f'Asset sem revisão válida ou alterado após aprovação: {rel}')
        if source.suffix.lower() not in ('.pdf', '.png', '.jpg', '.jpeg', '.webp'):
            raise ValueError('Somente PDF e imagens revisados podem ser publicados como anexos.')
        output = 'documents/' + hashlib.sha256(raw).hexdigest()[:20] + source.suffix.lower()
        assets[confined(repo, output)] = raw
        links[Path(rel).as_posix()] = output
    return assets, links


def projection(snapshot, links):
    # Only operational allowlisted fields. Never publish private notes, contacts or raw feedback.
    fields = ('id','empresa','cargo_vaga','area','status','etapa_atual','data_candidatura','proximo_prazo',
              'categoria','prazo_iso','inicio_evento','fim_evento','autopsia_status')
    processes = []
    missing = []
    for p in operational(snapshot):
        row = {key: p.get(key) for key in fields}
        for key in ('inicio_evento', 'fim_evento'):
            parsed = parse_date(row.get(key))
            row[key] = parsed.isoformat() if parsed else None
        for key in ('curriculo_usado', 'dossie_usado'):
            ref = str(p.get(key) or '').replace('\\', '/')
            row[key] = links.get(ref)
            if ref and not row[key]:
                missing.append({'processo_id': p['id'], 'campo': key, 'motivo': 'Anexo ausente ou sem autorização de divulgação.'})
        processes.append(row)
    data = {key: approved_records(snapshot, key) for key in REVIEW_QUERIES}
    data['perfil'] = data['perfil'][-1] if data['perfil'] else {}
    data.update(processos_seletivos=processes,
                autopsias=[{'processo_id': p['id'], 'status': p['autopsia_status']}
                           for p in processes if p['categoria'] == 'encerrado'],
                cases_antes_do_case=[r for r in snapshot['cases_antes_do_case'] if r['status'] == 'aprovado'],
                checklists_etapa=[], avisos_anexos=missing,
                revisao={'pendentes': sum(len(snapshot[k])-len(approved_records(snapshot,k)) for k in REVIEW_QUERIES),
                         'aviso': 'Conteúdos profissionais não revisados ficam fora das saídas. CSVs não sincronizam o Notion automaticamente.'})
    # Checklist text is private; expose progress counts, not internal evidence.
    for p in processes:
        items = [r for r in snapshot['checklists_etapa'] if r['processo_id'] == p['id']]
        data['checklists_etapa'].append({'processo_id': p['id'], 'total': len(items),
                                      'concluidos': sum(r['concluido'] for r in items)})
    body_hash = hashlib.sha256(dumps(data).encode('utf-8')).hexdigest()
    data['meta'] = {'schema_version': '2.0', 'build_id': body_hash, 'timezone': 'America/Sao_Paulo',
                    'fonte': 'SQLite + Markdown canônicos; revisão factual por hash'}
    return data


def csv_bytes(rows, fields=None):
    fields = fields or sorted({key for row in rows for key in row}) or ['id']
    stream = io.StringIO(newline='')
    writer = csv.DictWriter(stream, fieldnames=fields, lineterminator='\n')
    writer.writeheader()
    for row in rows:
        safe = {}
        for key in fields:
            value = row.get(key)
            if isinstance(value, (list, dict)): value = json.dumps(value, ensure_ascii=False)
            if isinstance(value, str) and value.lstrip().startswith(('=', '+', '-', '@')): value = "'" + value
            safe[key] = value
        writer.writerow(safe)
    return stream.getvalue().encode('utf-8-sig')


def commit_outputs(root, outputs):
    """Journal + per-file atomic replacement. Restart restores incomplete generations."""
    journal = Path(root) / '.career-build' / 'journal.json'
    stash = Path(root) / '.career-build' / 'rollback'
    if journal.exists():
        old = json.loads(journal.read_text(encoding='utf-8'))
        for item in old:
            path = Path(item['path'])
            if item['previous'] is None: path.unlink(missing_ok=True)
            else: atomic_write(path, confined(stash, item['previous']).read_bytes())
        journal.unlink()
    stash.mkdir(parents=True, exist_ok=True)
    changed = {path: raw for path, raw in outputs.items() if not path.exists() or path.read_bytes() != raw}
    records = []
    for i, path in enumerate(changed):
        previous = str(i) if path.exists() else None
        if previous is not None: atomic_write(stash / previous, path.read_bytes())
        records.append({'path': str(path), 'previous': previous})
    atomic_write(journal, dumps(records))
    try:
        for path, raw in changed.items(): atomic_write(path, raw)
        for path, raw in outputs.items():
            if path.read_bytes() != raw: raise RuntimeError(f'Divergência após escrita: {path}')
        journal.unlink()
    except BaseException:
        for item in records:
            path = Path(item['path'])
            if item['previous'] is None: path.unlink(missing_ok=True)
            else: atomic_write(path, (stash / item['previous']).read_bytes())
        journal.unlink(missing_ok=True)
        raise
    return len(changed)


def sync(root, db, repo):
    root, repo = Path(root).resolve(), Path(repo).resolve()
    if root == repo or root.is_relative_to(repo) or repo.is_relative_to(root):
        raise ValueError('Fonte privada e destino devem ser diretórios separados, sem aninhamento.')
    with lock(root):
        snapshot = read_snapshot(db)
        assets, links = publication_assets(root, repo)
        data = projection(snapshot, links)
        raw = dumps(data)
        if PROHIBITED.search(raw): raise ValueError('Alegação proibida detectada na publicação.')
        outputs = dict(assets)
        outputs[repo / 'data.json'] = raw.encode('utf-8')
        outputs[repo / 'data.js'] = ('window.CAREER_DATA = ' + raw.rstrip() + ';\n').encode('utf-8')
        for relative in ('index.html', 'dashboard_vagas.html', 'assets/app.js'):
            outputs[confined(repo, relative)] = confined(HERE / 'frontend', relative).read_bytes()
        export_dir = root / '16_DASHBOARDS_E_NOTION' / 'CSV_EXPORTS_V2'
        for key, value in data.items():
            if isinstance(value, list) and key != 'avisos_anexos':
                outputs[export_dir / f'notion_{key}.csv'] = csv_bytes(value)
        outputs[export_dir / 'notion_perfil.csv'] = csv_bytes([data['perfil']] if data['perfil'] else [])
        # Compare decoded exports with the single snapshot before touching destination files.
        process_csv = outputs[export_dir / 'notion_processos_seletivos.csv'].decode('utf-8-sig')
        decoded = list(csv.DictReader(io.StringIO(process_csv)))
        if [(str(r['id']),r['status'],r['etapa_atual'] or '') for r in data['processos_seletivos']] != [
                (r['id'],r['status'],r['etapa_atual']) for r in decoded]:
            raise RuntimeError('Divergência SQLite -> CSV.')
        if json.loads(raw) != data: raise RuntimeError('Divergência JSON.')
        if read_snapshot(db) != snapshot: raise RuntimeError('Banco mudou durante o build. Execute sync novamente.')
        hashes = {str(p.relative_to(repo)).replace('\\','/'): hashlib.sha256(b).hexdigest()
                  for p,b in outputs.items() if p.is_relative_to(repo)}
        outputs[repo / 'career-build-manifest.json'] = dumps({'build_id': data['meta']['build_id'], 'files': hashes}).encode('utf-8')
        changed = commit_outputs(root, outputs)
    print(f'Sync validado: {len(data["processos_seletivos"])} processos; {changed} arquivos alterados; build {data["meta"]["build_id"][:12]}.')
    return data


def slug(value):
    result = re.sub(r'[^a-z0-9]+', '-', normalized(value)).strip('-')[:80]
    if not result: raise ValueError('Nome sem caracteres válidos para slug.')
    return result


def review_record(db, table, record_id, decision, evidence):
    if table not in REVIEW_QUERIES:
        raise ValueError('Entidade não permitida.')
    if not evidence.strip():
        raise ValueError('Registre a confirmação factual e a decisão de divulgação.')
    con = connect(db)
    try:
        with con:
            require_v2(con)
            row = next((r for r in con.execute(REVIEW_QUERIES[table]) if r['id'] == record_id),None)
            if row is None: raise ValueError('Registro inexistente.')
            if decision == 'aprovado' and PROHIBITED.search(dumps(dict(row))):
                raise ValueError('Alegação proibida. Corrija o conteúdo com confirmação da titular antes de aprovar.')
            old = con.execute('SELECT * FROM revisoes_factuais WHERE entidade=? AND registro_id=?',(table,record_id)).fetchone()
            con.execute('''INSERT INTO revisoes_factuais(entidade,registro_id,source_hash,decisao,motivo,evidencia)
                VALUES(?,?,?,?,?,?) ON CONFLICT(entidade,registro_id) DO UPDATE SET
                source_hash=excluded.source_hash,decisao=excluded.decisao,motivo=excluded.motivo,evidencia=excluded.evidencia''',
                (table,record_id,digest(row),decision,'Decisão explícita registrada pela titular',evidence))
            con.execute('''INSERT INTO audit_log(entidade,registro_id,evento,antes_json,depois_json,fonte,criado_em)
                VALUES(?,?,?,?,?,?,?)''',(table,record_id,'revisao_factual',dumps(dict(old)) if old else None,
                dumps({'decisao':decision,'source_hash':digest(row),'evidencia':evidence}),
                'CLI review-record',datetime.now(timezone.utc).isoformat()))
    finally:
        con.close()


def add_vaga(root, db, empresa, cargo, area, plataforma='A confirmar', status_value='Mapeada', key=None):
    if any(not s.strip() for s in (empresa,cargo,area,plataforma,status_value)):
        raise ValueError('Campos obrigatórios vazios.')
    payload = dict(empresa=empresa,cargo=cargo,area=area,plataforma=plataforma,status=status_value)
    token = digest(payload)
    key = key or token
    with lock(root):
        con = connect(db)
        created = []
        try:
            con.execute('BEGIN IMMEDIATE')
            require_v2(con)
            existing = con.execute('SELECT * FROM idempotency_keys WHERE chave=?', (key,)).fetchone()
            if existing and existing['payload_hash'] != token:
                raise ValueError('Chave idempotente já usada com outro conteúdo.')
            if existing:
                pid = existing['processo_id']
            else:
                row = con.execute('''INSERT INTO processos_seletivos
                    (empresa,cargo_vaga,area,plataforma,status,etapa_atual) VALUES(?,?,?,?,?,?)''',
                    (empresa,cargo,area,plataforma,status_value,'A confirmar'))
                pid = row.lastrowid
                con.execute('INSERT INTO idempotency_keys(chave,payload_hash,processo_id) VALUES(?,?,?)', (key,token,pid))
            relative = f'06_SALA_DE_GUERRA_DAS_VAGAS/PROCESSOS_ATIVOS/{pid:05d}-{slug(empresa)}-{slug(cargo)}'
            folder = confined(root, relative)
            con.execute('INSERT OR IGNORE INTO processo_meta(processo_id,pasta) VALUES(?,?)', (pid,relative))
            folder.mkdir(parents=True, exist_ok=True)
            documents = {
                'FICHA_DA_VAGA.md': f'# {empresa} — {cargo}\n\nID SQLite: {pid}\n\nÁrea: {area}\nPlataforma: {plataforma}\n\nStatus e prazos: consultar SQLite; esta ficha não é uma segunda fonte de status.\n\n## Requisitos\nA confirmar na descrição oficial.\n\n## Fontes\nA registrar.\n',
                'ESTRATEGIA_DE_ENTREVISTA.md': '# Estratégia de entrevista\n\n## Requisitos versus evidências\nRegistrar apenas experiências confirmadas.\n\n## Perguntas para a empresa\nA preparar após ler a vaga.\n\n## Case antes do case\nSeparar hipótese, dados sintéticos e resultado observado.\n',
                'LOG_DE_STATUS.md': f'# Histórico do processo {pid}\n\nO histórico canônico está em audit_log no SQLite.\nEste arquivo recebe notas qualitativas, nunca substitui o estado atual do banco.\n',
            }
            for name, content in documents.items():
                path = folder / name
                if not path.exists():
                    atomic_write(path, content)
                    created.append(path)
            if not existing:
                con.execute('''INSERT INTO audit_log(entidade,registro_id,evento,depois_json,fonte,criado_em)
                            VALUES(?,?,?,?,?,?)''', ('processos_seletivos',pid,'criado',dumps(payload),'CLI add-vaga',datetime.now(timezone.utc).isoformat()))
            con.commit()
            return pid, folder
        except BaseException:
            con.rollback()
            for path in created: path.unlink(missing_ok=True)
            raise
        finally:
            con.close()


def read_text(path):
    path = Path(path)
    if path.suffix.lower() == '.pdf':
        try:
            from pypdf import PdfReader
        except ImportError as exc:
            raise RuntimeError('Para CV PDF, instale: python -m pip install pypdf') from exc
        text = '\n'.join(page.extract_text() or '' for page in PdfReader(path).pages)
        if not text.strip(): raise ValueError('PDF sem camada textual. Faça OCR antes do ATS.')
        return text
    return path.read_text(encoding='utf-8-sig')


def tokens(value):
    text = normalized(value)
    text = re.sub(r'\bpower\s*bi\b', 'powerbi', text)
    text = re.sub(r'\bmachine\s+learning\b', 'machinelearning', text)
    return [w for w in re.findall(r'[a-z0-9]+(?:[+#]+)?', text) if len(w)>1 and w not in STOP and not w.isdigit()]


def ats_score(vaga, cv):
    job, resume = Counter(tokens(read_text(vaga))), Counter(tokens(read_text(cv)))
    if not job or not resume: raise ValueError('Vaga e CV precisam conter texto útil.')
    vocab = set(job) | set(resume)
    weights = {w: math.log(3/(1+int(w in job)+int(w in resume)))+1 for w in vocab}
    a = {w: (1+math.log(job[w]))*weights[w] if job[w] else 0 for w in vocab}
    b = {w: (1+math.log(resume[w]))*weights[w] if resume[w] else 0 for w in vocab}
    cosine = sum(a[w]*b[w] for w in vocab) / math.sqrt(sum(v*v for v in a.values())*sum(v*v for v in b.values()))
    coverage = sum(job[w] for w in job if resume[w]) / sum(job.values())
    missing = sorted((w for w in job if not resume[w]), key=lambda w:(-job[w],w))
    return {'score': round(100*(0.6*cosine+0.4*coverage),2), 'similaridade_tfidf': round(cosine*100,2),
            'cobertura_keywords': round(coverage*100,2), 'palavras_ausentes': missing,
            'palavras_presentes': sorted(set(job)&set(resume)),
            'metodo': 'TF-IDF cosseno 60% + cobertura lexical ponderada 40%; corpus local de dois documentos.',
            'limite': 'Heurística lexical, não mede semântica profunda, elegibilidade nem chance de aprovação. Não inserir competências não comprovadas.'}


def markdown_html(text):
    parts, code = [], False
    for line in text.splitlines():
        if line.startswith('```'):
            parts.append('</code></pre>' if code else '<pre><code>')
            code = not code
            continue
        escaped = html.escape(line)
        if code: parts.append(escaped + '\n'); continue
        match = re.match(r'^(#{1,6})\s+(.*)$', line)
        if match:
            n = len(match[1]); parts.append(f'<h{n}>{html.escape(match[2])}</h{n}>')
        elif line.startswith(('- ', '* ')): parts.append('<p>• ' + html.escape(line[2:]) + '</p>')
        elif line.strip(): parts.append('<p>' + escaped + '</p>')
    if code: parts.append('</code></pre>')
    return '<!doctype html><html lang="pt-BR"><meta charset="utf-8"><title>Dossiê</title><style>@page{size:A4;margin:18mm}body{font:11pt Arial;line-height:1.5;color:#172033}h1,h2,h3{break-after:avoid}pre{white-space:pre-wrap}p{overflow-wrap:anywhere}</style><body>' + '\n'.join(parts) + '</body></html>'


def find_browser(explicit=None):
    if explicit:
        path = Path(explicit)
        if not path.is_file(): raise ValueError('Executável do navegador inexistente.')
        return str(path.resolve())
    for name in ('msedge','chrome','google-chrome','chromium','chromium-browser'):
        found = shutil.which(name)
        if found: return found
    for env in ('PROGRAMFILES','PROGRAMFILES(X86)','LOCALAPPDATA'):
        base = os.environ.get(env)
        if not base: continue
        for relative in ('Microsoft/Edge/Application/msedge.exe','Google/Chrome/Application/chrome.exe'):
            path = Path(base) / relative
            if path.is_file(): return str(path)
    mac = Path('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome')
    if mac.exists(): return str(mac)
    raise RuntimeError('Chrome/Edge não localizado; informe --browser <executável>.')


def build_dossie(root, empresa, source=None, browser=None):
    root = Path(root).resolve()
    company = slug(empresa)
    if source:
        candidates = [confined(root, source)]
    else:
        war = root / '06_SALA_DE_GUERRA_DAS_VAGAS' / 'PROCESSOS_ATIVOS'
        candidates = sorted(p for p in war.rglob('*') if p.is_file() and p.suffix.lower() in ('.html','.md')
                            and p.stem.upper().startswith('DOSSIE_') and company in slug(str(p.relative_to(war))))
    if len(candidates) != 1:
        raise ValueError(f'Encontrados {len(candidates)} dossiês. Escolha --source relativo à raiz: ' + ', '.join(str(p.relative_to(root)) for p in candidates))
    src = candidates[0]
    confined(root, src.relative_to(root))
    if src.suffix.lower() not in ('.md','.html'): raise ValueError('Dossiê deve ser HTML ou Markdown.')
    if PROHIBITED.search(src.read_text(encoding='utf-8-sig')): raise ValueError('Dossiê contém alegação proibida; revisão necessária.')
    executable = find_browser(browser)
    output = src.with_suffix('.pdf')
    # Dedicated browser profile avoids taking over the user's Chrome session.
    with tempfile.TemporaryDirectory(prefix='career-pdf-') as temp:
        temp = Path(temp)
        printable = src
        if src.suffix.lower() == '.md':
            printable = temp / 'document.html'
            printable.write_text(markdown_html(src.read_text(encoding='utf-8-sig')),encoding='utf-8')
        pdf = temp / 'document.pdf'
        result = subprocess.run([executable,'--headless','--disable-gpu','--no-pdf-header-footer',
            '--no-first-run', '--allow-file-access-from-files', f'--user-data-dir={temp / "profile"}',
            '--timeout=15000', f'--print-to-pdf={pdf}', printable.as_uri()],
            capture_output=True, timeout=50, check=False)
        if result.returncode or not pdf.exists() or not pdf.read_bytes().startswith(b'%PDF-'):
            raise RuntimeError(f'Navegador não gerou PDF válido (código {result.returncode}, {executable}). '
                               'Tente --browser com outro Chrome/Edge instalado; mantenha o sandbox do navegador. '
                               + result.stderr.decode('utf-8',errors='replace')[-1000:])
        atomic_write(output, pdf.read_bytes())
    return output


def main():
    for stream in (sys.stdout,sys.stderr):
        if hasattr(stream,'reconfigure'): stream.reconfigure(encoding='utf-8')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',type=Path,default=DEFAULT_ROOT)
    parser.add_argument('--db',type=Path)
    parser.add_argument('--repo',type=Path,default=DEFAULT_REPO)
    subs = parser.add_subparsers(dest='command',required=True)
    subs.add_parser('status'); subs.add_parser('sync')
    review = subs.add_parser('review-record',help='Registrar decisão factual explícita da titular, vinculada ao hash atual.')
    review.add_argument('--table',choices=tuple(REVIEW_QUERIES),required=True)
    review.add_argument('--id',type=int,required=True)
    review.add_argument('--decision',choices=('pendente','rejeitado','aprovado'),required=True)
    review.add_argument('--evidence',required=True)
    add = subs.add_parser('add-vaga')
    for field in ('empresa','cargo','area'): add.add_argument('--'+field,required=True)
    add.add_argument('--plataforma',default='A confirmar'); add.add_argument('--status',default='Mapeada')
    add.add_argument('--key',help='Chave idempotente; outra chave permite uma nova candidatura para a mesma vaga.')
    ats = subs.add_parser('ats-score'); ats.add_argument('--vaga',type=Path,required=True); ats.add_argument('--cv',type=Path,required=True)
    dossie = subs.add_parser('build-dossie'); dossie.add_argument('--empresa',required=True)
    dossie.add_argument('--source',help='Caminho relativo à raiz para resolver ambiguidade.'); dossie.add_argument('--browser')
    args = parser.parse_args()
    db = args.db or args.root / '00_CENTRAL_DE_COMANDO' / 'melissa_career_os.db'
    try:
        if args.command == 'status': status(db)
        elif args.command == 'sync': sync(args.root,db,args.repo)
        elif args.command == 'add-vaga':
            pid,folder = add_vaga(args.root,db,args.empresa,args.cargo,args.area,args.plataforma,args.status,args.key)
            print(f'Processo {pid}: {folder}. Execute sync para atualizar as saídas.')
        elif args.command == 'ats-score': print(dumps(ats_score(args.vaga,args.cv)))
        elif args.command == 'build-dossie': print(build_dossie(args.root,args.empresa,args.source,args.browser))
        elif args.command == 'review-record':
            review_record(db,args.table,args.id,args.decision,args.evidence)
            print('Decisão registrada; texto original preservado. Execute sync.')
    except (ValueError,RuntimeError,OSError,sqlite3.Error,subprocess.TimeoutExpired) as exc:
        print(f'ERRO: {exc}',file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

`````


## Arquivo: migrate_v2.py

`````python
"""Non-destructive SQLite migration. Python 3.12+, standard library."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sqlite3
import unicodedata
from datetime import datetime, timezone
from pathlib import Path


def normalized(value):
    return ''.join(c for c in unicodedata.normalize('NFKD', str(value or ''))
                   if not unicodedata.combining(c)).casefold().strip()


def category(status):
    s = normalized(status)
    if any(x in s for x in ('exemplo', 'simula')):
        return 'exemplo'
    if any(x in s for x in ('encerrad', 'reprovad', 'concluid', 'desist', 'cancelad', 'nao aprovad')):
        return 'encerrado'
    if any(x in s for x in ('estagio ativo', 'contratad', 'admitid')):
        return 'contratado'
    return 'ativo'


def connect(path, readonly=False):
    path = Path(path).resolve()
    if readonly:
        con = sqlite3.connect(path.as_uri() + '?mode=ro', uri=True, timeout=30)
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        con = sqlite3.connect(path, timeout=30)
    con.row_factory = sqlite3.Row
    con.execute('PRAGMA foreign_keys = ON')
    con.execute('PRAGMA busy_timeout = 30000')
    return con


def digest(row):
    return hashlib.sha256(json.dumps(dict(row), ensure_ascii=False, sort_keys=True,
                                    separators=(',', ':')).encode('utf-8')).hexdigest()


def backup(path):
    path = Path(path).resolve()
    if not path.exists():
        return None
    folder = path.parent / 'backups'
    folder.mkdir(exist_ok=True)
    out = folder / (path.stem + '-' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ') + '.sqlite3')
    src = connect(path, readonly=True)
    dst = sqlite3.connect(out)
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()
    return out


DDL = [
    '''CREATE TABLE IF NOT EXISTS processos_seletivos (
       id INTEGER PRIMARY KEY AUTOINCREMENT, empresa TEXT NOT NULL,
       cargo_vaga TEXT NOT NULL, area TEXT NOT NULL, plataforma TEXT NOT NULL,
       link_vaga TEXT, status TEXT NOT NULL, data_candidatura TEXT,
       etapa_atual TEXT, proximo_prazo TEXT, curriculo_usado TEXT,
       anotacoes_estrategicas TEXT)''',
    '''CREATE TABLE IF NOT EXISTS autopsias_reprovacoes (
       id INTEGER PRIMARY KEY AUTOINCREMENT, processo_id INTEGER REFERENCES processos_seletivos(id),
       empresa TEXT NOT NULL, etapa_reprovacao TEXT NOT NULL, motivo_percebido TEXT NOT NULL,
       feedback_oficial TEXT, pontos_fortes_demonstrados TEXT, lacunas_reveladas TEXT NOT NULL,
       acao_corretiva_adotada TEXT NOT NULL, data_registro TEXT NOT NULL)''',
    '''CREATE TABLE IF NOT EXISTS schema_migrations (
       version TEXT PRIMARY KEY, applied_at TEXT NOT NULL)''',
    '''CREATE TABLE IF NOT EXISTS processo_meta (
       processo_id INTEGER PRIMARY KEY REFERENCES processos_seletivos(id),
       pasta TEXT UNIQUE, categoria_override TEXT CHECK(categoria_override IN
       ('ativo','encerrado','exemplo','contratado')), dossie_usado TEXT,
       inicio_evento TEXT, fim_evento TEXT,
       CHECK(fim_evento IS NULL OR inicio_evento IS NOT NULL))''',
    '''CREATE TABLE IF NOT EXISTS cases_antes_do_case (
       id INTEGER PRIMARY KEY, processo_id INTEGER NOT NULL REFERENCES processos_seletivos(id),
       titulo TEXT NOT NULL CHECK(length(trim(titulo))>0), problema TEXT NOT NULL,
       hipotese TEXT NOT NULL, fontes_json TEXT NOT NULL DEFAULT '[]' CHECK(json_valid(fontes_json)),
       artefato_path TEXT, resultado_observado TEXT, resultado_esperado TEXT,
       natureza_dados TEXT NOT NULL DEFAULT 'sinteticos'
         CHECK(natureza_dados IN ('sinteticos','publicos','anonimizados')),
       status TEXT NOT NULL DEFAULT 'rascunho' CHECK(status IN ('rascunho','revisao','aprovado')),
       UNIQUE(processo_id,titulo))''',
    '''CREATE TABLE IF NOT EXISTS checklists_etapa (
       id INTEGER PRIMARY KEY, processo_id INTEGER NOT NULL REFERENCES processos_seletivos(id),
       etapa TEXT NOT NULL, item TEXT NOT NULL CHECK(length(trim(item))>0),
       concluido INTEGER NOT NULL DEFAULT 0 CHECK(concluido IN (0,1)), prazo TEXT,
       evidencia TEXT, UNIQUE(processo_id,etapa,item))''',
    '''CREATE TABLE IF NOT EXISTS autopsia_slots (
       processo_id INTEGER PRIMARY KEY REFERENCES processos_seletivos(id),
       status TEXT NOT NULL DEFAULT 'pendente' CHECK(status IN ('pendente','em_revisao','concluida')),
       autopsia_id INTEGER REFERENCES autopsias_reprovacoes(id),
       CHECK(status != 'concluida' OR autopsia_id IS NOT NULL))''',
    '''CREATE TABLE IF NOT EXISTS audit_log (
       id INTEGER PRIMARY KEY, entidade TEXT NOT NULL, registro_id INTEGER,
       evento TEXT NOT NULL, antes_json TEXT, depois_json TEXT, fonte TEXT NOT NULL,
       criado_em TEXT NOT NULL)''',
    '''CREATE TABLE IF NOT EXISTS revisoes_factuais (
       entidade TEXT NOT NULL, registro_id INTEGER NOT NULL, source_hash TEXT NOT NULL,
       decisao TEXT NOT NULL DEFAULT 'pendente' CHECK(decisao IN ('pendente','aprovado','rejeitado')),
       motivo TEXT NOT NULL, evidencia TEXT, PRIMARY KEY(entidade,registro_id))''',
    '''CREATE TABLE IF NOT EXISTS idempotency_keys (
       chave TEXT PRIMARY KEY, payload_hash TEXT NOT NULL,
       processo_id INTEGER NOT NULL REFERENCES processos_seletivos(id))''',
    'CREATE INDEX IF NOT EXISTS idx_processos_status ON processos_seletivos(status)',
    'CREATE INDEX IF NOT EXISTS idx_processos_prazo ON processos_seletivos(proximo_prazo)',
    'CREATE INDEX IF NOT EXISTS idx_processos_empresa_cargo ON processos_seletivos(empresa,cargo_vaga)',
    'CREATE INDEX IF NOT EXISTS idx_autopsias_processo ON autopsias_reprovacoes(processo_id)',
    'CREATE INDEX IF NOT EXISTS idx_checklists_prazo ON checklists_etapa(concluido,prazo)',
    '''CREATE TRIGGER IF NOT EXISTS valid_processo_insert BEFORE INSERT ON processos_seletivos
       WHEN length(trim(NEW.empresa))=0 OR length(trim(NEW.cargo_vaga))=0 OR length(trim(NEW.status))=0
       BEGIN SELECT RAISE(ABORT,'empresa, cargo e status obrigatorios'); END''',
    '''CREATE TRIGGER IF NOT EXISTS valid_processo_update BEFORE UPDATE ON processos_seletivos
       WHEN length(trim(NEW.empresa))=0 OR length(trim(NEW.cargo_vaga))=0 OR length(trim(NEW.status))=0
       BEGIN SELECT RAISE(ABORT,'empresa, cargo e status obrigatorios'); END''',
    '''CREATE TRIGGER IF NOT EXISTS immutable_audit_update BEFORE UPDATE ON audit_log
       BEGIN SELECT RAISE(ABORT,'audit_log imutavel'); END''',
    '''CREATE TRIGGER IF NOT EXISTS immutable_audit_delete BEFORE DELETE ON audit_log
       BEGIN SELECT RAISE(ABORT,'audit_log imutavel'); END''',
    '''CREATE TRIGGER IF NOT EXISTS history_status AFTER UPDATE OF status,etapa_atual,proximo_prazo
       ON processos_seletivos WHEN OLD.status IS NOT NEW.status OR OLD.etapa_atual IS NOT NEW.etapa_atual
       OR OLD.proximo_prazo IS NOT NEW.proximo_prazo
       BEGIN INSERT INTO audit_log(entidade,registro_id,evento,antes_json,depois_json,fonte,criado_em)
       VALUES('processos_seletivos',NEW.id,'status',
       json_object('status',OLD.status,'etapa',OLD.etapa_atual,'prazo',OLD.proximo_prazo),
       json_object('status',NEW.status,'etapa',NEW.etapa_atual,'prazo',NEW.proximo_prazo),
       'SQLite trigger',strftime('%Y-%m-%dT%H:%M:%SZ','now')); END''',
    '''CREATE TRIGGER IF NOT EXISTS history_autopsia_insert AFTER INSERT ON autopsias_reprovacoes
       BEGIN INSERT INTO audit_log(entidade,registro_id,evento,depois_json,fonte,criado_em)
       VALUES('autopsias_reprovacoes',NEW.id,'criada',
       json_object('processo_id',NEW.processo_id,'empresa',NEW.empresa,'etapa',NEW.etapa_reprovacao,
       'motivo',NEW.motivo_percebido,'feedback',NEW.feedback_oficial,'pontos_fortes',NEW.pontos_fortes_demonstrados,
       'lacunas',NEW.lacunas_reveladas,'acao',NEW.acao_corretiva_adotada,'data',NEW.data_registro),
       'SQLite trigger',strftime('%Y-%m-%dT%H:%M:%SZ','now')); END''',
    '''CREATE TRIGGER IF NOT EXISTS history_autopsia_update AFTER UPDATE ON autopsias_reprovacoes
       BEGIN INSERT INTO audit_log(entidade,registro_id,evento,antes_json,depois_json,fonte,criado_em)
       VALUES('autopsias_reprovacoes',NEW.id,'revisada',
       json_object('processo_id',OLD.processo_id,'empresa',OLD.empresa,'etapa',OLD.etapa_reprovacao,
       'motivo',OLD.motivo_percebido,'feedback',OLD.feedback_oficial,'pontos_fortes',OLD.pontos_fortes_demonstrados,
       'lacunas',OLD.lacunas_reveladas,'acao',OLD.acao_corretiva_adotada,'data',OLD.data_registro),
       json_object('processo_id',NEW.processo_id,'empresa',NEW.empresa,'etapa',NEW.etapa_reprovacao,
       'motivo',NEW.motivo_percebido,'feedback',NEW.feedback_oficial,'pontos_fortes',NEW.pontos_fortes_demonstrados,
       'lacunas',NEW.lacunas_reveladas,'acao',NEW.acao_corretiva_adotada,'data',NEW.data_registro),
       'SQLite trigger',strftime('%Y-%m-%dT%H:%M:%SZ','now')); END''',
    '''CREATE TRIGGER IF NOT EXISTS preserve_autopsia_delete BEFORE DELETE ON autopsias_reprovacoes
       BEGIN SELECT RAISE(ABORT,'Preservar historico de autopsias; registre uma revisao'); END''',
    '''CREATE TRIGGER IF NOT EXISTS validate_autopsia_slot_insert BEFORE INSERT ON autopsia_slots
       WHEN NEW.autopsia_id IS NOT NULL AND NOT EXISTS
       (SELECT 1 FROM autopsias_reprovacoes WHERE id=NEW.autopsia_id AND processo_id=NEW.processo_id)
       BEGIN SELECT RAISE(ABORT,'Autopsia pertence a outro processo'); END''',
    '''CREATE TRIGGER IF NOT EXISTS validate_autopsia_slot_update BEFORE UPDATE ON autopsia_slots
       WHEN NEW.autopsia_id IS NOT NULL AND NOT EXISTS
       (SELECT 1 FROM autopsias_reprovacoes WHERE id=NEW.autopsia_id AND processo_id=NEW.processo_id)
       BEGIN SELECT RAISE(ABORT,'Autopsia pertence a outro processo'); END''',
]

# SQL identifiers are fixed code, never user input. SQLite cannot bind identifiers with ?.
REVIEW_QUERIES = {
    'perfil': 'SELECT * FROM perfil ORDER BY id',
    'experiencias': 'SELECT * FROM experiencias ORDER BY id',
    'historias_star': 'SELECT * FROM historias_star ORDER BY id',
    'projetos': 'SELECT * FROM projetos ORDER BY id',
    'competencias': 'SELECT * FROM competencias ORDER BY id',
    'radar_areas': 'SELECT * FROM radar_areas ORDER BY id',
    'empresas_alvo': 'SELECT * FROM empresas_alvo ORDER BY id',
}


def refresh_slots(con):
    for p in con.execute('SELECT id,status FROM processos_seletivos').fetchall():
        if category(p['status']) != 'encerrado':
            continue
        a = con.execute('SELECT id FROM autopsias_reprovacoes WHERE processo_id=? ORDER BY id DESC LIMIT 1',
                        (p['id'],)).fetchone()
        con.execute('''INSERT INTO autopsia_slots(processo_id,status,autopsia_id) VALUES(?,?,?)
                    ON CONFLICT(processo_id) DO UPDATE SET autopsia_id=excluded.autopsia_id,
                    status=CASE WHEN excluded.autopsia_id IS NOT NULL AND autopsia_slots.status=?
                    THEN ? ELSE autopsia_slots.status END''',
                    (p['id'], 'em_revisao' if a else 'pendente', a['id'] if a else None,
                     'pendente', 'em_revisao'))


def migrate(path, requested_corrections=True, make_backup=True):
    path = Path(path)
    saved = backup(path) if make_backup else None
    con = connect(path)
    try:
        con.execute('BEGIN IMMEDIATE')
        for statement in DDL:
            con.execute(statement)
        now = datetime.now(timezone.utc).isoformat()
        con.execute('INSERT OR IGNORE INTO schema_migrations(version,applied_at) VALUES(?,?)', ('2.0', now))
        applied = con.execute('SELECT version FROM schema_migrations WHERE version=?', ('2.0-requested-data',)).fetchone()
        if requested_corrections and not applied:
            matches = [dict(r) for r in con.execute('SELECT * FROM processos_seletivos')
                       if normalized(r['empresa']) == 'mundo das permutas' and 'estagio' in normalized(r['cargo_vaga'])]
            if len(matches) > 1:
                raise ValueError('Mais de um estagio Mundo das Permutas: identificar o processo antes de migrar.')
            for p in matches:
                con.execute('UPDATE processos_seletivos SET status=?,etapa_atual=?,proximo_prazo=? WHERE id=?',
                            ('Estágio ativo', 'Contratada / estágio em andamento', None, p['id']))
            casa = [r for r in con.execute('SELECT empresa,cargo_vaga FROM processos_seletivos')
                    if normalized(r['empresa']) == 'casa dos ventos'
                    and 'estagio' in normalized(r['cargo_vaga']) and '2027' in r['cargo_vaga']]
            if not casa:
                con.execute('''INSERT INTO processos_seletivos(empresa,cargo_vaga,area,plataforma,status,etapa_atual,
                            anotacoes_estrategicas) VALUES(?,?,?,?,?,?,?)''',
                            ('Casa dos Ventos', 'Estágio 2027', 'A confirmar', 'A confirmar', 'Mapeada',
                             'Confirmar inscrição e etapa', 'Registro solicitado pela titular; inscrição não presumida.'))
            con.execute('INSERT INTO schema_migrations(version,applied_at) VALUES(?,?)', ('2.0-requested-data', now))
        tables = {r[0] for r in con.execute('SELECT name FROM sqlite_master WHERE type=?', ('table',))}
        for table, query in REVIEW_QUERIES.items():
            if table not in tables:
                continue
            for row in con.execute(query).fetchall():
                con.execute('''INSERT OR IGNORE INTO revisoes_factuais
                            (entidade,registro_id,source_hash,decisao,motivo) VALUES(?,?,?,?,?)''',
                            (table, row['id'], digest(row), 'pendente', 'Confirmar fatos e confidencialidade antes da divulgação.'))
        refresh_slots(con)
        errors = con.execute('PRAGMA foreign_key_check').fetchall()
        if errors or con.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
            raise ValueError('Integridade inválida. Migração revertida; revisar referências órfãs.')
        con.commit()
    except BaseException:
        con.rollback()
        raise
    finally:
        con.close()
    return saved


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--db', type=Path, required=True)
    parser.add_argument('--schema-only', action='store_true', help='Não executar as duas correções de cadastro solicitadas.')
    args = parser.parse_args()
    saved = migrate(args.db, not args.schema_only)
    print(f'Migração concluída. Backup: {saved or "banco novo"}')


if __name__ == '__main__':
    main()

`````


## Arquivo: legacy_wrappers/central_career_os.py

`````python
"""Install as MELISSA_CAREER_OS/00_CENTRAL_DE_COMANDO/career_os.py after backup."""
import subprocess
import sys
from pathlib import Path

if __name__ == '__main__':
    root = Path(__file__).resolve().parents[1]
    cli = root.parent / 'melissa-career-os-repo' / 'career_v2' / 'career_os.py'
    arguments = sys.argv[1:] or ['status']
    if arguments[0] == 'build':
        arguments[0] = 'sync'
    raise SystemExit(subprocess.run([sys.executable, str(cli), '--root', str(root), *arguments], check=False).returncode)

`````


## Arquivo: legacy_wrappers/update_dashboard_data.py

`````python
"""Install in 00_CENTRAL_DE_COMANDO/EXECUTION after backing up the original."""
import subprocess
import sys
from pathlib import Path

if __name__ == '__main__':
    root = Path(__file__).resolve().parents[2]
    cli = root.parent / 'melissa-career-os-repo' / 'career_v2' / 'career_os.py'
    raise SystemExit(subprocess.run([sys.executable, str(cli), '--root', str(root), 'sync'], check=False).returncode)

`````


## Arquivo: legacy_wrappers/export_notion_csv.py

`````python
"""Install in 00_CENTRAL_DE_COMANDO/EXECUTION; one shared sync pipeline."""
import subprocess
import sys
from pathlib import Path

if __name__ == '__main__':
    root = Path(__file__).resolve().parents[2]
    cli = root.parent / 'melissa-career-os-repo' / 'career_v2' / 'career_os.py'
    raise SystemExit(subprocess.run([sys.executable, str(cli), '--root', str(root), 'sync'], check=False).returncode)

`````


## Arquivo: legacy_wrappers/build_dossie_pdf.py

`````python
"""Install in EXECUTION; usage: python build_dossie_pdf.py --empresa empresa."""
import subprocess
import sys
from pathlib import Path

if __name__ == '__main__':
    root = Path(__file__).resolve().parents[2]
    cli = root.parent / 'melissa-career-os-repo' / 'career_v2' / 'career_os.py'
    raise SystemExit(subprocess.run([sys.executable, str(cli), '--root', str(root),
                                    'build-dossie', *sys.argv[1:]], check=False).returncode)

`````


## Arquivo: requirements-optional.txt

`````text
# Only required for ATS input in PDF. Core + tests use Python 3.12 standard library.
pypdf>=5,<7

`````
