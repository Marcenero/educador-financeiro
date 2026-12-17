# FinGuia · Categorização revisável

## Decisão da etapa 14

A importação pessoal do Next.js usa regras seguidas de RapidFuzz. O critério foi ampliar a cobertura das regras sem introduzir sugestões erradas nas classes desconhecidas e ambíguas da validação. O híbrido passou de 21 para 38 sugestões corretas em 70 casos de validação. Na avaliação de teste, passou de 20 para 35 em 71. As 35 sugestões aceitas pelo algoritmo coincidiram com os rótulos sintéticos. A amostra pequena e construída manualmente limita qualquer extrapolação desse resultado.

### Taxonomia e precedência

As 246 linhas dos perfis de demonstração usam alimentação, moradia, saúde, lazer, compras, transporte, investimento, trabalho, imprevistos, educação, dívidas e renda. As chaves internas são minúsculas e sem acentos. O CSV de exemplo inclui Renda, Moradia, Alimentação e Lazer. Os arquivos pessoais admitem rótulos livres.

1. A correção manual vale para a linha daquele rascunho. Ela sobrevive ao remapeamento no mesmo arquivo.
2. Uma categoria preenchida no arquivo permanece como foi importada, inclusive o texto explícito “Sem categoria”.
3. [O categorizador](../src/categorizacao.py) reaproveita a normalização do roteador, remove pontuação e números isolados da chave de comparação e mantém a descrição original. Dicionários e expressões regulares reconhecem termos, estabelecimentos e abreviações. Por exemplo, Uber Eats e Uber viagem pertencem a categorias distintas.
4. Termos conflitantes, intermediários como Mercado Pago, transferências, resgates, faturas e estornos sinalizam revisão. PIX sozinho é insuficiente para decidir a categoria. A classificação mantém tipo, valor e participação nos totais. Verifique se há dupla contagem antes de confirmar. Se for necessário excluir uma linha, ajuste o arquivo de origem.
5. Na ausência de uma regra conclusiva ou bloqueio, o RapidFuzz compara palavras de pelo menos seis caracteres com termos simples de pelo menos sete. Usa `fuzz.ratio`, agrupa a melhor nota por categoria, descarta notas abaixo de 82 e exige nota mínima de 90 e vantagem de oito pontos sobre a segunda categoria. O índice mede semelhança textual. Não há calibração probabilística.
6. A abstenção conserva “Sem categoria” e indica revisão. A pessoa pode editar qualquer linha, inclusive as sugeridas, ou confirmar o conjunto com pendências.

## Fluxo HTTP e privacidade

O [importador Python](../src/importacao.py) compartilhado com o Streamlit valida CSV e XLSX. A categorização é aplicada pelo [adaptador FastAPI](../src/api_pessoal.py) após a validação, antes de publicar a prévia. O fluxo original do Streamlit continua independente. O Lab usa apenas cenários sintéticos.

- `POST /v1/pessoal/previa` retorna a primeira página, com até 15 linhas, número de pendências, categorias disponíveis e totais de paginação. Cada linha traz `linha`, `categoria`, `origem`, `motivo`, `revisao` e `score` opcional. A numeração começa em 1 e segue as movimentações importadas.
- `POST /v1/pessoal/revisao` recebe `previa_id`, `pagina` e `somente_pendentes`. Para editar, acrescente `"correcao": {"linha": 2, "categoria": "Cursos"}`. A categoria deve ter entre 1 e 80 caracteres visíveis. A correção emite um novo UUID. Uma versão antiga recebe HTTP 409. Reabra a tela para recuperar a prévia atual por `GET /v1/pessoal/rascunho`.
- `POST /v1/pessoal/confirmacao` exige o UUID atual. Só então o novo conjunto substitui a versão anterior no painel, nas transações, no orçamento e no assistente. A confirmação aceita conjuntamente as sugestões exibidas nas várias páginas. Uma edição na prévia não altera o conjunto confirmado anterior.
- A API mantém as [proteções da sessão](14-importacao-e-homologacao.md). Nenhuma correção alimenta o corpus, o dicionário global, um modelo, o histórico do Lab ou o armazenamento do navegador. A revisão não utiliza LLM, auditoria de interação ou chamadas externas. A API descarta as correções com o rascunho e conserva a categoria confirmada apenas em memória até substituição, remoção ou expiração.

## Experimento reproduzível

Execute `python scripts/avaliar_categorias.py` com as dependências de `requirements.txt`. Cada execução cria um JSON exclusivo em `artifacts/categorias/` com versão, hash do CSV, métricas, ordem das classes e matrizes de confusão. No [FinGuia Lab](09-finguia-lab.md), abra **Classificadores → Avaliar classificadores** para comparar os conjuntos e exportar os resultados. O experimento não acessa o diretório de benchmarks de Ollama.

O [corpus categorias-v1](../dados/categorias-v1.csv) contém grupos de descrições sintéticas em português, separados por estabelecimento antes de gerar variantes. Cada grupo rotulado produz a descrição original, uma abreviação com prefixo de pagamento e uma grafia com um caractere omitido. Os casos de abstenção são individuais. A distribuição de treino varia de 6 a 24 exemplos por classe. A separação é fixa. O gerador rejeita duplicatas normalizadas e os testes verificam a separação das famílias.

| Conjunto | Grupos categorizáveis | Abstenções esperadas | Total |
| --- | ---: | ---: | ---: |
| Treino | 44 | 0 | 132 |
| Validação | 21 | 7 | 70 |
| Teste | 21 | 8 | 71 |

O [avaliador](../src/avaliacao_categorias.py) ajusta vocabulários, IDF e modelos apenas no treino. Concatena TF-IDF de palavras de 1 a 2 termos e de caracteres de 3 a 5 dentro de palavras. A estratégia de cosseno escolhe o vizinho de treino mais próximo com similaridade mínima de 0,35. MultinomialNB usa alfa 0,1. Regressão logística e LinearSVC usam pesos balanceados e semente 14. Os três classificadores sempre escolhem uma das 12 categorias. A comparação isolada de RapidFuzz mantém o veto a transferências e ajustes. Nenhum modelo treinado é salvo.

## Resultados de 17/12/2026

A acurácia inclui as abstenções esperadas corretamente identificadas. Precisão, recall e F1 são médias macro nas 12 categorias financeiras, com zero em divisões indefinidas. Cobertura é a fração de entradas com sugestão. Indevidas contam sugestões para casos cuja resposta esperada era abstenção. Na matriz, linhas representam o esperado e colunas a previsão, incluindo “Sem categoria”.

| Estratégia | F1 validação | Acurácia teste | Precisão | Recall | F1 teste | Cobertura | Abstenção | Indevidas |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Regras | 0,5000 | 39,44% | 1,0000 | 0,3264 | 0,4917 | 28,17% | 71,83% | 0 |
| RapidFuzz | 0,5718 | 50,70% | 0,7292 | 0,4398 | 0,5429 | 45,07% | 54,93% | 2 |
| **Regras + RapidFuzz** | **0,7139** | **60,56%** | **1,0000** | **0,5463** | **0,6956** | **49,30%** | **50,70%** | **0** |
| TF-IDF cosseno | 0,8205 | 87,32% | 0,9370 | 0,9792 | 0,9552 | 92,96% | 7,04% | 6 |
| Naive Bayes | 0,7824 | 88,73% | 0,9226 | 1,0000 | 0,9570 | 100% | 0% | 8 |
| Logística | 0,7824 | 88,73% | 0,9402 | 1,0000 | 0,9669 | 100% | 0% | 8 |
| SVM linear | 0,7824 | 88,73% | 0,9226 | 1,0000 | 0,9570 | 100% | 0% | 8 |

A latência por item corresponde à mediana de 30 lotes aquecidos dividida por 71. CPU indica o tempo médio do processo por lote. O pico de alocação Python foi medido em uma passagem separada com `tracemalloc`. Essas medições excluem treinamento, carregamento de bibliotecas, HTTP e memória nativa fora do rastreamento. O custo pode variar por máquina e a resolução do relógio de CPU limita a precisão.

| Estratégia | ms/item | CPU ms/lote | Pico Python KiB |
| --- | ---: | ---: | ---: |
| Regras | 0,0079 | 0,52 | 2,52 |
| RapidFuzz | 0,0071 | 0,52 | 2,32 |
| Híbrido | 0,0099 | 0,52 | 2,52 |
| TF-IDF cosseno | 0,0312 | 2,60 | 239,52 |
| Naive Bayes | 0,0266 | 2,08 | 248,15 |
| Logística | 0,0274 | 1,56 | 248,15 |
| SVM linear | 0,0268 | 1,56 | 85,19 |

### Limitações

Os modelos supervisionados reconheceram os 63 casos categorizáveis de teste, mas também atribuíram rótulos aos oito casos ambíguos ou desconhecidos. As formas de abreviar e introduzir erros seguem os mesmos padrões nas partições. Isso favorece os n-gramas de caracteres. Os 132 exemplos de treino representam apenas 44 famílias, com duas famílias nas classes mais raras. A avaliação mede situações controladas, sem variação temporal ou amostragem de extratos reais.

A estratégia selecionada deixou 36 itens para revisão, incluindo 28 com classe conhecida. Um próximo experimento deve ampliar as famílias e os formatos de extrato sintéticos, incluir mais falsos amigos, avaliar limiares de rejeição na validação e reservar um novo conjunto de teste independente antes de promover qualquer classificador.
