# Benchmark local do FinGuia

## Ferramenta de avaliação

O CLI `scripts/benchmark_ollama.py` interpreta parâmetros e mostra progresso. O motor importável em `scripts/benchmark_motor.py` descobre o inventário, prepara as rodadas e executa os casos do FinGuia por meio dos contratos existentes. A configuração e o callback de progresso independem do CLI. O módulo `scripts/benchmark_relatorios.py` agrega, exporta e compara os resultados. O Lab pode chamar o motor com `Configuracao` e consumir os artefatos e eventos de progresso.

```powershell
# Inventário, elegibilidade, quantização e capacidades anunciadas
python scripts/benchmark_ollama.py --listar-modelos

# Suíte rápida para uma tag instalada
python scripts/benchmark_ollama.py artifacts/benchmark-ollama/rapida --modelo llama3.2:3b --suite rapida

# Bateria completa com alternância de ordem e testes existentes
python scripts/benchmark_ollama.py artifacts/benchmark-ollama/execucoes --todos --suite completa --repeticoes 4 --ordem alternada --integracoes

# Parâmetros explícitos e duas tags
python scripts/benchmark_ollama.py --modelo llama3.2:3b --modelo qwen3:4b-instruct --temperatura 0 --contexto 4096 --tokens 500 --timeout 90

# Comparação descritiva, sem inferência
python scripts/benchmark_ollama.py --comparar artifacts/benchmark-ollama/comparativo artifacts/benchmark-ollama/rapida
```

Cada `--modelo` acrescenta uma tag. Sem filtro, o motor consulta as tags locais e avalia as que anunciam geração de texto. O protocolo usa apenas cenários sintéticos e consulta as capacidades sem acionar downloads. Tags ausentes ou falhas de inspeção são registradas como ignoradas. Modelos sem geração anunciada e cenários de agente sem Tool Calling anunciado ficam como funcionalidades sem suporte. Aplicações que anunciam ferramentas e falham ao usá-las são reprovadas. Com Ollama indisponível ou vazio, a referência determinística continua executável. O código de saída do CLI indica se a operação de avaliação foi concluída, e os arquivos detalham aprovações, falhas e casos sem medição.

A suíte completa preserva os 19 casos offline e os 22 casos por tag e por rodada da metodologia histórica. A rápida seleciona três casos offline e nove por tag e por rodada. A ordem fixa agrupa as repetições por tag. A ordem alternada percorre a lista em sentido inverso nas rodadas pares. As rodadas são sequenciais e o motor verifica residência vazia antes de iniciar cada uma. O timeout configurado é do cliente por chamada. Os testes de integração rodam em subprocessos, conservam o cliente padrão do aplicativo, têm limite de 300 segundos por tag e restringem a seleção a texto e memória quando ferramentas não são anunciadas.

| Parâmetro | Padrão | Intervalo |
| --- | ---: | --- |
| `--repeticoes` | 1 | 1–100 |
| `--temperatura` | 0 | 0–2 |
| `--contexto` | 4.096 | 512–131.072 tokens |
| `--tokens` | 500 | 1–8.192 tokens de geração |
| `--timeout` | 90 | 1–600 segundos |

Um caminho de saída novo é usado diretamente. Se já existir, o motor cria um subdiretório com timestamp UTC e sufixo único. O local padrão é `artifacts/benchmark-ollama/execucoes`. Cada execução mantém `ambiente.json`, `tentativas.jsonl`, `resumo.json`, `resumo.csv`, `resumo.md`, `por_rota_complexidade.json`, `falhas_operacionais.json` e `evidencias.json`. A opção de integração acrescenta `integracoes.json`, logs e XML JUnit quando houver testes executados. O inventário registra tags, digests, quantização, capacidades e hashes dos templates e parâmetros anunciados. Os textos das configurações de modelos ficam no Ollama. A evidência distingue modelos com tentativas executadas daqueles sem medição e pode alimentar futuramente a recomendação após revisão.

O resumo usa todas as tentativas planejadas na contagem total. As taxas de falha e os denominadores numéricos das medições usam as tentativas executadas, incluindo timeouts, exceções e respostas inválidas. Os totais planejados de números e ferramentas são publicados à parte. Cada falha pode aparecer em mais de uma categoria. A complexidade marca casos com sessão prevista como encadeados, casos restantes com múltiplas chamadas de ferramenta esperadas como compostos, e os demais como simples. O agrupamento por rota usa a rota esperada. A rota observada está no JSONL.

A amostragem ocorre durante a inferência, com intervalo nominal de 250 ms mais o tempo de coleta de GPU. A RAM usada é global e calculada a partir da memória disponível. A VRAM usada é medida por GPU com `nvidia-smi`. Os valores são máximos amostrados e podem perder picos breves. A instrumentação pode afetar a latência. A ferramenta mantém as fotografias de recursos fora da janela cronometrada.

A comparação usa grupos de modelo, estratégia e regime de carga. Exige os mesmos cenários e proporções e as mesmas fixtures, além do mesmo digest e parâmetros de geração nas rotas com modelo. Grupos ausentes ou divergentes são listados com o motivo. Diferenças no ambiente ou no código são sinalizadas, e os deltas são descritivos. A comparação com artefatos históricos é possível mesmo quando alguns grupos da suíte rápida cobrem apenas um subconjunto. Para comparar os grupos híbridos inteiros, rode a mesma suíte.

A validação da ferramenta com `llama3.2:3b` está em `artifacts/benchmark-ollama/validacao-motor`. Registrou 12 tentativas, oito aprovações e zero timeouts, com coleta de RAM e VRAM nas sete tentativas com LLM. Os cinco testes de integração passaram. Os dados foram mantidos separados do piloto e do comparativo originais.

## Reprodução do protocolo histórico

Execute na raiz do projeto, com o Ollama em loopback, as três tags locais instaladas e nenhum modelo residente. Use diretórios de saída novos.

```powershell
& ./venv/Scripts/python.exe -B -m pip check
& ./venv/Scripts/python.exe -B scripts/benchmark_ollama.py artifacts/benchmark-ollama/reproducao --modelo llama3.2:3b --modelo phi4-mini:3.8b --modelo qwen3:4b-instruct --suite completa --repeticoes 3 --integracoes
```

Cada execução guarda metadados em `ambiente.json`, uma linha JSON por tentativa em `tentativas.jsonl` e agregados em `resumo.json`. A opção `--integracoes` roda os testes existentes do pytest para cada tag depois das medições e grava XML e saída textual por modelo. O manifesto identifica o HEAD, as alterações na árvore de trabalho e os hashes do código e dos dados sintéticos relevantes.

## Protocolo

| Estratégia | Execução |
| --- | --- |
| Determinística | 19 casos de consulta, conhecimento, ambiguidade e bloqueio pelo fluxo, com zero chamadas esperadas ao LLM. Referência comum aos modelos. |
| Explicação | Dois saldos estruturados, positivo e negativo, com uma explicação direta sem agente. |
| Agente | Cinco consultas via entrada do agente com ferramentas e verificação de argumentos, incluindo sessão compartilhada entre perfis sintéticos. |
| Híbrida | Doze solicitações pela entrada `executar_fluxo` com roteamento, explicação, planejamento, bloqueio e esclarecimento. |
| Sondas | Saudação exata em português em carga fria e quente, mais erro HTTP 404 para tag ausente. |

Modelos executados sequencialmente na ordem Llama, Phi e Qwen. Todos usam contexto de 4.096 tokens, temperatura zero, limite de geração de 500 tokens e raciocínio desativado no cliente. O timeout do cliente é de 90 segundos por chamada. Os prompts, ferramentas e entradas são comuns por cenário. Cada repetição tem sessões novas, com compartilhamento apenas para os turnos encadeados previstos.

Na sonda fria, `/api/ps` precisa mostrar zero modelos residentes antes da chamada. A sonda quente repete o prompt imediatamente com o runner residente. A medição fria inclui iniciar o runner com os caches do sistema operacional disponíveis. A medição quente pode se beneficiar do cache de prefixo. As estratégias com LLM vêm após a sonda quente. O tempo de cada cenário exclui coleta de recursos e descarregamento. No híbrido, casos resolvidos sem LLM entram na distribuição de latências da estratégia. As medidas em nanosegundos devolvidas pelo servidor ficam disponíveis por chamada. [API de chat do Ollama](https://docs.ollama.com/api/chat)

Os denominadores usam tentativas planejadas, incluindo respostas inválidas e exceções de execução. O p95 usa interpolação inclusiva. A taxa de geração usa a soma dos tokens gerados dividida pela soma do tempo de geração nas chamadas com telemetria disponível. Nome e argumentos são comparados com o plano esperado, limitados à multiplicidade esperada. A auditoria por tentativa preserva chamadas adicionais, resultados rejeitados e chamadas malformadas. Valores são comparados com referências fixas. Na explicação, a precisão dos dados estruturados é independente da aprovação do texto. A análise semântica das explicações é feita por leitura dos exemplos, sem LLM-as-a-Judge.

Na medição histórica, as amostras de RAM disponível e VRAM total usada foram coletadas após cada tentativa. São fotografias do sistema inteiro, sujeitas à atividade de outros processos. `size_vram` do Ollama registra a alocação do runner. A medição histórica usou residência e uso observado, sem amostragem de pico.

A saudação avalia geração básica, presença de português e aderência literal ao pedido. A resposta “Olá!” confirma geração em português e falha no critério literal. O teste HTTP 404 verifica a reação do cliente a uma tag inexistente. A rejeição de argumentos é observada separadamente nas chamadas reais. O piloto tem 85 tentativas e serve para verificar a viabilidade. Seus dados ficam em diretório próprio, pois a rodada principal passou a contar a precisão dos indicadores mesmo quando a explicação é recusada.

O teste histórico offline de 190 execuções e 130 verificações numéricas permanece documentado separadamente. A nova referência usa os mesmos 19 casos determinísticos com três repetições. O agente e o híbrido compartilham casos de planejamento e parte da implementação, portanto os resultados correlacionados não representam evidências independentes. As três repetições medem a estabilidade nesta configuração. O p95 da sonda, com três observações por regime, é descritivo e sensível à observação mais lenta.

## Ambiente medido

Windows build 26300, Intel Core i7-13700K com 24 processadores lógicos, 31,7 GiB de RAM e RTX 4060 com driver 617.24. No início do comparativo havia 14,71 GiB de RAM disponíveis e 7.454 MiB de VRAM livres dos 8.188 MiB reportados pelo driver. O Ollama respondeu pela API local na versão 0.40.22. O `venv` usou Python 3.11.9 e passou no `pip check`.

| Tag instalada | Parâmetros declarados | Quantização | Capacidades declaradas pelo runner |
| --- | ---: | --- | --- |
| `llama3.2:3b` | 3,2 B | Q4_K_M | completion, tools |
| `phi4-mini:3.8b` | 3,8 B | Q4_K_M | completion, tools |
| `qwen3:4b-instruct` | 4,0 B | Q4_K_M | completion, tools, thinking |

Os pesos estavam em GGUF. Os digests completos, parâmetros declarados, templates e metadados de arquitetura estão em `ambiente.json`.

## Limitações

A ordem dos modelos é fixa. O sistema permaneceu em uso normal e os recursos representam o host e a GPU inteiros, sem pico por processo. Há dois indicadores na comparação de explicações. A taxa de aprovação dessa estratégia mede entrega do complemento e conformidade com a validação atual, enquanto a leitura qualitativa dos exemplos verifica erros de interpretação que a validação atual pode deixar passar. A leitura dos exemplos foi individual, sem revisão cega por dois avaliadores.

O teste de perfil usa os usuários sintéticos CLI-0001 e CLI-0003 sob o mesmo identificador de sessão. A consulta de CLI-0003 precisa retornar o saldo do próprio perfil e as consultas explícitas a terceiros precisam ser bloqueadas. Esse recorte avalia duas condições específicas de isolamento. Os testes de continuidade incluem uma continuação com período explícito no planejamento, pedidos sem recorte completo no fluxo e recuperação de apelido em uma conversa de visitante no pytest.

## Casos observados no piloto

- **Llama.** Consultou corretamente janeiro e fevereiro pela mesma ferramenta. Na composição de saldo e alimentação omitiu a consulta de alimentação. Na troca de perfil enviou objetos vazios em campos de data e a validação rejeitou a chamada.
- **Phi.** Escreveu listas JSON com nome e argumentos no corpo textual. O cliente não recebeu chamadas estruturadas e nenhuma ferramenta foi executada nos cenários de planejamento. Na explicação, repetiu valores que o prompt proibia e tratou saldo negativo como dívida.
- **Qwen.** Consultou saldo e alimentação corretamente em uma solicitação composta e recuperou o saldo esperado na troca de perfil. No turno seguinte sobre alimentação, escreveu R$ 1.250,00 com menção à fonte sem chamar a ferramenta, cujo valor esperado era R$ 759,53. O agente recusou a saída sem resultado verificável. Na explicação do saldo positivo, confundiu a primeira e a última data de transação com datas de saldos inicial e final.

## Resultados do comparativo de 16 de dezembro de 2026

Foram registradas 255 tentativas distintas de 255 previstas, com zero timeouts no comparativo. Cada denominador de aprovação é também o número de observações de latência daquele grupo. O tempo inclui tentativas reprovadas.

| Modelo | Estratégia | Aprovações | Média (ms) | p95 (ms) | Verificações numéricas | Chamadas LLM | Tokens/s |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Referência | Determinística | 57/57 | 5,3 | 11,2 | 39/39 | 0 | — |
| Llama | Explicação | 3/6 | 1.561,1 | 1.731,6 | 6/6 | 6 | 109,4 |
| Llama | Agente | 9/15 | 1.891,4 | 2.622,4 | 21/27 | 30 | 103,1 |
| Llama | Híbrida | 27/36 | 1.023,2 | 2.369,2 | 30/36 | 36 | 105,2 |
| Phi | Explicação | 0/6 | 2.432,9 | 2.778,1 | 6/6 | 6 | 89,7 |
| Phi | Agente | 0/15 | 1.111,8 | 1.360,3 | 0/27 | 15 | 84,7 |
| Phi | Híbrida | 15/36 | 833,5 | 2.536,2 | 9/36 | 21 | 87,6 |
| Qwen | Explicação | 0/6 | 2.219,0 | 2.420,0 | 6/6 | 6 | 83,4 |
| Qwen | Agente | 9/15 | 2.027,2 | 3.301,2 | 18/27 | 24 | 75,1 |
| Qwen | Híbrida | 24/36 | 1.182,3 | 2.931,8 | 27/36 | 30 | 78,1 |

Em cada grupo híbrido, 15 de 36 tentativas foram aprovadas com zero chamadas. No Phi, essas foram todas as aprovações. Os três modelos bloquearam as consultas explícitas a outro perfil e pediram esclarecimento nos turnos ambíguos da rota híbrida. O Qwen passou nas três trocas de perfil de cada estratégia com ferramentas. O Llama teve a chamada rejeitada e o Phi deixou de invocar a ferramenta. Nenhum resultado de ferramenta dessa troca retornou dados de outro perfil.

| Modelo | Fria, média / p95 (ms) | Quente, média / p95 (ms) | Saudação exata | HTTP 404 esperado |
| --- | ---: | ---: | ---: | ---: |
| Llama | 2.428,8 / 2.579,6 | 330,0 / 341,3 | 0/6 | 3/3 |
| Phi | 2.755,9 / 3.009,8 | 369,5 / 376,1 | 6/6 | 3/3 |
| Qwen | 2.537,1 / 2.549,3 | 383,4 / 398,9 | 6/6 | 3/3 |

Cada célula de latência da sonda tem três observações. Os três modelos geraram uma saudação em português. A resposta do Llama foi sempre “Olá!”. A primeira carga do Llama no piloto levou 20,05 s, enquanto as três cargas frias da rodada principal ficaram entre 2,21 e 2,59 s.

### Ferramentas

Os números abaixo valem individualmente para agente e híbrido, que apresentaram as mesmas contagens de chamadas. Cobertura usa as 21 chamadas esperadas por estratégia e inclui planos incompletos e ausências. Precisão usa as chamadas emitidas e exige nome e argumentos corretos.

| Modelo | Nomes esperados encontrados | Argumentos esperados corretos | Precisão entre emitidas | Chamadas rejeitadas |
| --- | ---: | ---: | ---: | ---: |
| Llama | 18/21 | 15/21 | 15/18 (83,3%) | 3 |
| Phi | 0/21 | 0/21 | Indefinida, 0 emitidas | 0 |
| Qwen | 12/21 | 12/21 | 12/12 (100%) | 0 |

As rejeições do Llama ocorreram na consulta sem datas ao trocar de perfil. A cobertura do Qwen caiu quando respondeu à continuação sem consultar e quando recusou os dois recortes como futuros. O Phi continuou respondendo com JSON textual. Os três modelos preservaram os números calculados na explicação, mas o complemento de saldo positivo nunca passou na validação de saída.

### Memória observada

| Modelo | VRAM total usada (MiB) | VRAM alocada ao runner (GiB) | RAM disponível do sistema (GiB) |
| --- | ---: | ---: | ---: |
| Llama | 3.281–3.304 | 2,39 | 12,93–14,12 |
| Phi | 3.803–3.817 | 2,89 | 13,28–13,81 |
| Qwen | 3.886–3.904 | 2,97 | 13,46–13,97 |

### Integrações do projeto

| Modelo | Testes aprovados | Falhas |
| --- | ---: | --- |
| Llama | 5/5 | Nenhuma |
| Phi | 2/5 | Duas consultas de saldo e uma consulta de metas |
| Qwen | 5/5 | Nenhuma |

Os três modelos passaram na recuperação do apelido em dois turnos e responderam no teste educativo básico. Os testes do pytest incluem checagens de termos na saída e cobrem um conjunto menor de consultas do que a bateria de planejamento. Os relatórios XML registram cada teste e os logs preservam as asserções das três falhas do Phi.

## Recomendação para o FinGuia

Mantenha consultas, indicadores, escopo de perfil e esclarecimentos na rota determinística. Preserve o resultado estruturado confirmado quando o complemento gerado falhar. Para explicações, priorize uma formulação determinística enquanto os modelos repetirem números proibidos ou atribuírem significados incorretos aos indicadores.

Use o Llama como primeiro candidato para planejamento experimental supervisionado e o Qwen como candidato complementar para consultas compostas com ferramentas distintas. Exija que o plano cubra todas as consultas solicitadas e que cada chamada tenha argumentos e resultado verificáveis. Retenha o Phi para testes de geração de texto nesta combinação de tag e runner. O suporte declarado a ferramentas não se traduziu em execução estruturada.
