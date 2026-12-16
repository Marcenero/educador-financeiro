# Métricas e avaliação

## Reproduzir

```powershell
python -m pytest -m "not integration" --cov=src --cov-report=term-missing
python scripts/medir_metricas.py --linha-base-original --repeticoes 3
python scripts/medir_metricas.py --repeticoes 3
```

O avaliador exerce a entrada do LangGraph com dados sintéticos. Cada caso declara a rota, o status, os valores esperados e, quando relevante, a fonte. Valores são comparados pelo campo e pelo sinal usando `Decimal`. O benchmark de planejamento verifica também o nome e os argumentos da ferramenta que obteve resultado. A contagem do LLM vem dos callbacks de início do modelo. Cada caso agendado entra no denominador, incluindo exceções. As medições vêm do próprio fluxo e usam `perf_counter`.

Respostas com conteúdo concluído e todas as expectativas atendidas entram no indicador de solicitações resolvidas. Bloqueio esperado e pedido de esclarecimento esperado contam como casos aprovados. Os percentuais sem agente e sem LLM dividem as solicitações resolvidas nessas condições pelo total de execuções. Por exemplo, 27 respostas resolvidas e nove decisões esperadas de esclarecimento ou bloqueio produzem 27/36, ou 75%. O p95 usa quantis inclusivos. Para grupos pequenos, reporte o número de observações junto com a latência.

## Resultados medidos no desenvolvimento

Windows, Python 3.11.9. A suíte inicial passou com 83 testes e cinco integrações desmarcadas. Após estabilização, foram 88. Após o fluxo híbrido, 102. Após o gerenciador, 109. Após a interface e importação iniciais, 122. A suíte final passou com **125 testes**, **83% de cobertura de linhas em `src`** e cinco integrações com Ollama desmarcadas.

A avaliação offline executou três rodadas de 12 cenários. Foram **36/36 casos aprovados**, **24/24 verificações numéricas corretas**, **27/36 solicitações resolvidas sem agente e sem LLM** e **zero chamadas ao LLM**. Esses percentuais se referem aos casos sintéticos selecionados.

| Rota | Execuções | Média (ms) | P95 (ms) |
| --- | ---: | ---: | ---: |
| Direta | 21 | 6,843 | 9,076 |
| Conhecimento | 6 | 1,189 | 1,432 |
| Esclarecimento | 3 | 0,738 | 0,901 |
| Bloqueada | 6 | 0,557 | 0,568 |

Durante o desenvolvimento, o `pip check` sinalizou incompatibilidades com pacotes extras instalados na antiga `.venv`. Na homologação, a `.venv` respondeu com Python 3.11.9 e `pip check` limpo fora do sandbox. O ambiente independente `venv/` também usa Python 3.11.9, recebeu as dependências do manifesto e passou no `pip check`.

## Homologação offline

A reprodução inicial no ambiente limpo confirmou **125 testes aprovados, 83% de cobertura, cinco integrações desmarcadas, 36/36 execuções aprovadas e 24/24 verificações numéricas**. Foram 27/36 solicitações resolvidas sem agente ou modelo e zero chamadas ao LLM. Média/p95 em ms por rota na reprodução inicial: direta 15,277/23,254, conhecimento 2,647/3,554, esclarecimento 1,396/1,835 e bloqueio 1,035/1,144. As latências acima e as do desenvolvimento são de rodadas distintas.

Após as correções e a ampliação, a suíte passou com **142 testes e 85% de cobertura**, com cinco integrações desmarcadas. A avaliação offline ampliada aprovou **57/57 execuções e 39/39 verificações numéricas**, com **39/57 solicitações resolvidas**, zero falhas e zero chamadas ao LLM. O denominador agora inclui 12 esclarecimentos e seis bloqueios esperados. Os casos adicionais cobrem datas com e sem movimentos, categoria em recorte, pergunta composta, dois conceitos e reformulação de uma continuação ambígua.

Em dez rodadas com relatório detalhado, a avaliação ampliada aprovou **190/190 execuções e 130/130 verificações numéricas** sem chamadas ao LLM. Em 100 observações da rota direta, a mediana foi **18,355 ms** e o p95 **26,650 ms**. A verificação do conjunto histórico após as correções confirmou os mesmos acertos. Antes e depois das correções, a média da rota direta no conjunto histórico ficou em 15,277 ms e 16,897 ms em rodadas de 21 observações. Esses tempos já estavam acima do histórico antes da revisão. A causa dessa diferença de desempenho ficou indeterminada.

O Streamlit passou por testes de widgets via AppTest, com CSV e XLSX sintéticos válidos e inválidos, recorte de painel, confirmação, troca de modo, segunda sessão e remoção de arquivos e histórico. Os testes de modelo usam respostas simuladas. O servidor Ollama 0.40.22 foi consultado apenas para inventário e capacidades. Os pesos de `llama3.2:3b`, `phi4-mini:3.8b` e `qwen3:4b-instruct` já estavam disponíveis em Q4_K_M. As medições de inferência real ficaram para a rodada de benchmark.

A máquina tem Intel Core i7‑13700K com 24 CPUs lógicas, 31,7 GiB de RAM e NVIDIA RTX 4060 com 8 GiB de VRAM. A detecção registrou 14,5 GiB de RAM disponível, 6,8 GiB de VRAM livre e 211,8 GB de disco livre no momento da consulta. Compare primeiro os três modelos já instalados. O Llama 3.2 3B fornece a referência mais leve do grupo, e Phi‑4 Mini e Qwen3 4B Instruct permitem comparar explicação em português e seleção de ferramentas nessa faixa. O Llama 3.1 8B é uma comparação posterior, com menos folga de VRAM no contexto de 4.096 tokens. [Llama 3.2](https://ollama.com/library/llama3.2) · [Phi‑4 Mini](https://ollama.com/library/phi4-mini) · [Qwen3 4B Instruct](https://ollama.com/library/qwen3:4b-instruct) · [Llama 3.1](https://ollama.com/library/llama3.1)

## Roteiro de benchmark com inferência real

1. Na raiz do projeto, use o ambiente limpo abaixo com dados sintéticos. Registre revisão e estado da árvore, versões de Python, dependências e Ollama, tag, digest e quantização, CPU, RAM, driver, VRAM e espaço em disco. Mantenha contexto, limite de saída, temperatura, versão dos dados e ordem de casos iguais entre modelos. O aplicativo usa 4.096 de contexto, até 500 tokens de saída e temperatura zero como padrões. Confirme configurações efetivas no servidor.

   ```powershell
   $py = ".\venv\Scripts\python.exe"
   $env:OLLAMA_BASE_URL = "http://127.0.0.1:11434"
   $env:LANGSMITH_TRACING = "false"
   $env:LANGCHAIN_TRACING_V2 = "false"
   $env:OLLAMA_TEMPERATURE = "0"
   $env:OLLAMA_NUM_CTX = "4096"
   $env:OLLAMA_NUM_PREDICT = "500"
   $ollama = $env:OLLAMA_BASE_URL
   & $py -m pip freeze
   Invoke-RestMethod "$ollama/api/version"
   (Invoke-RestMethod "$ollama/api/tags").models
   nvidia-smi
   & $py scripts/medir_metricas.py --repeticoes 10 --detalhes
   ```

2. Execute o benchmark do aplicativo após escolher as tags. A flag `--modelo` aceita somente tags locais instaladas, pode ser repetida e habilita inferência real. Use uma tag por processo para controlar a ordem de carregamento. A primeira rodada de cada processo pode misturar consultas frias e quentes. Para comparar estado aquecido, use as rodadas de 2 a 10 e repita os blocos em ordem inversa. Compare o saldo determinístico de janeiro e a categoria Alimentação com a resposta do agente sobre o mesmo perfil e recorte. Preserve as sessões configuradas no avaliador para testar reformulação explícita e pedido de esclarecimento. O aplicativo mantém auditoria e tracing desabilitados durante a avaliação.

   ```powershell
   $tag = 'qwen3:4b-instruct'
   $rotulo = $tag -replace '[^a-zA-Z0-9._-]', '-'
   New-Item -ItemType Directory -Force artifacts | Out-Null
   & $py scripts/medir_metricas.py --modelo $tag --repeticoes 10 --detalhes |
       Set-Content -Encoding utf8 "artifacts/benchmark-$rotulo.json"
   $LASTEXITCODE
   ```

3. Meça carga e inferência do servidor com o mesmo prompt curto para todos os modelos. Antes de cada bloco frio, descarregue a tag em um Ollama dedicado ao experimento e confira sua ausência em `/api/ps`. Faça cinco blocos, cada um com uma chamada fria seguida de duas chamadas quentes dentro do `keep_alive`. Uma chamada fria mede a carga após descarregar o modelo do Ollama. O cache de arquivos do sistema operacional pode continuar aquecido. Registre `load_duration`, `prompt_eval_duration`, `eval_duration`, `total_duration` e tokens gerados. Calcule ms dividindo nanossegundos por 1.000.000 e tokens/s por `eval_count * 1e9 / eval_duration` quando a duração for positiva.

   ```powershell
   $prompt = @{
       model = $tag; stream = $false; keep_alive = '5m'; think = $false
       options = @{ num_ctx = 4096; num_predict = 500; temperature = 0 }
       messages = @(@{ role = 'user'; content = 'Explique o que significa um saldo mensal positivo.' })
   } | ConvertTo-Json -Depth 6
   $amostras = foreach ($bloco in 1..5) {
       $descarregar = @{ model = $tag; stream = $false; keep_alive = 0 } | ConvertTo-Json
       Invoke-RestMethod "$ollama/api/generate" -Method Post -ContentType 'application/json' -Body $descarregar | Out-Null
       if ((Invoke-RestMethod "$ollama/api/ps").models.model -contains $tag) { throw "Modelo ainda carregado: $tag" }
       foreach ($estado in 'frio','quente','quente') {
           try {
               $r = Invoke-RestMethod "$ollama/api/chat" -Method Post -ContentType 'application/json; charset=utf-8' -Body $prompt -TimeoutSec 120
               [pscustomobject]@{ bloco = $bloco; estado = $estado; erro = $null; total_ns = $r.total_duration
                   carga_ns = $r.load_duration; prompt_ns = $r.prompt_eval_duration
                   geracao_ns = $r.eval_duration; tokens = $r.eval_count }
           } catch {
               [pscustomobject]@{ bloco = $bloco; estado = $estado; erro = $_.Exception.Message
                   total_ns = $null; carga_ns = $null; prompt_ns = $null; geracao_ns = $null; tokens = $null }
               break
           }
       }
   }
   $amostras | Export-Csv "artifacts/ollama-tempos-$rotulo.csv" -NoTypeInformation -Encoding utf8
   (Invoke-RestMethod "$ollama/api/ps").models
   ```

   Registre as chamadas quentes bloqueadas após uma falha como ausentes no relatório de carga e a causa do bloqueio. As falhas do fluxo do aplicativo entram no denominador de cada rota. Os tempos da API correspondem ao servidor. A latência do avaliador inclui roteamento, ferramentas, modelo e formatação. [API de chat](https://docs.ollama.com/api/chat) · [API de geração](https://docs.ollama.com/api/generate) · [Modelos residentes](https://docs.ollama.com/api/ps)

4. Registre RAM e VRAM a cada 250 ms durante a execução, com o Ollama ocioso antes do bloco. Em outro terminal, usando o mesmo PowerShell, amostre os processos do Ollama e a GPU até o fim do bloco. Compare pico e diferença em relação ao valor ocioso. O working set somado pode contar páginas compartilhadas mais de uma vez. O valor de `size_vram` do Ollama descreve a memória do modelo residente e `nvidia-smi` mede a GPU inteira. Registre separadamente, em MiB ou bytes conforme a fonte, e marque como indisponível qualquer fonte que falhe.

   ```powershell
   $fim = (Get-Date).AddMinutes(5)
   & {
       while ((Get-Date) -lt $fim) {
           $ram = (Get-Process -Name 'ollama*' -ErrorAction SilentlyContinue |
               Measure-Object -Property WorkingSet64 -Sum).Sum
           $gpu = nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits
           [pscustomobject]@{ instante = (Get-Date).ToString('o'); ram_bytes = $ram; gpu_mib = $gpu -join '|' }
           Start-Sleep -Milliseconds 250
       }
   } | Export-Csv artifacts/ollama-memoria.csv -NoTypeInformation -Encoding utf8
   ```

5. Compare, por tag, rota e caso, acertos exatos com sinal e centavos, ferramenta escolhida, conjunto de argumentos e escopo, quantidade de chamadas ao LLM, mediana e p95 da latência, RAM/VRAM e taxa de falhas. Use o JSON detalhado para localizar chamadas recuperadas e ferramentas extras, que podem indicar custo ou escopo desnecessário. Julgue explicações sem mostrar a tag a dois revisores. Atribua 0 a ausente/errada, 1 a parcial e 2 a correta e clara em cada critério: fidelidade ao indicador, cobertura do que foi solicitado e clareza educativa em português. Na rota agente, julgue também se todos os recortes ficaram legíveis na resposta formatada. Informe distribuição das notas, concordância e divergências. Registre ferramentas indisponíveis como capacidade ausente e conserve a comparação de explicação. Use as cinco integrações do projeto como teste de fumaça quando o modelo configurado estiver instalado.

## Tracing e avaliações qualitativas

Para habilitar LangSmith em um ambiente de demonstração, configure `LANGSMITH_TRACING=true` e as credenciais localmente. A opção do LangSmith é independente de `AUDITORIA_INCLUIR_CONTEUDO`. O modo Meus dados desativa o tracing no fluxo e envia apenas os metadados previstos ao log local. A suíte de avaliação usa dados sintéticos. [Configuração do tracing](https://docs.langchain.com/langsmith/trace-without-env-vars)

A avaliação humana deve classificar clareza, fidelidade aos indicadores, citações e adequação educativa. Calibre qualquer avaliador LLM com uma amostra anotada independentemente por duas pessoas. Separe calibração de validação, reporte concordância por critério e revise divergências. Os testes de cálculo, argumentos e acesso continuam com expectativas reproduzíveis.

O histórico anterior à arquitetura híbrida está na versão deste documento no commit `3a59808`. As medições antigas usavam o agente como caminho padrão e outra metodologia de exatidão.

O protocolo executado e os resultados das três tags locais estão no [benchmark Ollama](07-benchmark-ollama.md). Os artefatos do piloto e do comparativo ficam em diretórios próprios.
