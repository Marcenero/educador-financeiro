# FinGuia · Etapa 11

**Etapa 11 concluída.** A identidade consolidada foi aprovada com azul pastel, superfícies claras suaves, grafite no modo escuro e azul para educação, conversa e IA. O [Design System](../design-system/finguia/MASTER.md) orienta a [implementação da etapa 12](12-frontend-e-onboarding.md).

- [Protótipo navegável](prototipo-finguia/index.html). Abra o HTML com o CSS e o JavaScript na mesma pasta. Use **Aparência** para comparar os temas claro e escuro. O seletor **Direção visual** inclui as três referências anteriores.
- [Design System consolidado](../design-system/finguia/MASTER.md) e regras por página.
- [Arquitetura de informação, componentes React, Next.js e FastAPI](11-planejamento-frontend.md).

## Identidade consolidada · azul pastel

A visão geral mantém o saldo na abertura e títulos editoriais do Caderno Financeiro. Do Painel Financeiro vem o agrupamento compacto de entradas e saídas junto à série mensal. Do Guia de Bolso vêm as consultas de exemplo, os atalhos do assistente e a conexão com a base educativa. Os títulos continuam com a hierarquia serifada da proposta editorial e os controles usam a fonte do sistema no protótipo.

| Uso | Claro | Escuro |
| --- | --- | --- |
| Marca | Azul pastel `#C9DFF4` | Azul suave `#AFC9E3` |
| Ações e links | Azul `#315981` | Azul suave `#AFC9E3` |
| Fundo e superfícies | `#F5F8FB`, `#FFFFFF`, `#EDF3F9` | Grafite `#181818`, `#212121`, `#2A2A2A` |
| Seleção e saldo | Azul suave `#E5EFF9` | Grafite `#2A2A2A`, com indicador azul |
| Educação, conversa e IA | Azul suave `#EDF3F9`, acento azul `#315981` | Grafite `#2A2A2A`, acento azul `#AFC9E3` |
| Entradas e saídas nos gráficos | Verde `#527B63`, rosa `#9A6474` | Verde `#92B39E`, rosa `#CDA6B0` |
| Alertas | Amarelo suave `#FBF2D9`, texto `#6F521C` | Grafite `#2A2A2A`, texto `#D9BF8E` |

O azul pastel ocupa o monograma, a seleção e o saldo no tema claro. O azul de ação tem contraste próprio para texto e controles. No escuro, a profundidade vem dos três planos grafite. As cores semânticas aparecem em valores, avisos e gráficos, acompanhadas de sinais numéricos, rótulos, legendas e hachuras nas barras de saída.

Educação, conversa e IA compartilham os tokens de ação e superfície da identidade principal. Ícones de livro, balão de conversa e chip acompanham os títulos. A busca `accessible color contrast` da UI/UX Pro Max orientou a medição de contraste e o uso de rótulos junto à cor. O resultado `chat-circle` da busca de iconografia orientou o uso do balão decorativo ao lado de texto explícito.

A consulta `personal finance pastel dashboard` em **UI/UX Pro Max** trouxe Minimalism & Swiss Style para hierarquia e espaçamento. A busca `soft pastel dashboard` trouxe Claymorphism como referência de paleta e Bento Box Grid como referência de módulos com tamanhos diferentes. A consolidação adota a paleta suave e a organização em cartões opacos. As buscas de contraste e de barras por categoria orientaram os rótulos e a tabela equivalente.

### Capturas e validação da consolidação

| Tela | Claro | Escuro |
| --- | --- | --- |
| Visão geral, 1440 px | [Imagem](prototipo-finguia/capturas/visao-geral-claro.png) | [Imagem](prototipo-finguia/capturas/visao-geral-escuro.png) |
| Assistente, 1440 px | [Imagem](prototipo-finguia/capturas/assistente-claro.png) | [Imagem](prototipo-finguia/capturas/assistente-escuro.png) |
| Base educativa, 375 px | [Imagem](prototipo-finguia/capturas/base-educativa-mobile-claro.png) | [Imagem](prototipo-finguia/capturas/base-educativa-mobile-escuro.png) |

No Chrome, percorri as dez telas nos dois temas a 320, 375, 768, 1024 e 1440 px. As 100 combinações couberam na largura da página. Entre os 116 pares de contraste medidos, os mínimos no tema claro foram **5,15:1** para texto e **3,50:1** para elementos não textuais. No escuro, foram **6,56:1** e **3,49:1**, respectivamente. Conferi Tab e foco visível, estados de interação, fechamento do diálogo por Esc com retorno do foco, sinal dos valores negativos e distinção entre as barras sólidas e listradas. Testei a alternância automática pela preferência do sistema e a recuperação das preferências locais. A validação com leitor de tela continua pendente.

O azul dos títulos e ícones de educação, conversa e IA tem contraste de **6,53:1** na superfície clara e **8,40:1** na superfície escura. Comparei as capturas antes e depois do ajuste na Visão geral, no Assistente, na Base educativa e em Modelos locais. Nas três direções de referência e nos dois temas, as 24 comparações ficaram idênticas pixel a pixel.

## Três propostas de referência

| Direção | Paleta clara / escura | Tipografia para avaliação | Organização e experiência |
| --- | --- | --- | --- |
| **Caderno Financeiro** · recomendada | Papel `#F6F4EE`, pinho `#174D3E`, argila `#9A492F` / grafite `#181818` e pinho suave `#A7BFB3` | Newsreader nos títulos, Roboto na interface e cifras tabulares | Títulos editoriais, módulos em grade e áreas de leitura. A visão geral prioriza os números do período e coloca atalhos do assistente junto da análise. Favorece quem está aprendendo a interpretar os próprios dados. |
| **Painel Financeiro** | Gelo `#EFF3F9`, azul `#1E40AF`, violeta `#6538A0` / grafite `#181818` e azul suave `#AFBDD1` | Fira Sans com Fira Code em cifras e códigos | Abertura com série histórica e indicadores compactos. Filtros e tabela ficam próximos para quem acompanha os dados com frequência. Maior volume de informação visível na primeira dobra. |
| **Guia de Bolso** | Lavanda clara `#F5F0FA`, ameixa `#5B3685`, azul-petróleo `#0C6666` / grafite `#181818` e lavanda suave `#BFB1CD` | Poppins nos títulos e Open Sans na interface | A pergunta guiada e os próximos passos ocupam o primeiro plano. Bom para explorar conceitos e tirar dúvidas. A consulta direta a vários indicadores exige mais navegação. |

O **Caderno Financeiro** foi a recomendação da primeira revisão. A proposta consolidada preserva sua hierarquia editorial e incorpora padrões de organização e orientação das outras referências. As famílias previstas para empacotamento local continuam documentadas no Design System.

## Pesquisa aplicada

Buscas executadas no catálogo local da UI/UX Pro Max com `search.py`. A consulta inicial `personal finance dashboard education` sugeriu azul e verde para finanças pessoais, além de Glassmorphism e tipografia manuscrita. A segunda, `financial dashboard minimal`, trouxe Minimalism & Swiss Style, superfícies mais simples e Fira Code/Fira Sans. Dela foi persistida a estrutura `MASTER.md` + `pages/`; o conteúdo foi adaptado ao produto e ao estado de aprovação. As recomendações de landing page dessas duas consultas se aplicam à apresentação comercial e ficaram fora do fluxo do aplicativo.

| Consulta focada | Resultado aplicado |
| --- | --- |
| `style` · `finance dashboard accessible`, `minimal editorial swiss` | Inclusive Design para contraste, foco e indicadores com texto; grade e hierarquia suíça para o Caderno. Data-Dense Dashboard informa a variante Painel. |
| `color` · `personal finance` | O resultado Personal Finance Tracker informa o azul da variante Painel. Pinho e ameixa são adaptações originais para as outras direções. |
| `typography` · `friendly editorial readable`, `professional modern dashboard` | News Editorial, Dashboard Data e Modern Professional informam as três duplas. |
| `product` · `dashboard financial analytics`, `AI chatbot conversation assistant` | Os resultados Financial Dashboard e AI/Chatbot Platform informam a grade analítica e os controles visíveis do chat. Blocos estruturados e execução sem modelo são decisões do FinGuia. |
| `chart` · `time series trend`, `category comparison bar` | Linhas para séries com pontos suficientes e barras horizontais rotuladas para categorias. Resumo, legenda próxima e tabela alternativa. A busca inicial retornou Sankey e OHLC, formatos inadequados para os dados previstos. |
| `ux` · `onboarding multi-step progress`, `chat loading retry timeout`, `error recovery retry` | Progresso explícito, voltar e pular. Espera anunciada, repetição da consulta e ações concretas para recuperar a tarefa. As buscas específicas por offline não retornaram correspondência verificada. O tratamento de offline segue a orientação geral da skill e os limites locais da API. |
| `ux` · `focus not obscured` | Foco visível durante rolagem e navegação. O alvo de conformidade é WCAG 2.2 AA. [WCAG 2.2](https://www.w3.org/TR/WCAG22/). |
| `nextjs` · `local fonts client boundaries`; `react` · `semantic tables lists` | Fontes empacotadas, HTML semântico e estado interativo localizado. [Fontes no Next.js](https://nextjs.org/docs/app/getting-started/fonts) · [Componentes de servidor e cliente](https://nextjs.org/docs/app/getting-started/server-and-client-components). |

## Cenários para revisão

1. No **Onboarding**, explore como Visitante ou entre na Demonstração sem modelo. Depois retorne pelo menu, simule Ollama indisponível, escolha uma tag local manualmente e abra o diálogo de download. Altere a aparência e recarregue para conferir a retomada de preferências quando o navegador oferece armazenamento local.
2. Na **Visão geral**, compare as três direções com os mesmos dados. Abra o assistente a partir dos atalhos, compare o gráfico com sua tabela e mude o modo para ver os estados de dados indisponíveis ou de importação futura.
3. No **Assistente**, percorra resumo, categorias, simulação, fontes, esclarecimento e falha. Cada exemplo é pré-definido. O HTML funciona com dados fictícios, inclusive para recursos que aguardam contrato HTTP. A confirmação de download demonstra apenas a interação.

## Verificação desta revisão

No Chrome, percorri as dez telas em 320, 375, 768, 1024 e 1440 px, incluindo viewport em paisagem e preferência por movimento reduzido. Verifiquei 96 combinações de contraste de texto, ação, foco e contornos entre as três direções e os dois temas. Testei a saída sem modelo, a indisponibilidade do Ollama, a confirmação simulada de download, o fechamento do diálogo por Esc com retorno de foco, a recuperação de preferências e respostas do assistente com requisições HTTP externas bloqueadas. A validação com leitor de tela e a integração com o FastAPI ficam para a implementação.

## Revisão dos temas escuros

A base comum usa grafite `#181818`, superfícies `#212121` e planos elevados `#2A2A2A`. A diferença de luminosidade distingue a sidebar, os cartões e o destaque de saldo. O acento de cada direção aparece em links, botões principais, seleção de navegação, monograma e no filete do saldo. Os divisores são neutros e o contorno de foco tem contraste próprio. Gráficos usam cinzas próximos com barras sólidas e listradas, além de legenda e tabela. Sinais monetários e avisos em texto acompanham as cores semânticas.

No catálogo local da UI/UX Pro Max, a consulta de estilo `minimalism dark mode` trouxe Dark Mode (OLED). A revisão aproveitou a gradação escura e o foco visível, com grafite e acentos de baixa saturação adequados ao FinGuia. As consultas `dark mode text contrast`, `focus appearance contrast` e `compare categories pattern` orientaram a medição dos pares de cor, a distinção do foco e o uso de listras e legendas. Os [tokens completos](../design-system/finguia/MASTER.md#cores) incluem estados e cores de dados.

- **Claros.** 60 comparações antes e depois, nas dez telas e nas três direções a 375 e 1440 px, com imagens idênticas pixel a pixel no estado inicial de cada tela.
- **Escuros.** 150 combinações de tela, direção e largura, sem rolagem horizontal de página a 320, 375, 768, 1024 e 1440 px. A configuração de 768 × 375 px cobriu paisagem. Entre 150 pares de contraste medidos no Chrome, os menores valores foram **6,41:1 para texto** e **3,49:1 para elementos não textuais**.
- **Interação.** Nas três direções, conferi Tab com contorno visível de 3 px, estados de botão padrão, hover, pressionado e desabilitado, erro com mensagem, diálogo com Esc e retorno de foco, sinais monetários e listras das séries. Também conferi a alternância pela preferência do sistema, com os fluxos exercitados sob movimento reduzido. A revisão de acessibilidade cobriu teclado, semântica dos elementos verificados e contraste. A validação com leitor de tela permanece pendente.
