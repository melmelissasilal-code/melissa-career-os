"""Apply user-confirmed facts with optimistic checks, backup and an audit trail.

This does not authorize publication or run sync. Patch files remain private.
"""
import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from migrate_v2 import connect, digest, migrate

FIELDS = {
    'historias_star': {'titulo','competencia_principal','competencias_secundarias','situacao','tarefa','acao','resultado'},
    'projetos': {'titulo','descricao','desafio','solucao','resultados_impacto','ferramentas_utilizadas'},
    'experiencias': {'resumo_atividades','competencias_chave','impacto_quantitativo'},
}


def apply_revision(db, patch):
    if not patch.get('revision_id') or not patch.get('evidence') or not patch.get('changes'):
        raise ValueError('Revision ID, evidence and changes are required.')
    seen = set()
    for change in patch['changes']:
        table = change['table']
        key = (table, change['id'])
        if table not in FIELDS or not set(change['fields']).issubset(FIELDS[table]) or key in seen:
            raise ValueError('Invalid or duplicated entity/field in patch.')
        if not isinstance(change['id'],int) or not change.get('expected_hash'):
            raise ValueError('Integer ID and expected_hash are required.')
        if any(not isinstance(v,str) for v in change['fields'].values()):
            raise ValueError('Narrative values must be strings.')
        seen.add(key)
    # Schema-only preserves application statuses and introduces the audit/review infrastructure.
    saved = migrate(db, requested_corrections=False)
    con = connect(db)
    try:
        con.execute('BEGIN IMMEDIATE')
        con.execute('''CREATE TABLE IF NOT EXISTS factual_revision_batches(
            revision_id TEXT PRIMARY KEY,payload_hash TEXT NOT NULL,applied_at TEXT NOT NULL)''')
        existing = con.execute('SELECT payload_hash FROM factual_revision_batches WHERE revision_id=?',
                               (patch['revision_id'],)).fetchone()
        if existing:
            if existing[0] != digest(patch): raise ValueError('Revision ID reused with different payload.')
            con.rollback()
            return {'changed':0,'backup':str(saved),'already_applied':True}
        originals = []
        for change in patch['changes']:
            # Identifiers are exclusively from the fixed allowlist above; all values are bound.
            row = con.execute('SELECT * FROM '+change['table']+' WHERE id=?',(change['id'],)).fetchone()
            if row is None or digest(row) != change['expected_hash']:
                raise ValueError('Source changed since review; re-read before applying.')
            originals.append(dict(row))
        now = datetime.now(timezone.utc).isoformat()
        for change, before in zip(patch['changes'], originals):
            table, fields = change['table'], change['fields']
            if fields:
                setters = ','.join(field+'=?' for field in fields)
                con.execute('UPDATE '+table+' SET '+setters+' WHERE id=?',(*fields.values(),change['id']))
            after = dict(con.execute('SELECT * FROM '+table+' WHERE id=?',(change['id'],)).fetchone())
            con.execute('''INSERT INTO audit_log(entidade,registro_id,evento,antes_json,depois_json,fonte,criado_em)
                VALUES(?,?,?,?,?,?,?)''',(table,change['id'],'confirmacao_factual',
                json.dumps(before,ensure_ascii=False),json.dumps(after,ensure_ascii=False),patch['evidence'],now))
            con.execute('''INSERT INTO revisoes_factuais(entidade,registro_id,source_hash,decisao,motivo,evidencia)
                VALUES(?,?,?,?,?,?) ON CONFLICT(entidade,registro_id) DO UPDATE SET
                source_hash=excluded.source_hash,decisao=excluded.decisao,motivo=excluded.motivo,evidencia=excluded.evidencia''',
                (table,change['id'],digest(after),'pendente',
                 'Confirmação factual registrada; detalhes pendentes e divulgação devem ser revisados separadamente.',
                 patch['evidence']+' | '+change.get('note','')))
        con.execute('INSERT INTO factual_revision_batches VALUES(?,?,?)',(patch['revision_id'],digest(patch),now))
        if con.execute('PRAGMA foreign_key_check').fetchall(): raise ValueError('Foreign key violation.')
        con.commit()
        return {'changed':len(originals),'backup':str(saved),'already_applied':False}
    except BaseException:
        con.rollback()
        raise
    finally:
        con.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--db',type=Path,required=True)
    parser.add_argument('--patch',type=Path,required=True)
    args = parser.parse_args()
    print(json.dumps(apply_revision(args.db,json.loads(args.patch.read_text(encoding='utf-8'))),ensure_ascii=False))
