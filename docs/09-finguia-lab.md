# FinGuia Lab

## Inicialização local

A página **Intenções** executa a [avaliação de roteamento](16-roteamento.md) sem Ollama. Clique em **Avaliar intenções**, escolha validação ou teste e selecione o método para localizar divergências. A inspeção por pergunta exibe o contrato, os nós observados, dados, fontes e esclarecimentos das regras em produção. A exportação JSON inclui os dois conjuntos. A página **Classificadores** continua dedicada às categorias de transações.

Na raiz do repositório, com o ambiente virtual ativo, use terminais independentes.

```powershell
python -m streamlit run src/lab.py --server.address 127.0.0.1 --server.port 8502
python -m streamlit run src/app.py --server.address 127.0.0.1 --server.port 8501
python -m uvicorn api:app --app-dir src --host 127.0.0.1 --port 8000 --no-proxy-headers
```

O Lab funciona com apenas o primeiro comando. O Ollama é opcional e deve estar em loopback. A configuração padrão do Streamlit também usa loopback e desativa estatísticas de uso. O laboratório tem perfis fictícios e prompts de demonstração, sem entrada para upload pessoal. As chamadas do Lab usam opções por experimento e desativam auditoria de interação e tracing.

## Páginas

| Página | Uso |
| --- | --- |
| Classificadores | Executar o [comparativo de categorização](15-categorizacao.md) sobre o corpus sintético fixo. Alternar validação e teste, consultar a matriz por estratégia e exportar o relatório JSON. A página funciona sem Ollama. |
| Planejamento | Escolher cenários de ajuste ou teste, estratégias e, opcionalmente, um modelo já instalado. Comparar métricas e inspecionar cada diálogo. Em **Interagir com o grafo**, iniciar um cenário e enviar respostas fictícias, correções ou cancelamento. Consulte o [protocolo de planejamento](18-planejamento.md). |
| Recuperação | Em **Avaliar recuperação**, compare o BM25 e a expansão lexical. Marque a opção do EmbeddingGemma já instalado para incluir vetores, frases e fusão. Selecione ajuste ou teste e uma pergunta para conferir a posição, a fonte e o score de cada artigo. Veja a [metodologia](17-recuperacao.md). |
| Visão geral | Consultar estado e versão do Ollama, residentes, hardware, inventário e resultados. A capacidade anunciada pelo runner aparece junto da evidência homologada quando tag e digest coincidem. |
| Benchmarks | Selecionar tags, suíte, repetições, ordem, temperatura, contexto, tokens, timeout e integração. Acompanhar contagens, erros, timeouts, tempo e memória. A opção somente referência executa sem conectar ao Ollama. |
| Playground | Selecionar cliente fictício, prompt, modelo e estratégias. Comparar números, resposta, fontes, ferramentas e latência. A explicação direta aplica as regras de explicação do fluxo aos indicadores suportados. A estratégia agente usa a rota de planejamento protegida do próprio fluxo. |
| Clientes sintéticos | Consultar transações, receitas, despesas, saldos, categorias, metas, dívidas e despesas essenciais pelas mesmas rotas determinísticas do aplicativo. |
| Inspeção de execuções | Ver o último Playground ou selecionar uma tentativa entre os benchmarks gravados. As atualizações mostram nós realmente emitidos pelo LangGraph, tempo desde o início e campos permitidos. Ferramentas aparecem com os dados coletados pelo agente. |
| Histórico de experimentos | Abrir execuções originais, recentes ou parciais, consultar digests, versões e parâmetros, comparar grupos compatíveis com gráficos e baixar os resultados. |

No Playground, a seleção do agente e a autorização explícita de ferramentas permitem testar qualquer modelo local que anuncie a capacidade. O teste continua sujeito às validações de perfil, de argumentos e de saída do fluxo. Essa autorização fica no experimento. A política de recomendação da aplicação original e da API usa as evidências homologadas existentes.

## Organização do código

| Arquivo | Responsabilidade |
| --- | --- |
| `src/lab.py` | Entrada Streamlit e navegação do Lab |
| `src/lab_paginas.py` | Páginas, parâmetros, tabelas, gráficos e exportações |
| `src/lab_experimentos.py` | Experimentos sintéticos, coordenação da tarefa e tradução dos callbacks em contagens |
| `src/lab_historico.py` | Descoberta, leitura e identificação de artefatos |
| `src/reserva_ollama.py` | Reserva local compartilhada entre processos do CLI e do Lab |
| `src/fluxo.py` | Observação opcional das atualizações dos nós, além da execução habitual via LangGraph |
| `scripts/benchmark_motor.py` e `scripts/benchmark_relatorios.py` | Agendamento, cancelamento, medições, evidências, agregação e comparação |

O Playground e os benchmarks passam pelo fluxo, por suas validações e pelos serviços financeiros existentes. O monitor de benchmark lê os callbacks em um fragmento do Streamlit atualizado a cada segundo. A inspeção do grafo utiliza atualizações de nós e exporta somente campos estruturados como rota, estado, dados, fontes e fallback. [Fragmentos do Streamlit](https://docs.streamlit.io/develop/api-reference/execution-flow/st.fragment) · [Streaming do LangGraph](https://docs.langchain.com/oss/python/langgraph/streaming)

## Cancelamento e persistência

O Lab executa um benchmark em uma thread separada da interface. O botão **Cancelar avaliação** solicita parada cooperativa. A tentativa corrente termina e é gravada no JSONL antes que o motor pare de agendar outras. Quando a integração já começou, a solicitação passa a valer ao final do subprocesso atual, que tem limite de 300 segundos. Uma tentativa com agente pode fazer várias chamadas, cada uma sujeita ao timeout informado. O runner é liberado ao sair de uma rodada iniciada pelo benchmark.

O motor registra tentativas incrementalmente e escreve `execucao.json` com estado terminal, total planejado e total registrado. O cancelamento gera resumos parciais, inclusive quando nenhuma tentativa terminou. Se o processo do Lab for encerrado, o histórico pode abrir o JSONL existente e agregar as linhas completas. A reserva de arquivo é liberada pelo sistema operacional quando o descritor é fechado. Os resultados ficam em `artifacts/benchmark-ollama/lab-*`. O piloto e o comparativo anteriores são lidos em seus próprios diretórios.

## Limitações

- O Lab e o CLI cooperam por uma reserva no diretório temporário local do usuário. A aplicação original, a API e clientes externos do Ollama não participam dessa reserva. Para medir desempenho, execute o benchmark com o Ollama ocioso. O motor registra rodadas ignoradas se detectar um runner já residente.
- A tarefa depende do processo Streamlit. Reiniciar o servidor interrompe tarefas ativas. O histórico preserva as linhas já gravadas, sem retomar a execução automaticamente.
- O Playground guarda a comparação mais recente na sessão do navegador e oferece exportação JSON. O histórico persistente cataloga artefatos do benchmark. Cada estratégia do Playground executa um turno independente.
- Os artefatos anteriores têm a telemetria gravada na época. A inspeção só mostra etapas de grafo nos casos que as coletaram. No modo de agente direto do benchmark, a telemetria inclui ferramentas e resultado observados, sem os nós do subgrafo interno.
- RAM e VRAM representam amostras do sistema e da GPU durante a inferência. Diferenças em ambiente, ordem ou instrumentação limitam a interpretação de deltas de desempenho.
- O Lab é uma ferramenta local sem autenticação multiusuário. A configuração documentada mantém o acesso em loopback.

## Adicionar experimentos

Defina um cenário sintético com expectativas reproduzíveis em `scripts/medir_metricas.py` ou acrescente um grupo à matriz `suites` de `scripts/benchmark_motor.py`. Reutilize `Solicitacao`, `Contexto` e os serviços existentes. Mantenha as expectativas de números, ferramentas e argumentos explícitas. Use o callback do motor para reportar novas medições, preserve os campos de identificação dos cenários e teste a compatibilidade histórica quando o protocolo mudar. Valide navegação com AppTest e use um Ollama simulado para os testes offline.

## Validação da etapa

```powershell
python -m pytest -m 'not integration' --cov=src --cov-report=term -q
```

A suíte offline passou com 171 testes. O AppTest navegou pelas seis páginas, consultou o histórico e exercitou a execução sem modelo e a inspeção com os nós observados. Os testes também validaram a reserva entre processos, a liberação da reserva e o cancelamento antes da primeira tentativa e durante uma rodada.

A suíte rápida foi iniciada pela página Benchmarks com o `llama3.2:3b` já instalado. O diretório `artifacts/benchmark-ollama/lab-20261216T192642Z-41431183` contém 12 tentativas, oito aprovações e zero timeouts. Um segundo AppTest exercitou as quatro estratégias do Playground com o Ollama real. No cenário sintético de saldo de janeiro, as rotas determinística e híbrida retornaram diretamente com zero chamadas, o agente consultou a ferramenta em duas chamadas ao modelo e a explicação teve uma chamada e acionou a proteção de saída, preservando os indicadores.
