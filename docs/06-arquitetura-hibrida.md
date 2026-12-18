# FinGuia híbrido — guia técnico e roadmap

## Auditoria inicial

A revisão começou em `3a59808`, com a árvore de trabalho limpa. O MVP já tinha serviços Pandas, dados sintéticos em CSV/JSON, validação Pydantic, ferramentas LangChain vinculadas ao cliente, Tool Calling via ChatOllama, agente com checkpointer LangGraph, segurança de entrada e saída e auditoria JSONL. O Streamlit enviava as perguntas ao agente, inclusive quando um serviço Python conseguia respondê-las sozinho.

| Constatação | Correção nesta etapa |
| --- | --- |
| A ferramenta de recorrências lia datas inexistentes no seu escopo. | A ferramenta aceita datas opcionais e repassa o recorte ao serviço. |
| A consulta de categoria calculava o período e o descartava. | O resultado inclui o período observado, com campos vazios quando o recorte não tem registros. |
| O diagnóstico do Ollama importava de `src` sem preparar o caminho. | O script pode ser executado a partir da raiz, verifica a tag exata e informa indisponibilidade do servidor. |
| A variável de auditoria no exemplo tinha sufixo incorreto. | `AUDITORIA_INCLUIR_CONTEUDO=false` está no exemplo e é o padrão. |
| As dependências estavam sem versões. O ambiente já tinha `pytest-cov`, ausente do manifesto. | Versões diretas fixadas e cobertura declarada. A suíte inicial rodou com Python 3.11.9 e os pacotes da `.venv`, cujo lançador apontava para um executável ausente. |
| A extração retrocedia por todo o histórico para encontrar uma resposta. | A resposta precisa pertencer ao turno corrente. Chamadas diretas sem sessão usam checkpoints efêmeros. |
| O histórico completo entrava no contexto. | A memória do agente guarda até dois pares de pergunta e resposta por sessão, perfil e modelo efetivo. Se uma mensagem excede 800 caracteres, o contexto daquela conversa é reiniciado para evitar recortes ou referências incompletos. O cache comporta 128 conversas e o app mostra até 12 mensagens. |
| A avaliação buscava trechos de números no texto e podia excluir falhas do denominador. | O avaliador compara campos estruturados, status, rota, fontes e argumentos. Toda execução prevista entra no denominador. |
| O filtro educativo de produtos lia `caategoria`. | Os resultados passam a incluir a categoria do catálogo. |

## O caminho de uma consulta

```mermaid
flowchart TD
    UI[Streamlit ou Next.js via FastAPI] --> V[Validação Pydantic e de perfil]
    V --> I[Interpretação e extração local]
    I --> R{Validar escopo e escolher estratégia}
    R --> D[Serviços Python]
    R --> K[Base educativa FTS5]
    R --> C[Esclarecimento ou bloqueio]
    R --> P[Calcular indicadores agregados]
    R --> E[Modelo educativo local]
    R --> A[Agente de planejamento LangChain]
    P --> Q{Indicadores completos?}
    Q -->|Sim| E
    Q -->|Não| O
    A --> T[Ferramentas vinculadas ao perfil]
    T --> O[Formatação e validação]
    D --> B[Conferir subconsultas e fontes]
    B --> O
    K --> O
    C --> O
    E --> O
    O --> F[Resposta e auditoria]
```

1. **Contrato e roteamento.** `Solicitacao` valida modo e perfil. `ParametrosConsulta` valida datas, ordem e compatibilidade com a operação. As regras em `roteamento.py` exigem correspondência da pergunta inteira. Compare `Quanto gastei com alimentação?` com `Quanto gastei com alimentação em janeiro?`. A primeira pode ser atendida diretamente. A segunda solicita o ano para preservar o recorte.
2. **Cálculo.** As funções em `servicos/` filtram o período e agregam transações com Pandas. O saldo é a diferença entre entradas e saídas. A comparação mensal usa o mesmo recorte e os meses da série. As despesas recorrentes dependem do marcador fornecido nos dados. Metas e dívidas leem os cadastros sintéticos correspondentes.
3. **Recuperação.** `recuperacao.py` normaliza conceitos e consulta os seis artigos de `conhecimento.py` com SQLite FTS5 em memória e BM25. A resposta entrega a explicação preparada e a fonte. Se faltar FTS5, a busca usa os termos cadastrados. [Documentação do SQLite FTS5](https://sqlite.org/fts5.html)
4. **Explicação direta.** `/explicar saldo` envia apenas os indicadores agregados sintéticos ao modelo. A validação rejeita dígitos, URLs e saídas inadequadas no complemento. O cálculo formatado continua disponível em caso de falha do modelo.
5. **Planejamento.** `/agente` exige Demonstração e suporte a ferramentas anunciado pelo servidor. O middleware confere os argumentos de recorte e categoria com base no texto atual. Datas inválidas e referências como “no mesmo período” pedem uma reformulação explícita antes de chamar o modelo. A interface mostra retornos verificáveis com fonte e escopo. Um resultado de fevereiro da mesma ferramenta deixa visível a falha de janeiro. O `cliente_id` é capturado pelo código ao montar as ferramentas. O limite por execução é de oito chamadas de modelo e oito de ferramenta. A qualidade da seleção de ferramentas e a cobertura de todas as partes da intenção ainda precisam ser medidas por modelo.
6. **Observabilidade.** `Resposta` conserva dados estruturados e metadados. A auditoria JSONL registra rota, duração, status, fontes e quantidade de chamadas contadas por callback. LangSmith é opcional em demonstração e educação. O fluxo pessoal executa com tracing desativado. [Controle programático de tracing](https://docs.langchain.com/langsmith/trace-without-env-vars)

## Importação e isolamento

`importacao.py` lê CSV com o parser da biblioteca padrão e XLSX com OpenPyXL em modo de leitura. O ZIP tem limites de tamanho expandido e quantidade de partes. DefusedXML complementa a leitura de XML. Pydantic verifica cada movimentação, enquanto Pandas fornece a prévia e as tabelas usadas nos serviços. O valor monetário é normalizado primeiro com `Decimal` e converte ao formato numérico esperado pelos serviços existentes.

O importador opera na primeira aba de XLSX e exige valores em vez de fórmulas. Um valor ambíguo como `1.234` exige correção para `1234` ou `1.234,00`. Quando o campo Tipo está mapeado, cada linha precisa preenchê-lo. Sem esse mapeamento, o sinal indica entrada ou saída. Linhas inválidas bloqueiam a confirmação do lote.

O modo pessoal mantém a prévia e, após confirmação, o DataFrame em `st.session_state` no backend do Streamlit. O arquivo bruto fica no gerenciador de uploads em memória. Confirmar, remover ou sair do modo pessoal descarta o upload pendente e a prévia. **Remover dados e conversa** também limpa a tabela aprovada e o histórico pessoal. O descarte dos bytes usa o gerenciador da versão de Streamlit fixada em `requirements.txt` e tem teste de regressão. Os painéis e o chat pessoal consultam somente o DataFrame da sessão. A auditoria grava metadados sem texto ou identificador de sessão. A configuração padrão do Streamlit usa loopback e desativa as estatísticas de uso. Para uso compartilhado, a etapa de produção deve introduzir autenticação, autorização, retenção e testes de isolamento entre contas. [Armazenamento de uploads no Streamlit](https://docs.streamlit.io/knowledge-base/using-streamlit/where-file-uploader-store-when-deleted)

Os checkpoints do agente usam uma chave efêmera em cada execução e são removidos ao fim, inclusive em falhas. Apenas o texto de turnos bem-sucedidos entra na memória entre chamadas, sem as mensagens de ferramentas. O recorte de 800 caracteres se aplica ao histórico entre chamadas. A execução atual recebe a pergunta e a sequência de ferramentas completas. As rotas determinísticas e educativas do fluxo trabalham com a solicitação atual. A interface mantém o próprio histórico de exibição.

## Catálogo Ollama

Pesos aproximados em GB decimais. Os intervalos refletem variantes de execução do registro. RAM e VRAM de `modelos_locais.py` são estimativas do aplicativo para texto com janela configurada próxima de 4 mil tokens. A recomendação exige folga de disco de 2 GB para novos downloads e considera RAM disponível ou a memória livre de uma GPU detectada. A ordenação prioriza modelos instalados e de menor tamanho. A medição de VRAM livre usa `nvidia-smi`. Para as demais GPUs, a recomendação usa RAM quando a VRAM está indisponível.

| Tag confirmada | Peso aproximado | Capacidades declaradas e observações |
| --- | --- | --- |
| [llama3.2:1b](https://ollama.com/library/llama3.2:1b) | 1,3 GB | Texto e ferramentas. Validar consultas simples. |
| [llama3.2:3b](https://ollama.com/library/llama3.2:3b) | 2,0 GB | Texto e ferramentas. Validar argumentos por modelo. |
| [llama3.1:8b](https://ollama.com/library/llama3.1:8b) | 4,9 GB | Texto e ferramentas. |
| [granite4:3b](https://ollama.com/library/granite4:3b) | 2,1 GB | Texto e ferramentas, variante densa. |
| [phi4-mini:3.8b](https://ollama.com/library/phi4-mini) | 2,5 GB | Texto e ferramentas. Ollama 0.5.13 ou superior. |
| [qwen3:4b-instruct](https://ollama.com/library/qwen3/tags) | 2,5 GB | Texto e ferramentas. Tag Instruct 2507 com contexto de 256K anunciado. |
| [qwen3.5:4b](https://ollama.com/library/qwen3.5) | 3,3–4,0 GB | Texto, visão, ferramentas e thinking. |
| [qwen3.5:9b](https://ollama.com/library/qwen3.5) | 6,6–7,6 GB | Texto, visão, ferramentas e thinking. |
| [ministral-3:3b](https://ollama.com/library/ministral-3) | 3,0 GB | Texto, visão e ferramentas. Ollama 0.13.1 ou superior. |
| [ministral-3:8b](https://ollama.com/library/ministral-3) | 6,0 GB | Texto, visão e ferramentas. Ollama 0.13.1 ou superior. |
| [ministral-3:14b](https://ollama.com/library/ministral-3) | 9,1 GB | Texto, visão e ferramentas. Ollama 0.13.1 ou superior. |
| [mistral:7b](https://ollama.com/library/mistral) | 4,4 GB | Texto e ferramentas. A ficha da versão 0.3 documenta chamadas no modo raw, então confira a capacidade da instalação. |
| [gemma4:e4b](https://ollama.com/library/gemma4/tags) | 6,6–9,5 GB | Texto, visão, áudio, ferramentas e thinking anunciados para a família e variante. |
| [gemma4:12b](https://ollama.com/library/gemma4/tags) | 7,7–8,0 GB | Texto, visão, ferramentas e thinking. |
| [gpt-oss:20b](https://ollama.com/library/gpt-oss) | 14 GB | Texto, ferramentas e thinking. O cliente usa esforço baixo. |

A aplicação usa texto e ferramentas. Os metadados de visão, áudio e thinking descrevem as opções do modelo. O gerenciador consulta `/api/tags`, verifica `/api/show` para a variante selecionada e usa o stream de `/api/pull` após confirmação. As capacidades anunciadas dão acesso à rota correspondente. O benchmark opcional mede a execução em cada ambiente. [Referência da API do Ollama](https://docs.ollama.com/api/tags) · [Download com progresso](https://docs.ollama.com/api/pull) · [Configuração de thinking](https://docs.ollama.com/capabilities/thinking)

## Roadmap

1. **Categorização revisável.** A etapa 14 entrega sugestões locais e revisão por sessão. Ampliar os cenários sintéticos, separar períodos e avaliar rejeição de classes desconhecidas antes de promover um modelo supervisionado.
2. **RAG incremental.** A etapa 16 compara a base versionada com BM25, expansão lexical, vetores locais e fusão de rankings. Ampliar as perguntas difíceis e os testes de abstenção antes de promover a busca híbrida. Reavaliar FAISS ou Chroma se o acervo crescer.
3. **Dados e privacidade.** Priorizar autenticação e isolamento antes de oferecer persistência ou importação compartilhada. Definir esquemas separados para metas e dívidas pessoais. Medir uso de memória e arquivo em diferentes ambientes. Para uma explicação de dados pessoais, avaliar consentimento por solicitação, envio somente de agregados e testes de ausência de conteúdo em tracing e logs.
4. **Avaliação.** Ampliar casos com meses, categorias, perguntas compostas, argumentos inválidos e retomada de sessão. Medir latência em inicialização e uso contínuo, por tag e hardware. Calibrar LLM-as-a-Judge para clareza e fidelidade educativa em amostra sintética avaliada por dois revisores. Usar conjunto separado de calibração, medir concordância por critério e revisar divergências. Cálculos, argumentos e isolamento continuam com validação determinística. Braintrust pode ser avaliado como alternativa de experimentação quando a suíte local exigir colaboração. [Experimentos no Braintrust](https://docs.braintrust.dev/evaluate)

### Etapa 11 · Identidade visual, experiência e Design System

A [etapa 11](10-etapa-11-identidade-e-ux.md) foi concluída com a aprovação da identidade azul pastel. O [Design System](../design-system/finguia/MASTER.md) registra os tokens, componentes e regras por página.

### Etapa 12 · Frontend Next.js e onboarding adaptativo

O [frontend](12-frontend-e-onboarding.md) usa as sondas e o inventário do FastAPI para orientar a configuração em modo Visitante, com Ollama opcional e preferências no navegador.

### Etapa 13 · Funcionalidades financeiras e assistente

**Concluída no escopo local e determinístico em 17/12/2026.** O frontend usa uma sessão pessoal em memória do FastAPI, independente do Streamlit. Edição de lançamentos, persistência e cadastros pessoais aguardam a etapa de armazenamento seguro.

1. **13.1 Contratos locais.** Perfis sintéticos, agregados financeiros, busca educativa e sessões HTTP de conversa.
2. **13.2 Visão geral.** Dashboard de Demonstração com filtros, números calculados no Python, gráficos e tabelas.
3. **13.3 Assistente.** Conversas em Visitante e Demonstração, respostas estruturadas, fallback e planejamento supervisionado por escolha explícita.
4. **13.4 Meus dados.** Importação CSV/XLSX com sessão pessoal em memória, mapeamento, prévia, confirmação e remoção.
5. **13.5 Transações e complementos.** Listagem paginada, dashboard pessoal, orçamento realizado, simuladores, cadastros sintéticos e busca educativa.
6. **13.6 Homologação integrada.** Validação com arquivos sintéticos, incluindo isolamento, expiração, descarte entre abas e continuidade dos filtros temporais no assistente. Os testes opcionais com Ollama real ficam fora da homologação offline.

[Dashboard e assistente](13-dashboard-e-assistente.md) · [Importação, privacidade e homologação](14-importacao-e-homologacao.md)

### Etapa 14 · Categorização inteligente de transações

O fluxo de importação oferece [regras e similaridade com revisão](15-categorizacao.md). A correção manual tem prioridade sobre a categoria do arquivo e as previsões. A confirmação atualiza os indicadores da sessão. O Lab compara sete estratégias em corpus sintético versionado, separado dos benchmarks de Ollama. Na primeira avaliação, a combinação de regras e RapidFuzz cobriu 35 dos 71 casos de teste e respeitou os oito casos de abstenção esperada. Os classificadores supervisionados continuam experimentais.

### Etapa 15 · Roteamento e contratos estruturados

O [roteador local](16-roteamento.md) preserva os serviços financeiros, explicita pedidos de esclarecimento e confere o resultado antes da formatação. O Lab compara regras e classificadores em famílias de perguntas sintéticas. A seleção automática por modelos estatísticos continua experimental. O planejamento complexo e a execução supervisionada aprofundada ficam para a etapa 17.

### Etapa 16 · Recuperação semântica e híbrida

A [avaliação de recuperação](17-recuperacao.md) registrou Recall@2 de 73,91% com expansão lexical e 82,61% com fusão. A aplicação usa a primeira por padrão. O Lab permite avaliar o custo do EmbeddingGemma e a divisão por frases. As respostas educativas reproduzem artigos com fontes validadas. A síntese generativa fica pendente de uma necessidade demonstrada e de avaliação de fidelidade.

### Etapa 17 · Planejamento supervisionado e diálogos

O [planejador interativo](18-planejamento.md) reutiliza o roteamento, os serviços determinísticos e o escopo das conversas HTTP. O LangGraph interrompe o diálogo para coletar dados e confirmar o plano. O servidor valida a revisão e retoma o checkpoint em memória. O Lab mede estratégias sobre cenários sintéticos. A geração local de planos simbólicos permanece experimental na Demonstração e no laboratório. Próximos experimentos devem ampliar as famílias de diálogos, os perfis e a avaliação de correções em linguagem livre.

### Integrações possíveis

| Tecnologia | Aplicação e decisão neste momento |
| --- | --- |
| [MCP](https://modelcontextprotocol.io/docs/getting-started/intro) | Expor base educativa e simuladores como ferramentas de leitura se outro cliente precisar consumi-los. Escopos autenticados são pré-requisito para dados pessoais. |
| [Structured Outputs e Pydantic](https://docs.langchain.com/oss/python/langchain/structured-output) | Já há validação Pydantic nas fronteiras Python. Validar planos restritos ou resultados de categorização com schemas quando a integração escolhida der suporte. |
| [FastAPI](https://fastapi.tiangolo.com/features/) | Prioridade quando surgir um segundo cliente. Reutilizar contratos e serviços atrás de endpoints autenticados e versionados. |
| [Deep Agents](https://docs.langchain.com/oss/python/deepagents/overview) | Considerar para pesquisa educativa longa, com etapas e revisão. O grafo atual cobre a orquestração dos fluxos curtos. |
| [Google ADK](https://adk.dev/) e [OpenAI Agents SDK](https://openai.github.io/openai-agents-python/) | Avaliar como alternativas de orquestração em protótipos sintéticos, caso exista demanda por integração com os respectivos ecossistemas. Comparar confiabilidade, latência e fronteiras de dados antes de escolher. |
| [CrewAI](https://docs.crewai.com/en/introduction) | Avaliar quando um fluxo de produção de conteúdo justificar papéis de pesquisa e revisão independentes. |
| [WhatsApp](https://developers.facebook.com/documentation/business-messaging/whatsapp/about-the-platform), [Slack](https://docs.slack.dev/apis/events-api/) e [Microsoft Teams](https://learn.microsoft.com/en-us/microsoftteams/platform/overview) | Começar com um canal educativo. Usar adaptadores para eventos e configurar identidade, consentimento e escopos antes de qualquer consulta pessoal. |

## Arquivos desta etapa

| Área | Criados | Modificados |
| --- | --- | --- |
| Fluxo | `src/fluxo.py`, `src/roteamento.py`, `src/conhecimento.py`, `src/formatacao.py` | `src/agent.py`, `src/auditoria.py`, `src/memoria.py`, `src/ferramentas/ferramenta_transacoes.py`, `src/servicos/servico_transacoes.py`, `src/servicos/servico_produtos.py` |
| Interface e importação | `src/interface_modelos.py`, `src/interface_pessoal.py`, `src/importacao.py`, `dados/exemplo_importacao.csv`, `.streamlit/config.toml` | `src/app.py` |
| Ollama e dependências | `src/modelos_locais.py` | `src/model_config.py`, `scripts/diagnostico_ollama.py`, `.env.example`, `requirements.txt` |
| Testes e avaliação | `testes/teste_avaliacao.py`, `testes/teste_fluxo.py`, `testes/teste_importacao.py`, `testes/teste_modelos_locais.py`, `testes/teste_regressoes.py` | `scripts/medir_metricas.py`, `testes/teste_app.py`, `testes/teste_servico_produtos.py`, `testes/teste_unidade_agente.py` |
| Documentação | `docs/06-arquitetura-hibrida.md` | `README.md`, `docs/04-metricas.md` |
