# FinGuia · Dashboard e assistente

A etapa 13.1 publica os contratos locais. A etapa 13.2 integra a visão geral financeira no modo Demonstração. A etapa 13.3 integra o assistente em Visitante e Demonstração. O seletor de modo distingue os perfis sintéticos da importação pessoal disponível desde a etapa 13.4.

## Contratos HTTP

O [schema OpenAPI](http://127.0.0.1:8000/openapi.json) descreve os tipos e validações.

Antes desta etapa, o OpenAPI expunha diagnóstico, hardware, modelos, recomendações, onboarding e fluxo híbrido sem sessão. Recuperação educativa e cálculos de transações, metas e dívidas estavam disponíveis por perguntas ao fluxo. O frontend precisava de contratos de leitura tipados para compor o painel e de uma sessão HTTP para retomar conversas. A importação CSV/XLSX e o simulador de aporte seguem nos serviços existentes e no Streamlit.

| Operação | Contrato |
| --- | --- |
| `GET /v1/clientes` | ID e nome fictício para o seletor |
| `GET /v1/clientes/{cliente_id}/painel` | Saldo, receitas, despesas, taxa de poupança, evolução mensal, categorias, recorrentes e despesas essenciais. Aceita `inicio` e `fim` ISO inclusivos, ambos opcionais. |
| `GET /v1/clientes/{cliente_id}/categoria` | Total e contagem por categoria no recorte informado |
| `GET /v1/clientes/{cliente_id}/compromissos` | Metas e resumo das dívidas do cadastro atual |
| `POST /v1/conhecimento` | Recuperação lexical da base educativa, com títulos, textos e fontes |
| `GET /v1/conversas` | Relação de conversas do navegador para o modo, perfil, modelo e opção de planejamento solicitados |
| `POST /v1/conversas` | Cria uma conversa com escopo imutável |
| `GET /v1/conversas/{id}` | Recupera o histórico somente para a sessão proprietária |
| `POST /v1/conversas/{id}/turnos` | Recebe UUID da mensagem e pergunta. Devolve a resposta estruturada do núcleo e eventual aviso de fallback. Reenvie o mesmo UUID após perda da resposta para evitar duplicação. |
| `DELETE /v1/conversas` | Limpa conversas e memória do agente da sessão do navegador, inclusive nos outros perfis e modelos utilizados |

`POST /v1/fluxo` permanece disponível para chamadas sem conversa. O onboarding mantém seu contrato e sua versão anteriores. Cálculos, normalização de categorias, filtragem de datas, validação do agente e recuperação de conhecimento permanecem nos serviços Python. O dashboard exibe valores recebidos e usa Recharts para visualização, com tabelas equivalentes.

## Sessão local e segurança

O navegador chama `/api/local` na mesma origem. O Next.js valida Host, Origin e Fetch Metadata, limita corpos JSON e encaminha apenas as rotas previstas ao FastAPI em loopback. Em chamadas de conversa, o Next.js cria um identificador aleatório em cookie de sessão HttpOnly com SameSite Strict e o transmite ao FastAPI pelo cabeçalho `X-FinGuia-Sessao`. As respostas usam `Cache-Control: no-store`. Essa sessão delimita propriedade em um único processo local. Um cliente nativo autorizado a acessar o loopback deve fornecer seu próprio identificador de sessão e mantê-lo privado.

O FastAPI mantém o histórico em memória. As conversas expiram após duas horas sem acesso, com coleta durante operações de conversa, e desaparecem quando o backend reinicia. Há limites de 12 conversas por sessão, 128 por processo e 40 turnos por conversa. Um turno em andamento bloqueia o envio concorrente nessa conversa e a limpeza da sessão até terminar. O transporte solicita cancelamento quando o navegador desconecta. Uma execução Python já iniciada pode terminar e guardar a resposta para retomada.

O navegador mantém o modo e o ID fictício em `sessionStorage`. As perguntas, respostas e valores financeiros ficam fora do armazenamento do navegador. A memória do agente usa uma thread por conversa, isolada do Streamlit e do Lab. Trocar modo, perfil ou modelo abre outro contexto. Um intervalo explícito pode completar o último pedido de esclarecimento de um comando de período. Outros pedidos ambíguos continuam recebendo esclarecimento do núcleo.

## Uso e validação

Na raiz, ative o ambiente Python e inicie a API.

```powershell
python -m pip install -r requirements.txt
python -m uvicorn api:app --app-dir src --host 127.0.0.1 --port 8000 --no-proxy-headers
```

Em outro terminal, instale e inicie o frontend.

```powershell
cd frontend
npm ci
npm run dev
```

Abra `http://127.0.0.1:3000`. Selecione **Demonstração** e um perfil fictício para ver os indicadores ou use **Visitante** para consultar a base educativa. A configuração de modelo é opcional. **Planejamento supervisionado** requer seleção explícita em Demonstração, um comando `/agente` e um modelo aprovado pela política de capacidade, digest e benchmark. Cada execução reaproveita os guardas do núcleo. Quando o modelo falha, os indicadores determinísticos disponíveis permanecem na resposta.

Se a porta 8000 estiver ocupada, inicie o FastAPI em outra porta de loopback e defina `FINGUIA_API_PORT` no terminal do Next.js e dos testes. O destino continua restrito a `127.0.0.1`.

```powershell
# Na raiz
python -m pytest -m "not integration" -q
# Em frontend/
npm run lint
npm run typecheck
npm run build
$env:FINGUIA_TEST_API = '1'
npm test
```

Os testes no navegador usam Chromium do Playwright ou um canal instalado escolhido em `FINGUIA_BROWSER_CHANNEL`. `FINGUIA_PRODUCTION_TEST=1` roda o build de produção previamente gerado. Para testar o planejamento com Ollama, inicie o serviço local e defina `FINGUIA_TEST_AGENTE` com a tag já instalada de um modelo elegível. O cenário simulado de falha de inferência cobre a conservação dos indicadores.

## Subetapa Meus dados

Desde a etapa 13.4, o frontend usa os contratos pessoais separados de Visitante e Demonstração. O assistente pessoal consulta o conjunto confirmado e aceita completar um comando pendente com um intervalo explícito. Por exemplo, após `/saldo de 2026-01-01 a`, envie `de 2026-01-01 a 2026-01-31`. Limpar a conversa apaga esse contexto e preserva as movimentações. A configuração para servidor compartilhado exige autenticação, autorização, testes de isolamento e política de retenção próprios.

A rodada seguinte da etapa 13 está descrita no [guia de importação e homologação](14-importacao-e-homologacao.md). O laboratório e seus benchmarks continuam pelo fluxo original.
