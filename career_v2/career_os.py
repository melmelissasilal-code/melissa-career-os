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

from migrate_v2 import REVIEW_QUERIES, backup, category, connect, digest, normalized

HERE = Path(__file__).resolve().parent
DEFAULT_REPO = HERE.parent
DEFAULT_ROOT = DEFAULT_REPO.parent / 'MELISSA_CAREER_OS'
COCKPIT_REL = Path('16_DASHBOARDS_E_NOTION') / 'COCKPIT_LOCAL'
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
                 urgente=active and ((hours is None and immediate) or (hours is not None and 0 <= hours <= 48)),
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


def status(db, only_active=False):
    snapshot = read_snapshot(db)
    rows = operational(snapshot)
    print('MELISSA CAREER OS 2.0 | horário de Brasília')
    print('Categorias:', dict(Counter(p['categoria'] for p in rows)))
    print('Cadastros:', {k: len(snapshot[k]) for k in REVIEW_QUERIES})
    for p in rows:
        if only_active and p['categoria'] not in ('ativo', 'contratado'):
            continue
        flags = []
        if p['prazo_vencido']: flags.append('PRAZO VENCIDO')
        if p['proximos_7_dias']: flags.append('PRÓXIMOS 7 DIAS')
        if p['urgente']: flags.append('URGENTE')
        if p['conflitos']: flags.append('CONFLITO DE AGENDA')
        if p['prazo_indefinido']: flags.append('DATA A CONFIRMAR')
        st_norm = normalized(p['status'])
        if (p['categoria'] == 'encerrado'
                and ('reprov' in st_norm or 'nao aprov' in st_norm)
                and p['autopsia_status'] != 'concluida'):
            flags.append('AUTÓPSIA ' + p['autopsia_status'])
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


def public_projection(private_data):
    """Sanitized public showcase projection without private applications, autopsies or internal projects."""
    projetos_publicos = [
        p for p in private_data.get('projetos', [])
        if 'interno' not in normalized(p.get('confidencialidade'))
        and 'confidencial' not in normalized(p.get('confidencialidade'))
    ]
    radar_publico = [
        {
            'area_nome': r.get('area_nome'),
            'fit_percentual': r.get('fit_percentual'),
            'nivel_afinidade': r.get('nivel_afinidade'),
            'principais_forcas': r.get('principais_forcas'),
        }
        for r in private_data.get('radar_areas', [])
    ]
    pub = {
        'perfil': private_data.get('perfil', {}),
        'experiencias': private_data.get('experiencias', []),
        'projetos': projetos_publicos,
        'historias_star': private_data.get('historias_star', []),
        'competencias': private_data.get('competencias', []),
        'radar_areas': radar_publico,
    }
    pub_hash = hashlib.sha256(dumps(pub).encode('utf-8')).hexdigest()
    pub['meta'] = {
        'schema_version': '2.0',
        'build_id': pub_hash,
        'timezone': 'America/Sao_Paulo',
        'visibilidade': 'publica',
        'fonte': 'SQLite + Markdown canônicos; revisão factual por hash',
    }
    return pub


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
        shutil.rmtree(stash, ignore_errors=True)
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
        pub_data = public_projection(data)
        pub_raw = dumps(pub_data)
        if PROHIBITED.search(pub_raw): raise ValueError('Alegação proibida detectada na publicação pública.')
        outputs = dict(assets)
        cockpit_dir = root / COCKPIT_REL
        outputs[cockpit_dir / 'data.json'] = raw.encode('utf-8')
        outputs[cockpit_dir / 'data.js'] = ('window.CAREER_DATA = ' + raw.rstrip() + ';\n').encode('utf-8')
        for relative in ('index.html', 'dashboard_vagas.html', 'assets/app.js', 'favicon.ico'):
            outputs[confined(cockpit_dir, relative)] = confined(HERE / 'frontend' / 'cockpit', relative).read_bytes()
        outputs[repo / 'data.json'] = pub_raw.encode('utf-8')
        outputs[repo / 'data.js'] = ('window.CAREER_DATA = ' + pub_raw.rstrip() + ';\n').encode('utf-8')
        for relative in ('index.html', 'portfolio.html', 'assets/portfolio.js', 'favicon.ico'):
            outputs[confined(repo, relative)] = confined(HERE / 'frontend' / 'public', relative).read_bytes()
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
        if json.loads(raw) != data or json.loads(pub_raw) != pub_data: raise RuntimeError('Divergência JSON.')
        if read_snapshot(db) != snapshot: raise RuntimeError('Banco mudou durante o build. Execute sync novamente.')
        hashes = {str(p.relative_to(repo)).replace('\\','/'): hashlib.sha256(b).hexdigest()
                  for p,b in outputs.items() if p.is_relative_to(repo)}
        outputs[repo / 'career-build-manifest.json'] = dumps({'build_id': pub_data['meta']['build_id'], 'files': hashes}).encode('utf-8')
        changed = commit_outputs(root, outputs)
    print(f'Sync validado: {len(data["processos_seletivos"])} processos; {changed} arquivos alterados; build {pub_data["meta"]["build_id"][:12]}.')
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
    backup(db)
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
    backup(db)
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


def update_vaga(root, db, pid, status_value=None, etapa=None, prazo=None):
    fields = {}
    if status_value is not None:
        if not status_value.strip(): raise ValueError('Status não pode ser vazio.')
        fields['status'] = status_value.strip()
    if etapa is not None:
        if not etapa.strip(): raise ValueError('Etapa não pode ser vazia.')
        fields['etapa_atual'] = etapa.strip()
    if prazo is not None:
        fields['proximo_prazo'] = prazo.strip() or None
    if not fields:
        raise ValueError('Informe ao menos um campo (--status, --etapa ou --prazo).')
    backup(db)
    with lock(root):
        con = connect(db)
        try:
            con.execute('BEGIN IMMEDIATE')
            require_v2(con)
            current = con.execute('SELECT * FROM processos_seletivos WHERE id=?', (pid,)).fetchone()
            if current is None:
                raise ValueError(f'Processo {pid} inexistente.')
            antes = {k: current[k] for k in fields}
            clauses = ', '.join(f'{k}=?' for k in fields)
            con.execute(f'UPDATE processos_seletivos SET {clauses} WHERE id=?', (*fields.values(), pid))
            con.execute('''INSERT INTO audit_log(entidade,registro_id,evento,antes_json,depois_json,fonte,criado_em)
                VALUES(?,?,?,?,?,?,?)''',
                ('processos_seletivos', pid, 'atualizado', dumps(antes), dumps(fields),
                 'CLI update-vaga', datetime.now(timezone.utc).isoformat()))
            con.commit()
            return pid, fields
        except BaseException:
            con.rollback()
            raise
        finally:
            con.close()


def close_vaga(root, db, pid, motivo):
    if not motivo or not motivo.strip():
        raise ValueError('Motivo do encerramento é obrigatório.')
    motivo = motivo.strip()
    backup(db)
    with lock(root):
        con = connect(db)
        try:
            con.execute('BEGIN IMMEDIATE')
            require_v2(con)
            current = con.execute('SELECT * FROM processos_seletivos WHERE id=?', (pid,)).fetchone()
            if current is None:
                raise ValueError(f'Processo {pid} inexistente.')
            antes = {'status': current['status'], 'etapa_atual': current['etapa_atual']}
            depois = {'status': 'Encerrado', 'etapa_atual': motivo}
            con.execute('UPDATE processos_seletivos SET status=?, etapa_atual=? WHERE id=?',
                        ('Encerrado', motivo, pid))
            con.execute('''INSERT INTO audit_log(entidade,registro_id,evento,antes_json,depois_json,fonte,criado_em)
                VALUES(?,?,?,?,?,?,?)''',
                ('processos_seletivos', pid, 'encerrado', dumps(antes), dumps(depois),
                 'CLI close-vaga', datetime.now(timezone.utc).isoformat()))
            con.commit()
            return pid
        except BaseException:
            con.rollback()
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
    status_p = subs.add_parser('status'); status_p.add_argument('--ativos',action='store_true')
    subs.add_parser('sync')
    subs.add_parser('backup-db',help='Gera snapshot seguro do SQLite em backups/.')
    review = subs.add_parser('review-record',help='Registrar decisão factual explícita da titular, vinculada ao hash atual.')
    review.add_argument('--table',choices=tuple(REVIEW_QUERIES),required=True)
    review.add_argument('--id',type=int,required=True)
    review.add_argument('--decision',choices=('pendente','rejeitado','aprovado'),required=True)
    review.add_argument('--evidence',required=True)
    add = subs.add_parser('add-vaga')
    for field in ('empresa','cargo','area'): add.add_argument('--'+field,required=True)
    add.add_argument('--plataforma',default='A confirmar'); add.add_argument('--status',default='Mapeada')
    add.add_argument('--key',help='Chave idempotente; outra chave permite uma nova candidatura para a mesma vaga.')
    upd = subs.add_parser('update-vaga',help='Atualiza status, etapa ou prazo de uma vaga existente.')
    upd.add_argument('--id',type=int,required=True)
    upd.add_argument('--status',dest='status_value')
    upd.add_argument('--etapa')
    upd.add_argument('--prazo')
    cls = subs.add_parser('close-vaga',help='Encerra vaga registrando o motivo na etapa e no audit_log.')
    cls.add_argument('--id',type=int,required=True)
    cls.add_argument('--motivo',required=True)
    ats = subs.add_parser('ats-score'); ats.add_argument('--vaga',type=Path,required=True); ats.add_argument('--cv',type=Path,required=True)
    dossie = subs.add_parser('build-dossie'); dossie.add_argument('--empresa',required=True)
    dossie.add_argument('--source',help='Caminho relativo à raiz para resolver ambiguidade.'); dossie.add_argument('--browser')
    args = parser.parse_args()
    db = args.db or args.root / '00_CENTRAL_DE_COMANDO' / 'melissa_career_os.db'
    try:
        if args.command == 'status': status(db, only_active=args.ativos)
        elif args.command == 'sync': sync(args.root,db,args.repo)
        elif args.command == 'backup-db':
            out = backup(db)
            if not out: raise ValueError(f'Banco inexistente: {db}')
            print(out)
        elif args.command == 'add-vaga':
            pid,folder = add_vaga(args.root,db,args.empresa,args.cargo,args.area,args.plataforma,args.status,args.key)
            print(f'Processo {pid}: {folder}. Execute sync para atualizar as saídas.')
        elif args.command == 'update-vaga':
            pid, fields = update_vaga(args.root,db,args.id,args.status_value,args.etapa,args.prazo)
            print(f'Processo {pid} atualizado: {list(fields)}. Execute sync para atualizar as saídas.')
        elif args.command == 'close-vaga':
            pid = close_vaga(args.root,db,args.id,args.motivo)
            print(f'Processo {pid} encerrado. Execute sync para atualizar as saídas.')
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
