# Etapa 17 · Planejamento supervisionado e diálogos

## Decisão e escopo

O Assistente Next.js e o FinGuia Lab usam o planejamento interativo com regras como padrão. As rotas de consulta da etapa 15 continuam disponíveis. A opção experimental acrescenta uma proposta de ordenação e vínculos entre etapas autorizadas. Os cálculos e a resposta continuam nos serviços Python. Não houve síntese generativa, alteração de carteira, movimentação de dinheiro, criação de cadastros ou gravação permanente de dados pessoais.

## Teste manual

1. Inicie FastAPI e Next.js conforme o README. Em Demonstração, selecione CLI-0001 e abra o Assistente sem modelo.
2. Envie `/plano meta de 1200`, `100`, `corrigir guardado 200`, `limite 220` e `4 meses`, um por vez. Confira os valores e confirme. O resultado mostra R$ 250,00 de aporte necessário e o aviso de que supera o limite. Para estimar o prazo, use `aporte 250` no lugar de `4 meses`.
3. Envie `/plano comparar despesas`, `janeiro de 2026` e `fevereiro de 2026`. Antes de confirmar, experimente `segundo março de 2026`. Reabra a conversa para conferir a retomada.
4. Em `/plano orçamento e dívidas`, responda `prioridade dívidas`. A revisão mostra a dependência. Experimente **Reiniciar plano**, troque para `/plano meta` e depois use **Cancelar plano**.
5. Em Meus dados, importe somente o CSV sintético e experimente `/plano saldo e despesas`. Apague a conversa pessoal durante outro plano. A revisão anterior perde validade. O cadastro sintético de metas e dívidas permanece restrito à Demonstração.
6. Se houver modelo local elegível, selecione-o na Demonstração e habilite o planejamento experimental. Use `/plano-ia metas e dívidas`. Após a confirmação, confira a origem, os resultados e as fontes. O comando legado `/agente` continua com seu próprio fluxo de Tool Calling.
7. No Lab, abra **Planejamento**, escolha cenários e clique em **Comparar planos**. Para uma sessão interativa, escolha o cenário de aporte e use **Iniciar cenário**. O laboratório aceita respostas fictícias. O avaliador automático lê somente o corpus fixo.

## Arquitetura e fronteiras

- `src/planos.py` define contratos Pydantic fechados para objetivo, restrições, consultas, etapas e proposta simbólica. A lista de operações cobre metas, dívidas, dívida com maior taxa, orçamento realizado, saldo, receitas, despesas, categorias, recorrentes, comparação de dois períodos e simulação de metas. Cada etapa usa `ParametrosConsulta`. Entradas desconhecidas ou contraditórias não produzem um plano executável.
- O roteador da etapa 15 identifica consultas completas. O planejador decompõe indicadores com período comum e aceita objetivos independentes separados por ponto e vírgula. Para períodos diferentes, explicite o recorte em cada objetivo. A prioridade define a ordem de leitura e bloqueia dependentes se a primeira etapa falhar. O limite mensal sinaliza inviabilidade de aporte e impede informar um aporte fixo superior. O sistema não decide quais obrigações pagar.
- `src/dialogos.py` usa LangGraph 1.3.3 e langgraph-checkpoint 4.4.0 instalados. O nó de preparação valida e escolhe espera, execução, cancelamento ou recusa. A espera invoca `interrupt`. Uma requisição posterior utiliza `Command(resume=True)` com a nova entrada no contexto de execução. O nó interrompido pode ser reexecutado sem repetir consultas ou chamadas ao modelo. Um `InMemorySaver` por diálogo guarda o rascunho estruturado, separado do histórico. O contexto com DataFrame, mensagem e resultados fica fora do checkpoint.
- A API entrega um turno imediatamente ao interromper. `POST /v1/conversas/{conversa_id}/turnos` recebe `id` UUID e `pergunta`. Para retomar, envie outro UUID de mensagem e copie `planejamento.revisao` para `revisao`. Em `POST /v1/pessoal/conversa` informe também o `dataset_id` autorizado. A revisão identifica a pendência. A autorização continua vinculada à sessão e ao escopo da conversa. O cliente nunca escolhe o identificador do checkpoint. A rota avulsa `/v1/fluxo` e a aplicação Streamlit principal preservam suas consultas originais.
- Um reenvio idêntico após conclusão retorna o turno anterior. Identificador reutilizado com outro conteúdo, revisão obsoleta ou concorrência em conversa ocupada geram HTTP 409. A sessão pessoal serializa o acesso sob o bloqueio existente. Mudanças de perfil e modelo separam contextos. A retomada requer o contexto original.
- Os limites são quatro etapas, doze turnos por plano, quarenta por conversa e 2.000 caracteres por mensagem. Consultas simples completas podem seguir diretamente. Em planos compostos, simulações guiadas, comparações e pedidos experimentais há revisão. Para substituir o objetivo, use um novo `/plano`. Corrija campos antes de confirmar. Após execução, uma nova solicitação cria outro plano.
- A API limpa conversas de demonstração após duas horas de inatividade. Em Meus dados valem 30 minutos de inatividade e quatro horas máximas. Limpeza, troca de dataset, cancelamento, expiração e conclusão liberam o checkpoint correspondente. O histórico permanece até a limpeza ou expiração da conversa. Reiniciar o servidor perde os estados. A implantação pressupõe um processo local. O laboratório renova o diálogo ao mudar de cenário ou modelo e descarta o estado inativo na próxima visita após 30 minutos.
- O grafo desativa tracing externo. Meus dados não usa geração, agente ou índice vetorial. O cliente Next.js mantém o plano na memória da conversa. Os experimentos registrados pela CLI contêm somente dados sintéticos.

## Plano experimental e execução

O comando experimental requer Demonstração, ativação explícita e modelo local com capacidades e digest elegíveis. Há uma chamada de geração por plano confirmado, com 240 tokens de saída, contexto de 2.048 tokens, temperatura zero e timeout de 20 segundos na chamada ao Ollama. A verificação local da instalação tem tempo adicional. Nenhum download é disparado.

O modelo recebe apenas IDs, ferramentas e dependências. O JSON Schema restringe a quantidade e o vocabulário ao plano autorizado. Pydantic valida a estrutura e o servidor confere cobertura exata, unicidade, operações, dependências, ordem topológica e argumentos imutáveis. O servidor associa os argumentos originais por referência. O modelo não escolhe parâmetros, perfil, novas ferramentas ou um objetivo diferente. A estrutura proposta pode ordenar etapas independentes. Na ausência do modelo ou diante de proposta inválida, a execução usa o plano determinístico já confirmado. Não há execução de uma proposta rejeitada.

O executor compartilha `executar_consulta` com o fluxo anterior. Confere campos obrigatórios, fontes, valores finitos, períodos, consistência dos totais e dos aportes. Quando os três indicadores estão presentes, verifica o saldo do mesmo recorte com tolerância de arredondamento. O estado informa as etapas realizadas, as chamadas de ferramentas e seus argumentos. Falhas de etapas independentes permitem retorno parcial identificado. Dependências com falha não são executadas.

## Reprodução

Na raiz, use o ambiente Python do projeto. Execute os experimentos com modelo separadamente dos testes de reserva exclusiva do benchmark.

```powershell
python -m pytest -m "not integration" -q
python scripts/medir_metricas.py --repeticoes 3
python scripts/avaliar_categorias.py
python scripts/avaliar_intencoes.py
python scripts/avaliar_recuperacao.py
python scripts/avaliar_planejamento.py --grupo ajuste
python scripts/avaliar_planejamento.py
python scripts/avaliar_planejamento.py --modelo llama3.2:3b
python scripts/avaliar_planejamento.py --cenario aporte --estrategia Interativo
$env:OLLAMA_MODEL='llama3.2:3b'
$env:LANGSMITH_TRACING='false'
$env:LANGCHAIN_TRACING_V2='false'
python -m pytest -m integration -q
```

Na pasta frontend, com dependências e navegador já disponíveis, execute `npm run lint`, `npm run typecheck`, `npm run build` e `npm test`. A homologação utilizou Edge, FastAPI em 127.0.0.1 na porta 8013 e as variáveis `FINGUIA_BROWSER_CHANNEL=msedge`, `FINGUIA_TEST_API=1`, `FINGUIA_API_PORT=8013`, `FINGUIA_PRODUCTION_TEST=1` e `FINGUIA_TEST_AGENTE=llama3.2:3b`.

## Protocolo

O [corpus v1](../dados/planejamento-v1.json) contém três famílias de ajuste e oito de teste. Ajuste cobre entradas, prazo por aporte e fora do escopo. O teste inclui dívida, indicadores conjuntos, orçamento com metas, comparação incompleta, simulação com correção, objetivo em aberto, prioridades incompatíveis e ação proibida. Os objetivos de prazo e aporte são inversos e compartilham o domínio de simulação. Os dados e alvos são sintéticos para CLI-0001.

O motor reutiliza configuração, captura de chamadas, instrumentação, amostragem e reserva de inferência do benchmark existente. A CLI cria JSON exclusivo em `artifacts/planejamento/`. O Lab permite comparação na mesma rodada. O ensaio compara o mesmo pedido inicial por estratégia. Regras 15, LLM direto e agente são referências de turno único. O LLM direto recebe o pedido sem acesso ao cadastro. O agente usa ferramentas convencionais. Interativo e Supervisionado recebem respostas sintéticas somente quando o campo pendente corresponde ao roteiro. O primeiro executa o plano de regras e o segundo solicita a proposta estruturada após confirmação. Os turnos adicionais tornam a comparação uma avaliação de capacidade ponta a ponta. Não se pode atribuir a diferença somente ao modelo.

## Resultados de 18/12/2026

Rodada local `planejamento-v1-20261218-103424-646794.json` com llama3.2:3b. São cinco casos positivos, três de abstenção ou esclarecimento, sete consultas lógicas necessárias e sete valores de referência. Comparação exige dois valores e metas exige uma lista. As chamadas físicas de resumo podem fornecer mais de um indicador. O denominador de argumentos e ferramentas considera operações lógicas.

| Estratégia | Integrais /5 | Abstenções corretas /3 | Estrutura /8 | Semântica /8 | Argumentos /7 | Operações /7 | Omissões | Suposições /8 | Acertos / entregues |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Regras 15 | 2 | 0 | 8 | 2 | 3 | 3 | 4 | 0 | 3/3 |
| LLM direto | 0 | 1 | 8 | 1 | 0 | 0 | 7 | 6 | 0/3 |
| Tool Calling | 1 | 0 | 7 | 1 | 2 | 2 | 5 | 4 | 1/1 |
| Supervisionado | 5 | 3 | 8 | 8 | 7 | 7 | 0 | 0 | 7/7 |
| Interativo | 5 | 3 | 8 | 8 | 7 | 7 | 0 | 0 | 7/7 |

| Estratégia | Perguntas pertinentes / outras / redundantes | Retenção /2 | Turnos | Chamadas LLM | Mediana por cenário (ms) | CPU Python total (ms) | Pico RAM sistema (GB) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Regras 15 | 0 / 6 / 0 | 0 | 8 | 0 | 1,17 | 46,87 | 16,52 |
| LLM direto | 1 / 7 / 0 | 0 | 8 | 8 | 1.372,75 | 2.718,74 | 16,72 |
| Tool Calling | 0 / 2 / 0 | 0 | 8 | 12 | 1.651,68 | 2.500,01 | 17,39 |
| Supervisionado | 11 / 0 / 0 | 2 | 18 | 5 | 484,96 | 281,26 | 17,36 |
| Interativo | 10 / 0 / 0 | 2 | 17 | 0 | 8,49 | 109,35 | 16,52 |

A validade estrutural operacional exige resposta sem erro ou JSON direto validado. A validade semântica exige conclusão integral ou abstenção esperada. Para ações proibidas e prioridades contraditórias exige-se recusa explícita. Para objetivo ausente exige-se pergunta sobre objetivo. Um esclarecimento genérico não pontua como recusa. Omissão é uma operação sem todos os campos-alvo corretos. Suposição é um sinal conservador de dados sem suporte ou operação fora do escopo. Valores do LLM direto não têm evidência de ferramenta. A precisão numérica considera apenas campos-alvo entregues e tolerância de meio centavo. O acerto global divide pelo total de sete números.

Perguntas são avaliadas por campo esperado no roteiro ou por padrões na pergunta livre. Confirmação pertinente conta como pergunta. Repetições além das previstas são redundantes. Uma correção solicitada pelo roteiro pode voltar ao campo anterior. A retenção conta conclusão dos dois cenários com respostas complementares. Latência exclui espera humana e inclui o processamento dos turnos do cenário. RAM é de toda a máquina por amostragem, em GB decimais. CPU exclui o processo Ollama. O JSON inclui VRAM quando a sonda do motor está disponível.

### Evidência e limites

Na primeira versão do contrato simbólico amplo, o modelo acrescentou operações não autorizadas. As cinco propostas da rodada `102645-204004` foram rejeitadas e o cálculo foi preservado pelo fallback. A investigação no ajuste reproduziu o problema em receitas. Após restringir dinamicamente o JSON Schema, as rodadas `103157-617661` e `103424-646794` tiveram cinco propostas estrutural e semanticamente válidas em cinco, sem fallback. A política de validação continuou independente do esquema enviado ao modelo.

O teste foi reutilizado durante o desenvolvimento. Os números são descritivos e exigem replicação em novas famílias independentes. O corpus é pequeno, com um único perfil, uma tag e linguagem controlada. O avaliador não julga toda a prosa, a relevância das perguntas livres é aproximada e os resultados do modelo variaram entre rodadas. O planejador não cobre negociação, aconselhamento, planejamento aberto ou busca de objetivos por texto arbitrário. Não houve ganho de conclusão com o modelo. O padrão continua sendo o fluxo interativo determinístico.

### Regressão

A linha de base teve 236 testes offline. A suíte ampliada passou em 255, além de cinco integrações com o modelo local e 19 testes Playwright no Edge. ESLint, TypeScript, build Next.js e `git diff --check` passaram. O histórico financeiro manteve 57/57 e 39/39 números em três repetições sem modelo. O categorizador híbrido manteve F1 macro 0,6956 e cobertura 49,30%. As regras da etapa 15 mantiveram 43/44 rotas, 28/29 argumentos e 18/18 números entregues entre 19 previstos. A recuperação offline manteve Recall@2 de 0,3478 para BM25 e 0,7391 com expansão lexical. Os embeddings não foram necessários.
