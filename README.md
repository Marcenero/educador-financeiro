# FinGuia

Aplicação local de educação financeira. O FinGuia usa serviços determinísticos em Python para calcular indicadores, uma base educativa para consultar conceitos e modelos Ollama opcionais. O frontend Next.js oferece configuração local, dashboard de demonstração e assistente conversacional. A aplicação Streamlit segue disponível.

## Começar

Execute na raiz do repositório com Python 3.11 ou 3.12.

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
python -m streamlit run src/app.py
```

Use `python -m venv .venv` se o instalador do Python não incluiu o launcher `py`. Se a `.venv` existente estiver quebrada, crie um ambiente novo em `venv` e ative `.\venv\Scripts\Activate.ps1`. A configuração em `.env` é opcional para as rotas offline. Em Linux ou macOS, ative o ambiente com `source .venv/bin/activate` e copie o exemplo com `test -f .env || cp .env.example .env`.

### Modos de utilização

| Modo | O que você pode fazer |
| --- | --- |
| Demonstração | Consultar transações, categorias, despesas recorrentes, evolução mensal, metas e dívidas de três clientes sintéticos. |
| Meus dados | Importar movimentações de CSV ou XLSX, revisar o mapeamento e a prévia, confirmar a análise e apagar o conteúdo da sessão. Painéis e chat usam exclusivamente o arquivo confirmado. |
| Visitante | Consultar conceitos com fontes e simular o aporte mensal necessário para uma meta. |

Experimente `/saldo`, `/resumo`, `/receitas`, `/despesas`, `/categorias`, `/recorrentes`, `/comparar`, `/maiores` ou `/essenciais`. Acrescente um intervalo inclusivo quando necessário, por exemplo `/categoria "alimentação" de 2026-01-01 a 2026-01-31`. Na Demonstração, use também `/metas`, `/dividas` e `/divida-taxa`. O modo Visitante aceita perguntas como “O que é liquidez?” e “O que são juros compostos?”.

Para importar, use o [CSV de exemplo](dados/exemplo_importacao.csv) ou um arquivo com até 5 MiB, 10 mil movimentações e 30 colunas. Mapeie data e valor e, se disponível, tipo, descrição, categoria, recorrência, essencialidade e forma de pagamento. O XLSX usa a primeira aba e exige células com valores. O CSV aceita vírgula, ponto e vírgula ou tabulação como separador. As datas podem ser `AAAA-MM-DD` ou `DD/MM/AAAA`. Quando o tipo não é mapeado, o sinal determina entrada ou saída. A tela mostra os erros antes de confirmar.

### Ollama opcional

Abra o Ollama ou execute `ollama serve`. No FinGuia, abra **Modelos locais**, consulte os instalados e selecione um modelo. A mesma seção mostra os recursos da máquina e permite baixar uma tag do catálogo ou uma tag local compatível, com confirmação e progresso. Use um servidor em loopback, como `http://localhost:11434`.

- `/explicar saldo` acrescenta uma explicação ao indicador calculado na Demonstração.
- `/educacao <pergunta>` consulta a base educativa local e cita as fontes recuperadas.
- `/agente <consulta>` permite testar combinações de ferramentas na Demonstração após habilitar o planejamento experimental em uma instalação elegível. O gerenciador considera a capacidade anunciada e o digest avaliado no benchmark. Informe cada recorte com duas datas ISO e valores de aportes como `R$ 1000,00`.

### API local

```powershell
python -m uvicorn api:app --app-dir src --host 127.0.0.1 --port 8000 --no-proxy-headers
```

O contrato OpenAPI está em `http://127.0.0.1:8000/openapi.json`. A API atende Visitante e Demonstração, inclusive sem Ollama. Consulte os endpoints na [documentação da arquitetura local](docs/08-api-e-lab.md).

### Frontend Next.js

A identidade da etapa 11 foi aprovada. O frontend independente em `frontend/` tem onboarding adaptativo, dashboard com perfis sintéticos e assistente conversacional nos modos Visitante e Demonstração. O diagnóstico consulta o ambiente real, com modelos Ollama opcionais e temas claro, escuro e automático.

Inicie a API local com o comando acima. Em outro terminal, use Node.js 20.9 ou superior para instalar e iniciar o frontend.

```powershell
cd frontend
npm ci
npm run dev
```

Abra `http://127.0.0.1:3000`. O navegador consulta o Next.js na mesma origem e o Next.js encaminha as consultas de ambiente ao FastAPI em loopback. Tema, modelo preferido e conclusão do onboarding ficam neste navegador, sem dados financeiros ou credenciais. As configurações permitem revisar o modelo ou refazer o onboarding. Se quiser instalar modelos, use o Ollama manualmente.

Use `npm run lint`, `npm run typecheck`, `npm run build` e `npm test` para validar o frontend. Os comandos de produção, os requisitos dos testes de navegador, a estrutura e o escopo restante estão no [guia da etapa 12](docs/12-frontend-e-onboarding.md).

No modo **Demonstração**, escolha um perfil sintético e um período para consultar os valores calculados pelo Python. No **Assistente**, faça uma pergunta em português ou use comandos como `/saldo` e `/comparar`. As conversas ficam na memória da API local, com opção de retomada e limpeza por sessão. O planejamento experimental requer opção explícita e um modelo elegível. Veja os contratos, limites e comandos de teste no [guia da etapa 13](docs/13-dashboard-e-assistente.md).

Em **Meus dados**, selecione um CSV ou XLSX, mapeie as colunas, revise a prévia e confirme. O conjunto fica em memória na sessão local e alimenta a visão geral, as transações, o orçamento realizado e o assistente determinístico. O menu também oferece simuladores, metas e dívidas de demonstração e busca educativa. Veja o [ciclo de vida dos dados pessoais e a homologação](docs/14-importacao-e-homologacao.md).

Para testar sem dados reais, use [o CSV sintético](dados/exemplo_importacao.csv). No frontend, o rascunho dura 15 minutos. Trocar de modo mantém os dados confirmados e a conversa por até 30 minutos de inatividade ou quatro horas no total. Para apagar antes, abra **Meus dados → Remover dados pessoais → Confirmar remoção**. As abas do mesmo navegador compartilham a sessão local.

### Categorização de transações

Com as dependências de `requirements.txt` instaladas, abra **Meus dados** e valide o arquivo. Para testar as sugestões com o CSV sintético, escolha **Sem coluna** no campo Categoria. Se você mapear essa coluna, a aplicação preservará os valores preenchidos. Use **Somente para revisão** para localizar ambiguidades. Salve as correções e confirme a importação para atualizar o dashboard.

O categorizador usa regras e RapidFuzz localmente. As correções ficam na sessão. Para comparar sete estratégias com dados sintéticos, abra **FinGuia Lab → Classificadores** ou execute `python scripts/avaliar_categorias.py`. Consulte a [metodologia e os resultados da etapa 14](docs/15-categorizacao.md).

### Etapa 15 · Perguntas financeiras

No Assistente, experimente “Receitas e despesas em janeiro de 2026” e depois “E saldo no mesmo período?”. Para comparar dois recortes, use “Compare os gastos em janeiro de 2026 com fevereiro de 2026”. Se faltar o ano, use **Completar pergunta** e edite o texto. O servidor valida a intenção, os parâmetros e a completude dos resultados. **Meus dados** continua local e sem LLM.

Em **FinGuia Lab → Intenções** ou com `python scripts/avaliar_intencoes.py`, compare sete estratégias usando apenas perguntas sintéticas. As regras acertaram 43 de 44 intenções no teste. O [relatório técnico](docs/16-roteamento.md) detalha as limitações e os valores que ficaram sem resposta.

### Etapa 16 · Recuperação educativa

Experimente “Como funciona a capitalização composta?” no Assistente ou “Perda de poder de compra” na Base educativa. A busca lexical ampliada usa SQLite FTS5 e funciona sem Ollama. As respostas mostram os textos locais e suas fontes. Quando faltam evidências, reformule a pergunta.

Em **FinGuia Lab → Recuperação**, compare os rankings sobre perguntas sintéticas. Execute `python scripts/avaliar_recuperacao.py` para registrar a avaliação offline. A opção `--ollama` inclui busca semântica e híbrida quando o EmbeddingGemma 300M já está instalado. Consulte os [resultados e limites da etapa 16](docs/17-recuperacao.md).

### Etapa 17 · Planejamento com revisão

No Assistente Next.js, em **Demonstração**, envie `/plano meta de 1200`, depois `100`, `corrigir guardado 200` e `4 meses`. Confira a interpretação e selecione **Confirmar plano**. O simulador calcula R$ 250,00 por mês sem rentabilidade. Experimente também `/plano orçamento e dívidas` e `prioridade dívidas`. Use **Cancelar plano** para descartar o rascunho.

O planejamento interativo funciona offline. **Meus dados** aceita indicadores, orçamento, comparações e simulações sem usar LLM. Em Demonstração, com modelo elegível e ativação explícita, `/plano-ia metas e dívidas` habilita o experimento de ordenação com ferramentas autorizadas.

No **FinGuia Lab → Planejamento**, selecione cenários, interaja com o grafo e compare resultados. Pela CLI, use `python scripts/avaliar_planejamento.py`. O [relatório da etapa 17](docs/18-planejamento.md) apresenta a metodologia, o contrato de retomada e os limites dos experimentos com modelos locais.

### FinGuia Lab

Em outro terminal, inicie o laboratório em uma porta própria.

```powershell
python -m streamlit run src/lab.py --server.address 127.0.0.1 --server.port 8502
```

O Lab usa clientes sintéticos para comparar estratégias no Playground, executar benchmarks com cancelamento, inspecionar os nós observados do fluxo e analisar relatórios anteriores. Consultas determinísticas e histórico funcionam com o Ollama desligado. A interface principal pode continuar em `8501` e a API em `8000`. [Guia do FinGuia Lab](docs/09-finguia-lab.md)

## Como o código funciona

| Módulo | Responsabilidade |
| --- | --- |
| `src/fluxo.py` e `src/roteamento.py` | Validar a solicitação com Pydantic, escolher a rota com regras explícitas e executar os nós do LangGraph. |
| `src/servicos/` e `src/data_loader.py` | Carregar dados sintéticos e executar cálculos determinísticos compartilhados pelo chat e pelas ferramentas. |
| `src/conhecimento.py` | Recuperar artigos educativos em SQLite FTS5/BM25, com citações das fontes. |
| `src/agent.py`, `src/ferramentas/` e `src/memoria.py` | Executar o planejamento LangChain, prender ferramentas ao perfil, verificar argumentos e limitar a memória por sessão, perfil e modelo. |
| `src/modelos_locais.py` e `src/model_config.py` | Consultar hardware e catálogo, operar a API do Ollama e configurar a inferência. |
| `src/importacao.py` e `src/interface_pessoal.py` | Validar arquivos e movimentações, obter confirmação e exibir os indicadores da sessão. |
| `src/auditoria.py` e `scripts/medir_metricas.py` | Medir a rota, a duração e as chamadas de modelo, com avaliação reproduzível em dados sintéticos. |

O modo Meus dados mantém transações em memória da sessão do navegador e executa a análise em Python. A auditoria grava metadados em `logs/interacoes.jsonl`. O conteúdo só é registrável nos modos sintético e educativo mediante configuração. O tracing LangSmith fica desligado por padrão e é explicitamente desativado no modo pessoal. O seletor de clientes fictícios é um recurso de demonstração. Autenticação, persistência pessoal e acesso compartilhado são etapas posteriores.

## Testes e avaliação

```powershell
python -m pytest -m "not integration"
python -m pytest -m "not integration" --cov=src --cov-report=term-missing
python scripts/medir_metricas.py --repeticoes 3
```

Para testar uma instalação real do Ollama, execute o diagnóstico, a suíte de integração e a avaliação da tag instalada.

```powershell
python scripts/diagnostico_ollama.py
python -m pytest -m integration
python scripts/medir_metricas.py --modelo qwen3:4b-instruct
```

O benchmark opcional verifica se a tag está instalada e usa o suporte anunciado pelo servidor. Consulte o [guia técnico e roadmap](docs/06-arquitetura-hibrida.md) para estudar as rotas, os limites de privacidade, o catálogo justificado e as próximas etapas. A [metodologia e os resultados](docs/04-metricas.md) registram as condições das medições. Os documentos de [agente](docs/01-documentacao-agente.md), [base de conhecimento](docs/02-base-conhecimento.md), [prompts](docs/03-prompts.md) e [pitch](docs/05-pitch.md) descrevem o MVP original.
