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
