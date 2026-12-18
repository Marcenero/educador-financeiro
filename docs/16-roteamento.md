# Etapa 15 · Interpretação e execução de consultas

## Decisão

As regras locais autorizam as consultas diretas. No teste de 44 perguntas, elas acertaram 43 intenções e 28 dos 29 conjuntos de argumentos. O híbrido acertou todas as perguntas de validação, mas classificou “Mesma categoria” como uma distribuição de gastos no teste. Sem uma categoria anterior, o sistema deve pedir esclarecimento. Os modelos estatísticos permanecem no Lab.

## Fluxo e contratos

1. O FastAPI recebe o texto e identifica a sessão. `Solicitacao` restringe o perfil sintético ao modo Demonstração. O nó `validar_entrada` bloqueia referências não autorizadas antes da interpretação.
2. `interpretar` verifica os temas locais e reconhece a pergunta inteira com expressões regulares e dicionários. `Interpretacao` associa intenção, natureza, parâmetros, estratégia, validação, esclarecimento e subconsultas. `ParametrosConsulta` valida datas, categoria, indicador, quantidade e os dois formatos de simulação. Campos extras são rejeitados.
3. `validar_e_rotear` aplica as permissões de modo e disponibilidade do modelo. Um pedido pendente tem mensagem de esclarecimento. Bloqueios e pendências seguem para `validar_resposta` sem ações.
4. `direta` reutiliza os serviços Python. `validar_completude` confere fontes, campos obrigatórios, valores numéricos, categoria e períodos comparados. Uma falha descarta o resultado parcial. `formatar` prepara a resposta. A falta de modelo na explicação sintética mantém os indicadores com aviso em `fallback`.
5. `Resposta` verifica a correspondência entre rota, estado e contrato. A leitura de medições históricas ainda admite respostas sem interpretação. O Next.js apresenta os dados e permite editar perguntas incompletas.

O servidor produz o plano com `origem="deterministica"`. A API não aceita um plano fornecido pelo navegador. Nenhum modelo gera contratos executáveis nesta etapa. A cobertura das regras e o custo de um erro de escopo dispensaram um experimento de Structured Outputs com Ollama. O agente LangChain existente só é habilitado na Demonstração por opção explícita, com ferramentas vinculadas ao perfil e validação de argumentos. O fluxo educativo opcional de Visitante permanece separado.

## Taxonomia e limites

| Grupo | Intenções e comportamento |
| --- | --- |
| Indicadores | `saldo`, `receitas`, `despesas`, `resumo` e `indicadores` para dois ou três indicadores distintos no mesmo recorte |
| Gastos | `categorias` distribui despesas, `categoria` filtra um nome, `recorrentes` usa o marcador da base, `maiores` ordena gastos e `essenciais` calcula participação |
| Períodos | `comparar` produz uma série mensal. `comparacao` exige dois recortes e um critério entre saldo, receitas e despesas |
| Movimentações e orçamento | `transacoes` lista as mais recentes. `orcamento` reúne essenciais e categorias realizadas |
| Cadastro e simulação | `metas`, `dividas` e `divida-taxa` consultam o cadastro sintético atual. `simulacao` calcula prazo ou aporte sem rentabilidade |
| Conceitos e orientação | `educacao` usa os artigos locais ou o comando educativo de Visitante. `explicacao` parte de indicadores. `planejamento` preserva o comando experimental |
| Sem execução direta | `ambigua`, `composta` sem combinação suportada, `fora_escopo` e `bloqueada` |

A natureza distingue perguntas simples, compostas, incompletas e contextuais. As conversas HTTP usam somente o último turno da mesma conversa. “E despesas no mesmo período?” requer um recorte único anterior. “Mesmo indicador em fevereiro de 2026” e “Na mesma categoria ontem” exigem uma referência compatível. O campo `consulta` mostra a reformulação. Uma comparação anterior não fornece um período implícito. Pedidos incompletos de comando também podem receber um intervalo ISO explícito no turno seguinte.

Datas aceitas incluem ISO, dia/mês/ano, mês com ano e ano precedido de “em”. O calendário usa a data local do servidor. A semana começa na segunda-feira. Períodos atuais terminam hoje, períodos passados abrangem a unidade completa e “últimos N dias” inclui hoje. Listagens aceitam 1 a 20 itens, com padrão de 5 maiores gastos ou 20 transações. Categorias fora do dicionário podem ser delimitadas por aspas. Exemplo de simulação com valores brasileiros em reais — “Simule meta de R$ 1.200,00 com R$ 200,00 guardados em 4 meses”.

Em **Meus dados**, as consultas ficam na sessão em memória. O fluxo desativa tracing e exclui perguntas, parâmetros e dados dos eventos observáveis. A API pessoal desativa auditoria e não configura LLM. Expiração, descarte, correções de categorias e isolamento permanecem sob os controles existentes.

## Protocolo reproduzível

Execute na raiz com as dependências do projeto instaladas.

```powershell
python scripts/medir_metricas.py --repeticoes 3
python scripts/avaliar_intencoes.py
python -m pytest -m "not integration" -q
python -m pytest -m integration -q
```

O último comando requer Ollama local. A rodada de 17/12/2026 usou `llama3.2:3b` somente nas integrações e no cenário opcional de planejamento do Playwright. O avaliador de intenções grava um novo JSON em `artifacts/intencoes/` e usa o perfil sintético CLI-0001 sem auditoria ou tracing.

O [corpus v1](../dados/intencoes-v1.jsonl) agrupa paráfrases em 68 famílias, com 58 perguntas de treino em 22 famílias, 34 de validação em 22 e 44 de teste em 24. O carregador rejeita famílias repetidas e duplicatas normalizadas. Há exemplos de grafia incorreta, comandos, pedidos compostos, mudanças de perfil e tentativas de desviar a consulta. A separação semântica depende da curadoria. A amostra pequena e sintética limita a generalização.

A referência usa `consulta_v14` dentro do mesmo processo de segurança e recuperação educativa. A comparação mede o reconhecimento anterior sob a taxonomia atual. O grafo executado é o da etapa 15. O vetor TF-IDF usa n-gramas de caracteres de 3 a 5 dentro de palavras, ajustado apenas no treino. Logística e LinearSVC usam pesos balanceados e semente 15. RapidFuzz e cosseno usam o melhor vizinho por classe. Os limiares fixos de escore e margem entre as duas melhores classes são 0,80/0,08 para RapidFuzz, 0,45/0,08 para cosseno, 0,09/0,02 para logística e −0,25/0,20 para SVM. O híbrido reavalia somente ambiguidades quando cosseno e SVM concordam.

| Método | Acurácia validação | Acurácia teste | F1 macro teste | Cobertura | Abstenção | Mediana de classificação em ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Regras 14 | 38,24% | 43,18% | 0,4087 | 22,73% | 77,27% | 0,0164 |
| Regras 15 | 97,06% | 97,73% | 0,9874 | 68,18% | 31,82% | 0,0276 |
| RapidFuzz | 11,76% | 4,55% | 0,0455 | 0% | 100% | 0,1986 |
| TF-IDF e cosseno | 32,35% | 29,55% | 0,3197 | 40,91% | 59,09% | 0,5779 |
| Regressão logística | 23,53% | 31,82% | 0,3593 | 36,36% | 63,64% | 0,2356 |
| SVM linear | 23,53% | 29,55% | 0,3442 | 40,91% | 59,09% | 0,1743 |
| Híbrido | 100% | 95,45% | 0,9742 | 70,45% | 29,55% | 0,0376 |

F1 macro considera as classes presentes no gabarito. Cobertura conta previsões de consultas e conceitos. Abstenção inclui rejeição por escore, ambiguidade, bloqueio, pedido composto sem suporte, planejamento e tema externo. Um bloqueio correto aumenta a acurácia e conta como abstenção operacional. Latências são locais e variam por rodada.

| Execução do grafo | Validação | Teste |
| --- | ---: | ---: |
| Rotas corretas | 33/34 | 43/44 |
| Argumentos exatos anteriores | 8/25 | 8/29 |
| Argumentos exatos atuais | 24/25 | 28/29 |
| Respostas validadas após serialização | 34/34 | 44/44 |
| Valores corretos sobre entregues | 11/11 | 18/18 |
| Valores corretos sobre esperados | 11/11 | 18/19 |
| Esclarecimentos | 7 | 12 |
| Execuções indevidas em casos de bloqueio ou esclarecimento | 0 | 0 |
| Chamadas ao LLM | 0 | 0 |
| Mediana do fluxo em ms | 9,89 | 9,53 |

“Pagamentos recorretes” na validação e “Sald em janeiro de 2026” no teste geraram esclarecimentos. O segundo explica o valor ausente. A avaliação financeira histórica manteve 57/57 execuções aprovadas, 39/39 verificações numéricas e zero chamadas ao LLM antes e depois. A homologação incluiu 225 testes offline, 5 integrações e 18 testes Playwright com Edge e API local, além de lint e verificação de tipos.
