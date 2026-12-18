from __future__ import annotations

import csv
import io
import json
import sqlite3
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import career_os as career
from migrate_v2 import connect, digest, migrate


class CareerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='career-tests-')
        self.base = Path(self.temp.name).resolve()
        self.root = self.base / 'source with spaces'
        self.repo = self.base / 'destination'
        self.db = self.root / '00_CENTRAL_DE_COMANDO' / 'melissa_career_os.db'
        migrate(self.db, requested_corrections=False)

    def tearDown(self):
        self.temp.cleanup()

    def insert(self, empresa='Empresa teste', cargo='Estágio', status='Em Andamento', prazo=None):
        con = connect(self.db)
        try:
            with con:
                row = con.execute('''INSERT INTO processos_seletivos
                    (empresa,cargo_vaga,area,plataforma,status,proximo_prazo) VALUES(?,?,?,?,?,?)''',
                    (empresa,cargo,'Dados','Portal',status,prazo))
                return row.lastrowid
        finally:
            con.close()

    def test_migration_idempotence_preserves_senior_role_and_history(self):
        mdp = self.insert('Mundo das Permutas','Estágio Comercial')
        senior = self.insert('Casa dos Ventos','Analista de Controladoria de Projetos Pleno')
        closed = self.insert('Encerrada', status='Encerrado')
        saved = migrate(self.db)
        self.assertTrue(saved.is_file())
        con = connect(self.db)
        first = list(con.iterdump())
        con.close()
        migrate(self.db)
        con = connect(self.db)
        try:
            self.assertEqual(first, list(con.iterdump()))
            self.assertEqual(con.execute('SELECT status FROM processos_seletivos WHERE id=?',(mdp,)).fetchone()[0], 'Estágio ativo')
            self.assertIn('Pleno',con.execute('SELECT cargo_vaga FROM processos_seletivos WHERE id=?',(senior,)).fetchone()[0])
            self.assertEqual(con.execute('SELECT count(*) FROM processos_seletivos WHERE empresa=?',('Casa dos Ventos',)).fetchone()[0],2)
            self.assertEqual(con.execute('SELECT status FROM autopsia_slots WHERE processo_id=?',(closed,)).fetchone()[0],'pendente')
            self.assertGreater(con.execute('SELECT count(*) FROM audit_log').fetchone()[0],0)
            self.assertEqual(con.execute('PRAGMA foreign_key_check').fetchall(),[])
        finally:
            con.close()

    def test_add_portability_idempotency_sql_and_paths(self):
        company = "Empresa'); DROP TABLE processos_seletivos; --"
        first, folder = career.add_vaga(self.root,self.db,company,'Dados / ../ BI','Dados')
        second, _ = career.add_vaga(self.root,self.db,company,'Dados / ../ BI','Dados')
        self.assertEqual(first,second)
        self.assertTrue(folder.is_relative_to(self.root))
        self.assertEqual(len(list(folder.glob('*.md'))),3)
        self.assertIn(company,(folder/'FICHA_DA_VAGA.md').read_text(encoding='utf-8'))
        with self.assertRaises(ValueError):
            career.add_vaga(self.root,self.db,'Outra','Cargo','Área',key=digest(dict(empresa=company,cargo='Dados / ../ BI',area='Dados',plataforma='A confirmar',status='Mapeada')))

    def test_add_filesystem_failure_rolls_back_sqlite(self):
        with patch.object(career,'atomic_write',side_effect=OSError('disk full')):
            with self.assertRaises(OSError): career.add_vaga(self.root,self.db,'A','B','C')
        con = connect(self.db)
        try: self.assertEqual(con.execute('SELECT count(*) FROM processos_seletivos').fetchone()[0],0)
        finally: con.close()

    def test_sync_json_js_csv_and_noop(self):
        pid = self.insert('CDPeers')
        con = connect(self.db)
        with con: con.execute('UPDATE processos_seletivos SET etapa_atual=? WHERE id=?',('1a Fase',pid))
        con.close()
        first = career.sync(self.root,self.db,self.repo)
        cockpit = self.root/'16_DASHBOARDS_E_NOTION/COCKPIT_LOCAL'
        json_path = cockpit/'data.json'
        mtime = json_path.stat().st_mtime_ns
        second = career.sync(self.root,self.db,self.repo)
        self.assertEqual(first,second)
        self.assertEqual(mtime,json_path.stat().st_mtime_ns)
        self.assertEqual(json.loads(json_path.read_text(encoding='utf-8')),first)
        js=(cockpit/'data.js').read_text(encoding='utf-8')
        self.assertEqual(json.loads(js.removeprefix('window.CAREER_DATA = ').strip().removesuffix(';')),first)
        rows=list(csv.DictReader(io.StringIO((self.root/'16_DASHBOARDS_E_NOTION/CSV_EXPORTS_V2/notion_processos_seletivos.csv').read_text(encoding='utf-8-sig'))))
        self.assertEqual(rows[0]['etapa_atual'],'1a Fase')
        self.assertNotIn('anotacoes_estrategicas',rows[0])
        self.assertNotIn('FALLBACK_DATA',(cockpit/'assets/app.js').read_text(encoding='utf-8'))

    def test_ats_relative_rank_empty_and_unicode(self):
        job, good, bad = [self.base/name for name in ('vaga.md','cv.md','outro.md')]
        job.write_text('Python SQL análise dados Power BI automação',encoding='utf-8')
        good.write_text('Python SQL analise dados Power BI automacao',encoding='utf-8')
        bad.write_text('Cozinha confeitaria receitas atendimento',encoding='utf-8')
        a,b=career.ats_score(job,good),career.ats_score(job,bad)
        self.assertAlmostEqual(a['score'],100,places=1)
        self.assertGreater(a['score'],b['score'])
        self.assertIn('sql',b['palavras_ausentes'])
        good.write_text('',encoding='utf-8')
        with self.assertRaises(ValueError): career.ats_score(job,good)

    def test_dates_overdue_upcoming_examples_and_conflicts(self):
        now=datetime(2026,11,11,12,tzinfo=career.LOCAL_TZ)
        old=self.insert(prazo='Encerra em 10/11/2026')
        soon=self.insert(prazo='2026-11-12 10:00')
        example=self.insert(status='Exemplo / Simulação',prazo='2026-09-01')
        con=connect(self.db)
        with con:
            for pid in (old,soon):
                con.execute('INSERT INTO processo_meta(processo_id,inicio_evento,fim_evento) VALUES(?,?,?)',
                            (pid,(now+timedelta(hours=1)).isoformat(),(now+timedelta(hours=2)).isoformat()))
        con.close()
        rows={p['id']:p for p in career.operational(career.read_snapshot(self.db),now)}
        self.assertTrue(rows[old]['prazo_vencido'])
        self.assertTrue(rows[soon]['proximos_7_dias'])
        self.assertEqual(rows[old]['conflitos'],[soon])
        self.assertFalse(rows[example]['urgente'])
        self.assertIsNone(career.parse_date('2026-02-31'))
        self.assertIsNone(career.parse_date('A confirmar'))
        self.assertEqual(career.parse_date('31/10/2026 (Encerramento)').day,31)

    def test_review_quarantine_and_changed_content_revokes_approval(self):
        con=connect(self.db)
        with con:
            con.execute('CREATE TABLE historias_star(id INTEGER PRIMARY KEY,titulo TEXT,resultado TEXT)')
            con.execute('INSERT INTO historias_star VALUES(?,?,?)',(1,'Teste','Resultado a confirmar'))
        con.close()
        migrate(self.db,requested_corrections=False)
        data=career.sync(self.root,self.db,self.repo)
        self.assertEqual(data['historias_star'],[])
        con=connect(self.db)
        with con: con.execute('UPDATE revisoes_factuais SET decisao=?,evidencia=? WHERE entidade=? AND registro_id=?',('aprovado','Titular confirmou texto e divulgação','historias_star',1))
        con.close()
        self.assertEqual(len(career.sync(self.root,self.db,self.repo)['historias_star']),1)
        con=connect(self.db)
        with con: con.execute('UPDATE historias_star SET resultado=? WHERE id=?',('Outra alegação',1))
        con.close()
        self.assertEqual(career.sync(self.root,self.db,self.repo)['historias_star'],[])

    def test_output_failure_restores_previous_generation(self):
        self.insert()
        career.sync(self.root,self.db,self.repo)
        cockpit_json = self.root/'16_DASHBOARDS_E_NOTION/COCKPIT_LOCAL/data.json'
        before=cockpit_json.read_bytes()
        self.insert('Outra empresa')
        real=career.atomic_write
        failed=False
        def failing(path,content):
            nonlocal failed
            if Path(path)==self.root/'16_DASHBOARDS_E_NOTION/COCKPIT_LOCAL/data.js' and not failed:
                failed=True
                raise OSError('Simulated write failure')
            return real(path,content)
        with patch.object(career,'atomic_write',side_effect=failing):
            with self.assertRaises(OSError): career.sync(self.root,self.db,self.repo)
        self.assertEqual(cockpit_json.read_bytes(),before)

    def test_foreign_key_and_path_guards(self):
        con=connect(self.db)
        try:
            with self.assertRaises(sqlite3.IntegrityError):
                con.execute('INSERT INTO checklists_etapa(processo_id,etapa,item) VALUES(?,?,?)',(999,'Etapa','Item'))
        finally: con.close()
        with self.assertRaises(ValueError): career.confined(self.root,'../secret')
        with self.assertRaises(ValueError): career.sync(self.root,self.db,self.root/'repo')

    def test_csv_formula_injection(self):
        raw=career.csv_bytes([{'nome':'=WEBSERVICE("test")'}]).decode('utf-8-sig')
        row=next(csv.DictReader(io.StringIO(raw)))
        self.assertTrue(row['nome'].startswith("'="))

    def test_dossie_ambiguity_and_markdown_escaping(self):
        folder=self.root/'06_SALA_DE_GUERRA_DAS_VAGAS/PROCESSOS_ATIVOS/empresa'
        folder.mkdir(parents=True)
        for name in ('DOSSIE_A.md','DOSSIE_B.md'):
            (folder/name).write_text('# Dossiê\n<script>alert(1)</script>',encoding='utf-8')
        with self.assertRaises(ValueError): career.build_dossie(self.root,'empresa')
        self.assertNotIn('<script>',career.markdown_html('<script>alert(1)</script>'))

    def test_dossie_browser_contract_and_failed_print_preserves_pdf(self):
        folder=self.root/'06_SALA_DE_GUERRA_DAS_VAGAS/PROCESSOS_ATIVOS/empresa'
        folder.mkdir(parents=True)
        source=folder/'DOSSIE_EMPRESA.md'
        source.write_text('# Teste\nConteúdo sintético.',encoding='utf-8')
        import subprocess
        def printing(command,**kwargs):
            self.assertIn('--headless',command)
            self.assertNotIn('--no-sandbox',command)
            self.assertTrue(command[-1].startswith('file:'))
            target=next(x.split('=',1)[1] for x in command if x.startswith('--print-to-pdf='))
            Path(target).write_bytes(b'%PDF-1.7\nmock contract only')
            return subprocess.CompletedProcess(command,0,b'',b'')
        with patch.object(career,'find_browser',return_value='browser'),patch.object(career.subprocess,'run',side_effect=printing):
            output=career.build_dossie(self.root,'empresa')
        before=output.read_bytes()
        with patch.object(career,'find_browser',return_value='browser'),patch.object(career.subprocess,'run',return_value=subprocess.CompletedProcess([],1,b'',b'failure')):
            with self.assertRaises(RuntimeError): career.build_dossie(self.root,'empresa')
        self.assertEqual(output.read_bytes(),before)

    def test_review_rejects_forbidden_claim_and_records_decision(self):
        con=connect(self.db)
        with con:
            con.execute('CREATE TABLE historias_star(id INTEGER PRIMARY KEY,titulo TEXT,resultado TEXT)')
            con.execute('INSERT INTO historias_star VALUES(?,?,?)',(1,'Revisar','Aumento de 70% na assiduidade'))
        con.close()
        migrate(self.db,requested_corrections=False)
        with self.assertRaises(ValueError): career.review_record(self.db,'historias_star',1,'aprovado','Teste')
        career.review_record(self.db,'historias_star',1,'rejeitado','Titular rejeitou o percentual.')
        con=connect(self.db)
        try:
            self.assertEqual(con.execute('SELECT decisao FROM revisoes_factuais WHERE entidade=? AND registro_id=?',('historias_star',1)).fetchone()[0],'rejeitado')
            self.assertEqual(con.execute('SELECT count(*) FROM audit_log WHERE evento=?',('revisao_factual',)).fetchone()[0],1)
        finally: con.close()

    def test_public_repo_excludes_private_processes_and_points_to_portfolio(self):
        self.insert('Empresa Secreta')
        career.sync(self.root, self.db, self.repo)
        pub = json.loads((self.repo / 'data.json').read_text(encoding='utf-8'))
        self.assertNotIn('processos_seletivos', pub)
        self.assertNotIn('autopsias', pub)
        self.assertNotIn('empresas_alvo', pub)
        self.assertEqual(pub['meta']['visibilidade'], 'publica')
        self.assertIn('portfolio.html', (self.repo / 'index.html').read_text(encoding='utf-8'))

    def test_public_repo_excludes_internal_projects_and_cleans_rollback(self):
        con = connect(self.db)
        with con:
            con.execute('CREATE TABLE projetos(id INTEGER PRIMARY KEY,titulo TEXT,confidencialidade TEXT)')
            con.execute('INSERT INTO projetos VALUES(?,?,?)', (1, 'Projeto Aberto', 'Público'))
            con.execute('INSERT INTO projetos VALUES(?,?,?)', (2, 'Projeto Interno', 'Privado / Interno'))
        con.close()
        migrate(self.db, requested_corrections=False)
        for rid in (1, 2):
            career.review_record(self.db, 'projetos', rid, 'aprovado', 'Revisado em teste')
        career.sync(self.root, self.db, self.repo)
        pub = json.loads((self.repo / 'data.json').read_text(encoding='utf-8'))
        titles = [p['titulo'] for p in pub['projetos']]
        self.assertEqual(titles, ['Projeto Aberto'])
        self.assertFalse((self.root / '.career-build' / 'rollback').exists())

    def test_update_and_close_vaga_record_audit_log(self):
        pid, _ = career.add_vaga(self.root, self.db, 'Empresa X', 'Analista', 'Dados')
        career.update_vaga(self.root, self.db, pid, etapa='Entrevista', prazo='2027-01-10')
        career.close_vaga(self.root, self.db, pid, 'Encerrado pela titular')
        con = connect(self.db)
        try:
            row = con.execute('SELECT status, etapa_atual, proximo_prazo FROM processos_seletivos WHERE id=?', (pid,)).fetchone()
            self.assertEqual((row['status'], row['etapa_atual'], row['proximo_prazo']),
                             ('Encerrado', 'Encerrado pela titular', '2027-01-10'))
            events = [r[0] for r in con.execute('SELECT evento FROM audit_log WHERE registro_id=? ORDER BY id', (pid,))]
            self.assertIn('atualizado', events)
            self.assertIn('encerrado', events)
        finally:
            con.close()

    def test_overdue_deadline_is_not_marked_urgent(self):
        now = datetime(2026, 12, 18, 12, tzinfo=career.LOCAL_TZ)
        old = self.insert(prazo='2026-10-11')
        soon = self.insert(prazo='2026-12-19 10:00')
        rows = {p['id']: p for p in career.operational(career.read_snapshot(self.db), now)}
        self.assertTrue(rows[old]['prazo_vencido'])
        self.assertFalse(rows[old]['urgente'])
        self.assertTrue(rows[soon]['urgente'])


if __name__=='__main__':
    unittest.main(verbosity=2)
