# FinGuia

Aplicação local de educação financeira em Python e Streamlit. O FinGuia usa serviços determinísticos para calcular indicadores, uma base educativa para consultar conceitos e modelos Ollama para explicações e planejamento quando o usuário escolhe essas rotas.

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
- `/educacao <pergunta>` consulta o modelo local no modo Visitante.
- `/agente <consulta>` permite testar combinações de ferramentas na Demonstração após habilitar o planejamento experimental em uma instalação elegível. O gerenciador considera a capacidade anunciada e o digest avaliado no benchmark. Informe cada recorte com duas datas ISO e valores de aportes como `R$ 1000,00`.

### API local

```powershell
python -m uvicorn api:app --app-dir src --host 127.0.0.1 --port 8000 --no-proxy-headers
```

O contrato OpenAPI está em `http://127.0.0.1:8000/openapi.json`. A API atende Visitante e Demonstração, inclusive sem Ollama. Consulte os endpoints na [documentação da arquitetura local](docs/08-api-e-lab.md).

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
