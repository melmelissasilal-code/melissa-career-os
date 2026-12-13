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
