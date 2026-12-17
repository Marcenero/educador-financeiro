# API local, gerenciador de modelos e FinGuia Lab

## Revisão da branch e das medições

A revisão começou na branch `feat/arquitetura-hibrida`, com HEAD e `main` em `3a59808988333e1909557a001646fcd6b6e1d6c7` e a evolução híbrida presente na árvore de trabalho. O índice estava vazio. Antes de editar o código, os hashes de todos os arquivos listados no manifesto do comparativo coincidiam com os arquivos locais. As contagens recalculadas a partir do JSONL coincidiram com a documentação. O comparativo tem 255 tentativas e o piloto tem 85. Os relatórios originais continuam em `artifacts/benchmark-ollama`.

Os comandos, casos, digests e condições estão no [protocolo do benchmark](07-benchmark-ollama.md). A revisão verifica a reprodução dos agregados históricos. A reprodução daquele estado de código exige a árvore de trabalho identificada pelo manifesto, pois o SHA do Git sozinho representa o ancestral comum. A latência varia com a máquina, a carga e o cache.

A revisão dos candidatos a versionamento encontrou somente o exemplo de configuração `.env.example` entre os nomes pesquisados de configuração sensível. A varredura por formatos comuns de tokens e chaves privadas teve zero correspondências. As bases do repositório e o CSV de exemplo são fixtures de demonstração. `.env`, segredos do Streamlit, `venv/`, `.venv/`, logs e artefatos brutos estão ignorados. A revisão de padrões cobre os arquivos elegíveis da árvore de trabalho e tem alcance limitado aos formatos pesquisados.

## Recomendação de modelos

`modelos_locais.py` mantém a estimativa de RAM, VRAM e disco do catálogo e ordena instalações compatíveis pela evidência de execução híbrida. O Llama 3.2 3B ocupa a primeira posição entre os modelos avaliados quando instalado com o digest medido e compatível com os recursos detectados. O comparativo de origem usa Ollama 0.40.22, GGUF Q4_K_M, contexto 4096 e temperatura zero. A seleção manual continua disponível para outras tags locais, inclusive fora do catálogo. A lista de recomendações inclui sugestões de catálogo para instalação manual e identifica quando há evidência correspondente ao digest instalado.

Para liberar a opção experimental de agente, a instalação precisa ter digest conhecido, suporte anunciado a geração e ferramentas e pelo menos dois terços dos argumentos esperados corretos no conjunto medido. Esse é um critério de triagem local. O Llama atingiu 15/21, o Qwen 12/21 e o Phi 0/21. O usuário precisa ativar a opção ao aplicar o modelo no Streamlit ou indicá-la no pedido HTTP. A consulta de planejamento revalida o inventário e as capacidades. O usuário também pode escolher a execução sem LLM. O download existente no Streamlit exige confirmação manual. A API oferece somente consulta ao catálogo e ao inventário.

## Fronteiras das interfaces

| Módulo | Responsabilidade compartilhada |
| --- | --- |
| `fluxo.py` e `roteamento.py` | Contratos Pydantic, roteamento determinístico e orquestração LangGraph |
| `servicos/`, `data_loader.py` e `importacao.py` | Cálculos, fixtures sintéticas e validação de arquivos |
| `agent.py`, `memoria.py` e `ferramentas/` | Planejamento LangChain, validação de argumentos e escopo por perfil |
| `modelos_locais.py` | Inventário local, estimativa de recursos, evidência e política experimental |
| `app.py` e `interface_*.py` | Widgets, estado e memória de sessão, importação pessoal e apresentação no Streamlit |
| `api.py` | Contrato HTTP, seleção de modelo por pedido e delegação ao fluxo compartilhado |

O acoplamento principal do Streamlit está no estado de sessão, nas interações de upload e na apresentação do chat. O cálculo e o roteamento já passam por funções Python independentes de widgets. O FastAPI cria o contexto de execução a partir de dados validados no servidor. Ambos delegam a execução ao mesmo `executar_fluxo`.

## Contrato HTTP inicial

```powershell
python -m uvicorn api:app --app-dir src --host 127.0.0.1 --port 8000 --no-proxy-headers
Invoke-RestMethod http://127.0.0.1:8000/v1/fluxo -Method Post -ContentType 'application/json' -Body '{"modo":"demonstracao","cliente_id":"CLI-0001","pergunta":"/saldo"}'
```

| Método e rota | Retorno |
| --- | --- |
| `GET /openapi.json` | Especificação OpenAPI com os tipos de entrada e saída |
| `GET /v1/diagnostico` | Disponibilidade do Ollama e contagem de modelos locais |
| `GET /v1/hardware` | RAM disponível, disco livre, CPUs e VRAM quando detectável |
| `GET /v1/modelos` | Catálogo estimado e inventário local com digest, quantização e capacidades anunciadas |
| `GET /v1/recomendacoes` | Sugestões segundo os recursos, a instalação e a evidência medida |
| `GET /v1/onboarding` | Estado do Ollama e inventário, com diagnóstico, recomendação e revalidação de modelo opcionais |
| `POST /v1/fluxo` | Resposta tipada do fluxo nos modos Visitante e Demonstração |

O frontend Next.js consulta o onboarding por uma rota local de mesma origem. As opções de diagnóstico e revalidação estão no [guia da etapa 12](12-frontend-e-onboarding.md).

Os contratos de dashboard, base educativa e conversas HTTP estão no [guia da etapa 13](13-dashboard-e-assistente.md).

Os contratos de importação pessoal, transações e simuladores estão no [guia de importação e homologação](14-importacao-e-homologacao.md).

O pedido aceita `modelo` e `agente_experimental` opcionais. Omitir o modelo usa o fluxo determinístico sem consultar o Ollama. Uma seleção explícita recebe HTTP 503 se o inventário local estiver indisponível e HTTP 409 se a instalação for incompatível, estiver ausente ou falhar no critério experimental. Erros de contrato recebem HTTP 422. Os estados de domínio, como bloqueio e pedido de esclarecimento, fazem parte da resposta do fluxo.

A API serve o esquema como JSON local e usa os modelos de resposta na geração do contrato. Os testes usam o cliente ASGI e simulam o Ollama. [Modelos de resposta FastAPI](https://fastapi.tiangolo.com/tutorial/response-model/) · [TestClient](https://fastapi.tiangolo.com/tutorial/testing/)

O servidor é para uso local, sem autenticação multiusuário. A configuração documentada usa loopback e desativa cabeçalhos de proxy. O aplicativo verifica a origem da conexão e o Host. O endpoint de execução é sem estado de conversa e desativa auditoria de interação e tracing. A API mantém as importações em memória em sessões independentes do Streamlit. Cada acesso pessoal exige a credencial emitida pelo FastAPI e o segredo do navegador gerado pelo Next.js. Um processo local com acesso à API pode consultar todas as fixtures sintéticas.

## FinGuia Lab

O laboratório já tem um ponto de entrada Streamlit próprio. Ele usa os serviços Python no mesmo processo e compartilha o motor de benchmark com a CLI. A aplicação original mantém os três modos, incluindo a importação pessoal. O contrato HTTP fica disponível para interfaces futuras. [Guia do FinGuia Lab](09-finguia-lab.md)

## Melhorias metodológicas futuras

- Preservar uma revisão identificável ou um snapshot sanitizado do código medido, além do manifesto de dependências, digests, configuração do runner e hashes das fixtures.
- Alternar a ordem dos modelos, aumentar as repetições e medir carga fria e quente por estratégia. Registrar cache e aquecimento, informar dispersão e separar o p95 de sucessos do p95 de todas as tentativas. O p95 da sonda atual tem três observações por regime.
- Amostrar memória durante o processamento, distinguindo pico do runner, uso da GPU inteira e estado ocioso. O comparativo atual usa fotografias após cada tentativa.
- Ampliar famílias de cenários e acrescentar verificação explícita de plano completo, chamadas extras, rejeição de argumentos e escopo nos turnos encadeados. As estratégias atuais compartilham cenários e parte da implementação.
- Avaliar fidelidade semântica e clareza das explicações com revisão humana cega por pelo menos dois avaliadores. A validação determinística continua responsável por números, seleção e argumentos de ferramentas.
- Reavaliar as permissões experimentais quando mudar o Ollama, o digest, o prompt, as ferramentas ou o contexto. A correspondência do digest sozinha não controla essas fontes de variação.
