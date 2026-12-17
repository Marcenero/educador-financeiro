# FinGuia · Meus dados e fechamento da etapa 13

O modo **Meus dados** recebe CSV e XLSX, permite revisar o mapeamento e usa as movimentações somente após confirmação. Visão geral, Transações, Orçamento e Assistente consultam o conjunto confirmado. Visitante e Demonstração mantêm seus próprios contextos.

## Importação e sessão

1. O Next.js verifica a origem da requisição e encaminha o conteúdo binário a um destino fixo em loopback. O FastAPI emite uma credencial aleatória para a sessão pessoal. O Next.js guarda a credencial em um cookie HttpOnly, SameSite Strict, restrito à API local. O navegador não recebe a credencial como resposta JSON.
2. O FastAPI vincula a credencial ao proprietário da sessão e conserva somente o hash do token. Na importação, Next.js e FastAPI limitam o corpo a 5 MiB e o número de uploads simultâneos a três. O importador compartilhado com o Streamlit aceita até 10 mil movimentações e 30 colunas. A leitura do XLSX usa a primeira aba, limita a expansão e recusa fórmulas, macros e criptografia. Os bytes do arquivo são descartados após a leitura. Nenhum arquivo é criado em disco.
3. O rascunho conserva a tabela lida para remapeamento e mostra uma amostra. O backend sugere colunas por aliases e reaproveita os validadores determinísticos de data, valor, tipo e marcadores. Uma inconsistência bloqueia a confirmação e indica a movimentação e o campo. Possíveis duplicidades são sinalizadas por data, tipo, valor e descrição normalizada. Movimentações válidas continuam na prévia mesmo quando sinalizadas como possíveis duplicidades.
4. A confirmação exige o identificador da prévia validada na própria sessão. O conjunto confirmado anterior continua disponível até a confirmação do novo. Confirmar a substituição descarta o rascunho, o conjunto anterior e sua conversa pessoal. Retransmitir a mesma confirmação é seguro. Consultas posteriores exigem o identificador da versão confirmada e a credencial. Um identificador de conjunto por si só não concede acesso.
5. A remoção explícita descarta movimentações, rascunho e conversa pessoal. O rascunho expira em 15 minutos. A sessão expira após 30 minutos sem atividade ou quatro horas desde a emissão, com coleta periódica. A API limita a memória a 16 sessões pessoais ativas, cada qual com um conjunto e um rascunho. Reiniciar o processo descarta todas elas.

Ao sair de **Meus dados**, o frontend desmonta as telas com conteúdo pessoal. O conjunto permanece na sessão até remoção ou expiração, para permitir retorno ao modo. Ao trocar ou apagar dados em outra aba do mesmo navegador, a aplicação revalida o estado local. O navegador guarda apenas a seleção de modo e o identificador de perfil fictício no armazenamento da aba. Os dados pessoais ficam fora do localStorage e do sessionStorage.

O assistente pessoal usa exclusivamente consultas determinísticas e recuperação lexical local. A pergunta fica no corpo da requisição. O executor recebe somente a tabela da sessão autorizada para as consultas de movimentações e opera com auditoria e tracing desabilitados. A base educativa contém definições e fontes estáticas. O histórico pessoal tem até 40 turnos e pode ser apagado separadamente. A listagem HTTP, o painel e o assistente usam respostas `no-store`. A arquitetura é para um processo em loopback, com sessões locais por navegador.

## Contratos

O navegador usa `/api/local/pessoal/...`. O adaptador acrescenta `X-FinGuia-Sessao` e `X-FinGuia-Pessoal` a partir de cookies HttpOnly. Somente o adaptador chama a emissão de credenciais na comunicação do frontend com a API. Envie o arquivo com `Content-Type: application/octet-stream` e `X-FinGuia-Formato: csv` ou `xlsx`. O nome original fica no navegador.

O corpo da prévia contém `rascunho_id` e `colunas`, um mapa do campo canônico para o cabeçalho original. A confirmação recebe `previa_id`. Painel, categoria, transações e envio de turno recebem `dataset_id` no JSON. A leitura e a limpeza da conversa usam esse UUID na query. O texto das perguntas e os filtros pessoais ficam no corpo. A API responde com 401 para credencial expirada, 409 para versão divergente, 413 para excesso de bytes, 422 para conteúdo inválido e 429 para limites de recursos.

Em `estado`, `segundos_restantes` indica o próximo vencimento entre sessão e rascunho. Ler o estado ou a amostra não renova o prazo. A interface revalida nesse vencimento e ao retornar à aba. O aviso de atualização entre abas contém apenas um sinal. A tela consulta novamente o estado autorizado e descarta o formulário anterior quando o arquivo muda.

| Método e rota | Efeito |
| --- | --- |
| `POST /v1/pessoal/sessao` | Emite a credencial da sessão pessoal para o adaptador local |
| `POST /v1/pessoal/arquivo` | Recebe bytes e formato explícito, valida o arquivo e cria o rascunho |
| `GET /v1/pessoal/estado` | Informa o estado atual do conjunto e do rascunho |
| `GET /v1/pessoal/rascunho` e `DELETE /v1/pessoal/rascunho` | Recupera a amostra ou descarta o rascunho |
| `POST /v1/pessoal/previa` e `POST /v1/pessoal/confirmacao` | Valida o mapeamento e confirma a prévia escolhida |
| `POST /v1/pessoal/revisao` | Pagina, filtra ou corrige as [categorias da prévia](15-categorizacao.md). Cada correção retorna outro identificador de prévia para confirmação. |
| `DELETE /v1/pessoal/dados` | Descarta os registros e o histórico associado |
| `POST /v1/pessoal/painel`, `/categoria` e `/transacoes` | Consulta financeira determinística da versão autorizada |
| `GET /v1/pessoal/conversa`, `POST /v1/pessoal/conversa` e `DELETE /v1/pessoal/conversa` | Lê, registra um turno ou limpa a conversa pessoal |
| `POST /v1/clientes/{cliente_id}/transacoes` | Lista movimentações do perfil sintético com os mesmos filtros |
| `POST /v1/simulador/prazo` e `/v1/simulador/aporte` | Calcula prazo ou aporte sem rentabilidade conforme os serviços existentes |

Os filtros de transações aceitam período, categoria, tipo e descrição. O backend ordena e pagina os resultados, retorna receitas, despesas e saldo do recorte e sinaliza possíveis duplicidades. O painel e a consulta por categoria reaproveitam os serviços utilizados na Demonstração.

## Limites funcionais

- **Orçamento** apresenta valores realizados, despesas essenciais e distribuição por categoria. Limites planejados e comparação planejado × realizado dependem de cadastro próprio.
- **Metas e dívidas** consultam os cadastros sintéticos da Demonstração. O CSV ou XLSX pessoal cadastra somente movimentações.
- **Simuladores** oferecem prazo e aporte para metas sem rentabilidade. A **Base educativa** usa a busca lexical e exibe as fontes dos conceitos.
- Edição de lançamentos, cadastros pessoais e persistência financeira aguardam armazenamento local seguro.

## Homologação

Em 17/12/2026, a suíte offline passou com 186 testes e cinco testes de integração excluídos. A avaliação determinística com três repetições acertou 39 de 39 verificações numéricas, sem falhas. Lint, typecheck e build passaram. No Edge com o build de produção e FastAPI local, 15 cenários passaram. O cenário de planejamento experimental com modelo instalado ficou fora da execução. A validação automática incluiu axe, tema escuro, movimento reduzido e larguras de 375 e 812 pixels no fluxo pessoal.

Use os comandos de inicialização no [guia de dashboard e assistente](13-dashboard-e-assistente.md). Com o ambiente Python ativo, execute a suíte offline e a avaliação sintética:

```powershell
python -m pytest -m "not integration" -q
python scripts/medir_metricas.py --repeticoes 3
```

Com o FastAPI iniciado em loopback e as dependências já instaladas, execute em `frontend/` com o Edge local. Se a porta da API for diferente de 8000, ajuste `FINGUIA_API_PORT`. Os testes de importação criam arquivos sintéticos em memória. Use somente arquivos sintéticos nos testes, pois o Playwright conserva rastros de falhas.

```powershell
npm run lint
npm run typecheck
npm run build
$env:FINGUIA_BROWSER_CHANNEL = 'msedge'
$env:FINGUIA_TEST_API = '1'
$env:FINGUIA_PRODUCTION_TEST = '1'
npm test
```

Os limites do transporte e da leitura da planilha seguem a distinção entre tamanho do upload e tamanho após expansão. [OWASP File Upload Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/File_Upload_Cheat_Sheet.html)
