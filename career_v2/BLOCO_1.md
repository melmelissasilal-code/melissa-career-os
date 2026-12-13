# BLOCO 1 — ARQUITETURA V2.0 E MIGRAÇÃO

# MELISSA CAREER OS 2.0

Entrega técnica de 11/11/2026. Código integral em Python 3.12+, sem serviços pagos. Implementação preparada dentro do repositório existente, sem commit, push, migração do banco original ou substituição das saídas atuais. A validação com os dados reais foi feita em uma cópia privada. Este pacote não contém o banco pessoal.

## Bloco 1 — Arquitetura unificada e DOE

```mermaid
flowchart TD
  DB["SQLite: estado, evidências e histórico"] --> CLI["Orquestração: career_os.py"]
  MD["Markdown e dossiês canônicos"] --> CLI
  DIR["Diretivas: fatos e confidencialidade"] --> CLI
  CLI --> CHECK["Validação, revisão e build"]
  CHECK --> REPO["melissa-career-os-repo: destino único"]
  CHECK --> CSV["CSV_EXPORTS_V2: importação no Notion"]
```

DOE significa **Diretivas, Orquestração e Execução** neste projeto. Diretivas definem critérios de fatos, publicação e operação; a CLI orquestra os comandos; as funções de migração, exportação, ATS e impressão executam trabalho determinístico.

Árvore final, com indentação indicando a hierarquia:

```text
workspace/
  MELISSA_CAREER_OS/
    00_CENTRAL_DE_COMANDO/
      melissa_career_os.db
      backups/
      DIRECTIVES/
      PROMPT_VAULT_CATALOG.md
    01_BASE_MESTRA_DA_CARREIRA/
    02_CURRICULO_CAMALEAO/
    04_BANCO_DE_HISTORIAS/
    06_SALA_DE_GUERRA_DAS_VAGAS/
      PROCESSOS_ATIVOS/
        ID-empresa-cargo/
          FICHA_DA_VAGA.md
          ESTRATEGIA_DE_ENTREVISTA.md
          LOG_DE_STATUS.md
          DOSSIE_EMPRESA.md
          DOSSIE_EMPRESA.pdf
    16_DASHBOARDS_E_NOTION/
      CSV_EXPORTS_V2/
    18_PRIVACIDADE_E_PUBLICACAO/
      publish_assets.json
    99_BACKUP_E_ARQUIVO/
    .career-build/
  melissa-career-os-repo/
    .git/
    career_v2/
      career_os.py
      migrate_v2.py
      frontend/
        index.html
        dashboard_vagas.html
        assets/app.js
      tests/test_career_os.py
      requirements-optional.txt
      PROMPT_VAULT_CATALOG.md
      PROMPTS_17_19.md
      README.md
      REVISAO_FACTUAL.md
      VALIDACAO.md
      ENTREGA_V2_5_BLOCOS.md
    index.html
    dashboard_vagas.html
    assets/app.js
    documents/
    data.json
    data.js
    career-build-manifest.json
```

As demais pastas canônicas existentes continuam preservadas. A árvore mostra os pontos controlados pela v2.0. `career_v2/frontend` é a única fonte de código de interface; os arquivos correspondentes na raiz do repositório são saídas geradas. Isso é uma relação fonte/build, não duas interfaces editáveis. `index.html` passa a encaminhar para o cockpit unificado, cujo painel de portfólio exibe apenas conteúdo revisado.

SQLite é a fonte de status, prazos, relações, checklist e decisões. Markdown é a fonte de narrativa e dossiês. As fichas geradas não mantêm um segundo status editável. O histórico fica no banco; o arquivo LOG explica essa autoridade.

### Contratos

| Componente | Entrada | Saída / condição de erro |
|---|---|---|
| migrate_v2 | SQLite legado ou novo | DDL incremental, backup SQLite, índices, triggers, tabelas auxiliares; rollback em erro |
| status | SQLite v2 | Todos os processos, categorias, alertas, contagens e pendências de revisão |
| sync | Snapshot SQLite + frontend + manifesto de anexos revisados | JSON/JS idênticos, CSVs, assets, hashes; erro antes de publicar quando inválido |
| add-vaga | Empresa, cargo, área, plataforma, status e chave opcional | ID e três arquivos Markdown; repetição com mesma chave não duplica |
| ats-score | Vaga TXT/MD e CV MD/PDF | Score lexical, componentes, palavras presentes/ausentes e limitação explícita |
| build-dossie | Slug da empresa; caminho opcional em caso de ambiguidade | PDF ao lado da fonte; mantém PDF anterior se impressão falhar |
| review-record | Entidade, ID, decisão e evidência | Decisão vinculada ao hash do registro, com trilha auditável |

`data.json` usa schema_version 2.0. O `build_id` é derivado do conteúdo publicável, sem timestamp variável, para permitir builds idempotentes. `data.js` contém exatamente o mesmo objeto, atribuído a `window.CAREER_DATA`. O front usa esse objeto válido ou busca `data.json`; falhas geram aviso e desabilitam os filtros.

Valores SQL externos usam `?`. DDL e nomes de tabelas são literais fixos/allowlist: SQLite não aceita nomes de tabela como parâmetros. Strings e arquivos textuais usam UTF-8; CSVs usam UTF-8 com BOM para compatibilidade com Excel/Notion. Células de CSV que poderiam executar fórmulas são neutralizadas.

Fuso operacional: UTC-03, correspondente a Brasília nas datas deste projeto. Datas ISO e datas brasileiras no texto legado são reconhecidas; datas sem hora vencem às 23:59:59. Texto como “imediato” gera urgência sem inventar data. Para regras históricas de horário de verão, é necessário evoluir esse contrato para ZoneInfo e tzdata. Conflitos de agenda exigem início e fim; prazo igual não prova conflito de agenda.

### Migração segura

1. **Congelar os geradores antigos.** Não executar os antigos builds em paralelo com a v2.0. Fazer inventário de scripts agendados e atalhos que ainda chamam os caminhos antigos.
2. **Preservar o trabalho atual.** `git status --short` já revelou mudanças locais em data.json/data.js. Criar cópia integral do repositório, incluindo `.git`, arquivos modificados e não rastreados, fora da árvore publicada. Guardar também um `git bundle create` do histórico. Bundle sozinho não inclui alterações não commitadas.
3. **Preservar SQLite corretamente.** O migrador usa a API SQLite backup, incluindo estado consistente mesmo quando há WAL. O arquivo de backup fica junto ao banco, fora do repositório de publicação. Não copiar somente o arquivo `.db` enquanto houver escritores ativos.
4. **Conservar os IDs e vínculos antigos.** A migração não elimina tabelas nem recria processos. Mundo das Permutas recebe o status solicitado apenas uma vez. Casa dos Ventos — Estágio 2027 é um registro adicional “Mapeada”; inscrição e datas não são presumidas. A vaga Pleno é mantida. Se existir mais de um estágio MDP, a migração aborta para resolução explícita.
5. **Testar em cópia.** Aplicar migrador duas vezes, executar testes e sync duas vezes. Comparar processos, etapas, CSVs e hashes. Não usar números fixos de processos como lógica de negócio.
6. **Revisar os fatos.** Todas as narrativas existentes começam pendentes, pois existência no banco não equivale a aprovação de divulgação. Aprovar por registro e hash após confirmação. Alterar um registro revoga automaticamente sua elegibilidade para exportação até nova revisão. A alegação rejeitada de assiduidade é bloqueada mesmo se houver tentativa de aprovação.
7. **Consolidar fontes antigas.** Comparar `SITE_LOCAL`, `SITE_LOCAL/deploy-gh-pages` e o repositório. Levar arquivos únicos úteis para a fonte canônica, sem sobrescrever variantes diferentes; preservar variantes em arquivo privado. Só retirar as pastas antigas do fluxo depois do inventário. Nunca copiar `.git` para dentro de outro repositório e nunca apagar seu histórico.
8. **Ativar o pipeline.** Migrar o banco original, substituir chamadas antigas por `career_os.py sync`, instalar o catálogo v3 no diretório canônico e executar sync. O primeiro sync substitui index/dashboard/app do destino; a cópia integral do passo 2 preserva o frontend anterior.
9. **Revisar anexos e conteúdo antigo do destino.** O manifesto autoriza somente anexos explicitamente revisados. O sync não remove arquivos históricos do repositório: HTML/PDF antigos podem continuar acessíveis por URL. Antes de qualquer publicação remota, retirar da árvore publicada os arquivos não aprovados, preservando cópia privada; revisar também arquivos rastreados e o histórico Git. `noindex` não protege dados e a v2.0 não usa senha em JavaScript como autorização.
10. **Versionar e publicar separadamente.** Revisar o diff, rodar testes, criar commit na branch apropriada sem reset/rebase do histórico. Este pacote não executa git add, commit ou push. Uma atualização local do destino não significa deploy remoto nem atualização do Notion.

Rollback: com os processos de escrita parados, restaurar o banco pelo backup SQLite e os arquivos do repositório pela cópia integral, preservando a pasta `.git` original. Não usar `git reset --hard` para recuperar arquivos que já estavam modificados antes da migração. O sync mantém um journal privado de substituições e restaura arquivos em falhas capturadas; após queda abrupta, verificar que o PID registrado terminou, remover somente `operation.lock` e executar sync para recuperar a geração incompleta. Não remover um lock com processo ativo.

## Bloco 2 — Executar os scripts

Na pasta `melissa-career-os-repo`:

```powershell
python -m unittest discover -s career_v2/tests -v
python career_v2/migrate_v2.py --db ../MELISSA_CAREER_OS/00_CENTRAL_DE_COMANDO/melissa_career_os.db
python career_v2/career_os.py status
python career_v2/career_os.py sync
```

Os dois últimos comandos não rodam automaticamente ao instalar o pacote. Para portabilidade, pode-se passar `--root`, `--db` e `--repo` antes do subcomando; o padrão é calculado a partir de `Path(__file__)` e da disposição acima.

`legacy_wrappers/` contém substitutos completos para os pontos de entrada antigos. Após backup, instalar `central_career_os.py` como `00_CENTRAL_DE_COMANDO/career_os.py`; instalar os outros três arquivos de mesmo nome em `00_CENTRAL_DE_COMANDO/EXECUTION/`. Não executar esses wrappers na pasta de distribuição: seus caminhos relativos são calculados para a localização de instalação. O antigo comando `build` do wrapper vira `sync`; compilação de currículos e o antigo modo `serve` não fazem parte dessa compatibilidade. Use o servidor Python indicado abaixo e os documentos canônicos já existentes.

```powershell
python career_v2/career_os.py add-vaga --empresa "Empresa" --cargo "Estágio em Dados" --area "Dados" --key "empresa-estagio-2027"
python career_v2/career_os.py ats-score --vaga descricao.md --cv curriculo.md
python career_v2/career_os.py build-dossie --empresa empresa
python career_v2/career_os.py review-record --table historias_star --id 1 --decision rejeitado --evidence "Titular confirmou a exclusão do percentual; descrição qualitativa ainda pendente."
python career_v2/career_os.py sync
```

Esse último exemplo de revisão rejeita a divulgação do registro, preservando o texto original no banco. Reescrever a história é uma etapa diferente, que depende de confirmar os fatos.

Para ATS com PDF, instalar `python -m pip install -r career_v2/requirements-optional.txt`. PDFs de imagem precisam de OCR prévio; o código informa isso em vez de devolver score enganoso. A pontuação usa corpus de dois documentos e normaliza acentos e algumas expressões. Não é embedding semântico, não calcula requisitos eliminatórios nem probabilidade de aprovação.

Para Markdown de dossiês, o renderizador suporta títulos, parágrafos, itens simples e blocos de código, sempre escapando HTML. Para diagramação avançada, usar HTML completo. Se houver dois dossiês para a mesma empresa, informar `--source` relativo à raiz. O processo usa perfil temporário do navegador, timeout e validação do cabeçalho PDF; não desativa o sandbox.

### Anexos revisados

`publish_assets.json` é uma lista JSON de objetos com `source` (caminho relativo à raiz privada), `sha256` (hash integral do arquivo) e `evidencia_revisao` (confirmação de divulgação). Uma lista vazia é válida e mantém documentos fora da publicação. `curriculo_usado` e `processo_meta.dossie_usado` precisam apontar para o mesmo caminho relativo do manifesto. O sync copia somente PDF/imagem revisado para `documents/<hash>.<extensão>` e gera links diretos; arquivos ausentes ou não aprovados aparecem como pendência, nunca como links falsos.

### Novas tabelas e histórico

`cases_antes_do_case` separa hipótese, resultado esperado e observado; não presume que simulação foi implantada. `checklists_etapa` tem unicidade por processo/etapa/item e booleano validado. `processo_meta` mantém pasta, vínculo de dossiê e horários de eventos. `autopsia_slots` prepara a revisão dos encerramentos sem inventar motivo de reprovação. Uma autópsia antiga começa “em_revisao”, não “concluida”. `audit_log` guarda mudanças de status e versões das autópsias a partir da migração. O histórico anterior que nunca foi registrado não pode ser reconstruído; o banco e os backups legados permanecem disponíveis.

CSV_EXPORTS_V2 contém projeções revisadas, não cópia bruta de todos os dados privados. A exportação preserva o ID SQLite como referência de reconciliação. Importação CSV no Notion não oferece upsert automático: use o prompt 19 com o conector, correspondência de ID e autorização pertinente. A CLI não acessa Gmail nem escreve no Notion.

## Bloco 3 — Frontend

Fontes completas em `frontend/dashboard_vagas.html`, `frontend/assets/app.js` e `frontend/index.html`. O cockpit é responsivo, usa DOM com textContent, dispensa fontes/CDNs externos, possui busca e filtros, alerta prazos vencidos e próximos de 48h, detecta sobreposição de eventos e mostra progresso de autópsias. Recalcula os alertas a cada minuto, sem congelar o relógio na data do build.

O erro de carregamento é visível. `file://` funciona com data.js; HTTP permite fetch data.json. O uso recomendado é servir apenas o diretório de saída com bind em localhost, sem servir a raiz privada do projeto:

```powershell
python -m http.server 8080 --bind 127.0.0.1 --directory ../scratch/career-v2-validation/preview
```

Esse comando abre a prévia validada quando executado na raiz do repositório. Para ver a saída após ativar o sync, use `--directory .` somente após revisar quais arquivos existem no repositório.

## Bloco 4 — Testes

`tests/test_career_os.py` usa unittest, SQLite temporário e nenhuma dependência de rede. Verifica idempotência, preservação da vaga Pleno, backup, FK, sanitização de caminho, rollback, repetição de add-vaga, JSON/JS/CSV, datas, conflitos, ATS e revisão de alegações. O teste de PDF com subprocess simulado valida o contrato de integração e a preservação de arquivo anterior, não a renderização visual. Veja VALIDACAO.md para o resultado do teste real no ambiente.

Os testes complementares do frontend estão em `tests/test_frontend.cjs` e rodam com `node career_v2/tests/test_frontend.cjs`; não exigem pacotes npm.

## Bloco 5 — Catálogo

`PROMPT_VAULT_CATALOG.md` preserva os prompts 1–16, atualiza a versão e remove vínculos a versões legadas de modelos. `PROMPTS_17_19.md` contém os três novos prompts XML completos. Para ativação, substituir o catálogo canônico somente depois de preservar sua versão anterior.

Referências técnicas: [sqlite3 — Python](https://docs.python.org/3.12/library/sqlite3.html), [Chrome Headless CLI](https://developer.chrome.com/docs/automation-and-testing/headless-cli). Os contratos de backup/transação e de impressão foram conferidos nessas documentações; limitações locais de execução estão registradas na validação.
