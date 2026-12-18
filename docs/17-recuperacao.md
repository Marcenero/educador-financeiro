# Etapa 16 · Recuperação educativa local

## Acervo e evidência

A versão 1 em `src/conhecimento.py` contém seis resumos em português. Cada artigo tem identificador estável, título, texto, termos, sinônimos, URL institucional, versão e data de revisão editorial. A data de revisão do FinGuia é distinta da data de publicação da fonte. Ao alterar texto ou fonte, preserve o identificador, incremente a versão e atualize a revisão.

Reserva de emergência, orçamento pessoal, liquidez e juros compostos conservam os textos anteriores. Os dois novos resumos foram redigidos com base nas explicações do [Banco Central sobre inflação](https://www.bcb.gov.br/controleinflacao/oqueinflacao) e do [Portal do Investidor sobre diversificação](https://www.gov.br/investidor/pt-br/penso-logo-invisto/nocoes-fundamentais-de-investimento-construindo-um-futuro-financeiro-solido). A aplicação usa os resumos locais. Abrir a fonte é opcional.

## Caminho da pergunta

1. LangGraph valida o modo e a entrada. A interpretação consulta a base fechada. A busca lexical exige cobertura da expressão completa, inclusive quando há dois conceitos. Assim, “liquidez e qual meu saldo?” não vira uma resposta parcial sobre liquidez.
2. A referência usa os termos originais com FTS5 em memória e BM25 sobre o mesmo acervo de seis artigos. O método lexical amplia as formas de perguntar, remove acentos, mapeia sinônimos e aceita uma palavra de pelo menos seis letras com razão RapidFuzz de 86 ou mais e um único conceito candidato. Essa razão mede semelhança textual. Só termos cadastrados entram na consulta SQLite. Na ausência de FTS5, a lista de conceitos aprovados é ordenada pelo cadastro.
3. A API e o assistente usam a expansão lexical. O endpoint `POST /v1/conhecimento` aceita, por exemplo, `{"pergunta":"Colchão financeiro","metodo":"lexical","top_k":2}`. Os métodos HTTP são `lexical` e `bm25`. O limite vai de 1 a 6, com padrão 6. A resposta é uma lista com id, título, texto, fonte, versão e revisão. Uma lista vazia indica evidência insuficiente.
4. No grafo, apenas o Visitante com o prefixo `/educacao ` e configuração interna explícita de `Contexto(recuperacao="hibrida")` ou `"semantica"` pode experimentar vetores. O limite experimental é dois. Meus dados e Demonstração usam o caminho lexical. Consultas financeiras seguem pelos serviços já existentes. O Lab usa exclusivamente o CSV sintético.
5. A resposta educativa é extrativa. O grafo filtra os artigos pelo acervo e valida o texto integral e as fontes contra as referências recuperadas. O resultado inclui método e versões em `dados`. Nenhum documento é instrução de ferramenta ou prompt. Sem evidência, o Assistente pede esclarecimento. O comando `/educacao` também segue essa política, inclusive com modelo de chat configurado. Os artigos curtos dispensaram síntese generativa. Uma etapa futura de geração exigirá autorização e avaliação de fidelidade independente.

## Vetores e fusão

O cliente do [Ollama local](https://docs.ollama.com/api/embed) confere instalação e capacidade de embedding, exige loopback e recusa redirecionamento e modelos remotos. O processo mantém em memória apenas as matrizes do corpus, com chave por endereço, digest, segmentação e acervo. Não há gravação de consultas vetorizadas, históricos de usuário ou importações no índice. O relatório do Lab contém somente perguntas sintéticas.

Cada entrada usa título e texto. Os vetores float32 de 768 dimensões são normalizados em L2. A busca exata usa produto matricial com NumPy. Foram comparados seis documentos inteiros e 14 frases acompanhadas de título, com máximo por documento e retorno do artigo inteiro para manter o contexto. Os índices ocupam 18.432 e 43.008 bytes de matriz. A escala atual dispensa a instalação e manutenção de FAISS ou Chroma.

No ajuste, a maior similaridade de uma pergunta negativa com um artigo inteiro foi 0,494. O corte escolhido foi 0,50, aplicado também à variante por frase para comparação. O cosseno não é probabilidade de acerto. A estratégia híbrida soma `1 / (60 + posição)` por ranking, começando em 1, com uma entrada por artigo. A fusão RRF evita somar cosseno e BM25. O parâmetro 60 foi fixado sem otimização. Com indisponibilidade ou vetores inválidos, o grafo informa o retorno à busca lexical. O avaliador descarta a estratégia afetada para evitar contabilizar esse retorno como desempenho neural.

## Avaliação reproduzível

Execute na raiz do projeto com o ambiente Python ativo.

```powershell
python scripts/avaliar_recuperacao.py
python scripts/avaliar_recuperacao.py --ollama
```

O segundo comando pressupõe o modelo já disponível. Ambos gravam JSON com data e hora em `artifacts/recuperacao/`. A página **Recuperação** do FinGuia Lab permite inspecionar alvos, ranking, scores, fontes, latência e recursos. As páginas de intenções, categorização e benchmarks permanecem separadas.

O arquivo [recuperacao-v1.csv](../dados/recuperacao-v1.csv) reúne 47 perguntas sintéticas. O ajuste usa oito positivas e seis negativas. O teste usa 23 positivas, incluindo duas com dois alvos, e dez negativas. Há definições, erros, paráfrases, ambiguidades e assuntos ausentes. Os conjuntos compartilham temas e têm perguntas distintas. Os rótulos são editoriais, sem revisão externa. O tamanho reduzido e a presença de sinônimos cadastrados limitam a generalização.

As médias usam as positivas. Precision@2 divide acertos por dois mesmo com menos retornos. Recall@2 divide pelos alvos da pergunta. MRR@2 considera a primeira posição correta e nDCG@2 usa relevância binária com desconto logarítmico. Ausência de resultado em uma positiva vale zero. As recusas são medidas nas negativas separadamente. Todas as estratégias recusaram 10 de 10 no teste.

| Método | P@2 | Recall@2 | MRR@2 | nDCG@2 | Mediana ms, rodada 1 | Mediana ms, rodada 2 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| BM25 original | 0,2174 | 0,3478 | 0,3478 | 0,3478 | 0,01 | 0,01 |
| Lexical ampliada | 0,4130 | 0,7391 | 0,7391 | 0,7391 | 0,20 | 0,22 |
| Semântica | 0,2826 | 0,5217 | 0,5652 | 0,5316 | 168,42 | 132,45 |
| Híbrida | 0,4565 | 0,8261 | 0,8261 | 0,8261 | 210,89 | 201,53 |
| Semântica por frase | 0,2391 | 0,4783 | 0,4783 | 0,4783 | 141,18 | 107,38 |

As duas execuções de 18/12/2026 reproduziram o ranking agregado. Os tempos incluem as chamadas locais e verificação do modelo, com índice aquecido pelo ajuste. A CPU medida por process_time engloba somente o processo Python e pode registrar zero em consultas rápidas. O servidor informou 673.552.793 bytes alocados em VRAM via /api/ps. Não foi medido o pico de RAM total nem o desempenho em CPU isolada.

O [EmbeddingGemma 300M](https://ollama.com/library/embeddinggemma) autorizado ocupou 621.875.917 bytes em disco, com digest iniciado em `85462619ee72`. O planejamento reservou 1–2 GB livres para inferência. O [MiniLM multilíngue](https://huggingface.co/sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2/blob/main/model.safetensors) foi considerado apenas em termos de requisitos, com pesos de aproximadamente 471 MB, Sentence Transformers, PyTorch e estimativa de 1–2 GB livres. Instalação, consumo e latência dessa alternativa permanecem sem avaliação prática.

## Decisão

A fusão resolveu duas perguntas adicionais sobre despesas inesperadas e acompanhamento das contas. Quatro perguntas positivas continuaram sem resposta. O ganho de duas perguntas, a latência e a dependência de um modelo adicional justificam manter a expansão lexical como padrão. O próximo experimento deve usar novas perguntas de diferentes autores, mais negativas próximas aos temas e medições de início a frio. A referência deve permanecer disponível offline.
