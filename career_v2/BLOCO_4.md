# BLOCO 4 — TESTES INTEGRAIS


## Arquivo: tests/test_career_os.py

`````python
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
        self.base = Path(self.temp.name)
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
        json_path = self.repo/'data.json'
        mtime = json_path.stat().st_mtime_ns
        second = career.sync(self.root,self.db,self.repo)
        self.assertEqual(first,second)
        self.assertEqual(mtime,json_path.stat().st_mtime_ns)
        self.assertEqual(json.loads(json_path.read_text(encoding='utf-8')),first)
        js=(self.repo/'data.js').read_text(encoding='utf-8')
        self.assertEqual(json.loads(js.removeprefix('window.CAREER_DATA = ').strip().removesuffix(';')),first)
        rows=list(csv.DictReader(io.StringIO((self.root/'16_DASHBOARDS_E_NOTION/CSV_EXPORTS_V2/notion_processos_seletivos.csv').read_text(encoding='utf-8-sig'))))
        self.assertEqual(rows[0]['etapa_atual'],'1a Fase')
        self.assertNotIn('anotacoes_estrategicas',rows[0])
        self.assertNotIn('FALLBACK_DATA',(self.repo/'assets/app.js').read_text(encoding='utf-8'))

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
        before=(self.repo/'data.json').read_bytes()
        self.insert('Outra empresa')
        real=career.atomic_write
        failed=False
        def failing(path,content):
            nonlocal failed
            if Path(path)==self.repo/'data.js' and not failed:
                failed=True
                raise OSError('Simulated write failure')
            return real(path,content)
        with patch.object(career,'atomic_write',side_effect=failing):
            with self.assertRaises(OSError): career.sync(self.root,self.db,self.repo)
        self.assertEqual((self.repo/'data.json').read_bytes(),before)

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


if __name__=='__main__':
    unittest.main(verbosity=2)

`````


## Arquivo: tests/test_frontend.cjs

`````javascript
/* Dependency-free DOM contract tests. Not a substitute for browser visual QA. */
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const source = fs.readFileSync(path.join(__dirname,'../frontend/assets/app.js'),'utf8');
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

`````


# Evidências de validação — 11/11/2026

## Concluído

- Python 3.12.10: **13 testes unittest aprovados**, todos com SQLite e diretórios temporários.
- Node 24: sintaxe do app.js validada; testes de contrato DOM aprovados para carregamento, fetch, schema inválido, filtros, busca, alertas, autópsias, renderização textual e rejeição de URL insegura.
- Cópia privada do SQLite real: **24 registros antes, 25 depois** da migração solicitada.
- Casa dos Ventos: preservado o registro de Controladoria de Projetos Pleno e criado Estágio 2027 como mapeado, sem inscrição presumida.
- Mundo das Permutas: corrigido para Estágio ativo na cópia; nota histórica preservada e mudança de status auditada.
- CDPeers: etapa “1a Fase - Presenca Obrigatoria BC (Teams)” mantida e refletida na projeção; sem transportar o link privado de reunião.
- Segunda migração: snapshot lógico igual ao da primeira.
- Segundo sync: **zero arquivos alterados**.
- JSON e JS contêm o mesmo objeto; CSV de processos corresponde aos IDs, status e etapas da projeção.
- Alegações narrativas pendentes não entram no novo JSON/JS/CSV; a revisão de conteúdo tem controle de hash.
- Banco original, saídas atuais, Git e históricos existentes não foram modificados por esses testes. Apenas novos arquivos de implementação foram adicionados ao diretório career_v2.

## Limitações observadas, sem ocultar falhas

O teste real de geração PDF foi tentado com um dossiê sintético em Chrome e Edge instalados. Chrome terminou sem produzir PDF; a tentativa de screenshot também retornou código 2147483651. Edge registrou falha CreateAppContainerProfile / HRESULT 0x80070057 e não produziu PDF. O sandbox do navegador foi mantido; não houve tentativa de desativá-lo.

Assim, **a impressão real de PDF e a inspeção visual do cockpit não estão homologadas neste ambiente**. O código possui chamada headless completa, seleção explícita de navegador, timeout, validação de assinatura PDF e preservação do PDF anterior. O teste simulado comprova esse contrato, mas não comprova fidelidade visual. Repetir a impressão em uma sessão de Chrome/Edge com headless funcional e abrir o PDF para conferir paginação antes de adotar esse resultado em candidaturas.

Não foi efetuada conexão Gmail/Notion, importação CSV, escrita em serviços externos, commit, push ou deploy. Os novos prompts descrevem o fluxo de reconciliação; não equivalem a um conector implementado na CLI.

O banco ainda não contém horários completos de todos os eventos. O detector funciona com início/fim registrados, sem inventar duração a partir de prazos.

Os anexos antigos ainda precisam de identificação exata e revisão de divulgação. O novo cockpit informa esse estado em vez de oferecer links quebrados ou copiar automaticamente material privado.

## Comandos de repetição

Na raiz do repositório:

```powershell
python -m unittest discover -s career_v2/tests -v
node --check career_v2/frontend/assets/app.js
node career_v2/tests/test_frontend.cjs
```

Os testes Python usam biblioteca padrão. Node é necessário apenas para a checagem complementar do JavaScript. pypdf é opcional, necessário quando o currículo de entrada do ATS é PDF. Nenhuma extração ATS com PDF real foi validada nesta sessão; entradas textuais foram testadas.
