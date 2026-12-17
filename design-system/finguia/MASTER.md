# FinGuia · Design System

**Identidade visual aprovada na etapa 11.** As três direções anteriores estão registradas na [documentação da etapa 11](../../docs/10-etapa-11-identidade-e-ux.md). Ao trabalhar em uma tela, aplique este documento e o respectivo arquivo em `pages/`. A regra da página tem precedência no contexto daquela tela.

## Cores

Os componentes usam tokens por função. `primary` é o azul pastel da marca. `action` é o tom de leitura e interação para links e botões. O tema pode mudar os valores sem alterar os componentes.

| Token | Função | Claro | Escuro |
| --- | --- | --- | --- |
| `primary` | Azul da marca e pequenos marcadores | #C9DFF4 | #AFC9E3 |
| `action` | Links, controles selecionados e ação primária | #315981 | #AFC9E3 |
| `on-action` | Texto da ação primária | #FFFFFF | #181818 |
| `action-hover` | Ação primária sob o ponteiro | #274B71 | #C1D5EA |
| `action-pressed` | Ação primária pressionada | #203D5D | #98B5D1 |
| `bg` | Fundo da aplicação | #F5F8FB | #181818 |
| `surface` | Sidebar, cartões, campos e diálogos | #FFFFFF | #212121 |
| `raised` | Plano complementar | #EDF3F9 | #2A2A2A |
| `selection` | Navegação selecionada e cartão de saldo | #E5EFF9 | #2A2A2A |
| `text` | Títulos, corpo e cifras | #233345 | #E7E7E7 |
| `muted` | Texto secundário, eixos e legendas | #4F6072 | #B8B8B8 |
| `border` | Divisor decorativo | #D7E1EB | #393939 |
| `control` | Limite funcional de campos e controles | #758292 | #7D7D7D |
| `focus` | Contorno externo de foco | #315D88 | #C0D8F0 |
| `positive` | Entradas, sucesso e progresso de metas | #35624A | #A8C3B0 |
| `negative` | Valores financeiros negativos | #854C60 | #D7A7B3 |
| `warning` | Atenção e limites excedidos | #6F521C | #D9BF8E |
| `warning-soft` | Fundo de aviso | #FBF2D9 | #2A2A2A |
| `danger` | Falha, validação e ação destrutiva | #8B3F54 | #D8A1A9 |
| `info` | Indicador de informação complementar | #486988 | #ADC4DA |
| `education` | Títulos, links e ícones de educação, conversa e modelos de IA. Alias de `action` | #315981 | #AFC9E3 |
| `education-soft` | Superfície dos painéis de orientação, conversa e modelos de IA. Alias de `raised` | #EDF3F9 | #2A2A2A |
| `scrim` | Fundo atrás de modal | #182B41B3 | #000000B3 |
| `chart-entry` | Série de entradas, preenchimento sólido | #527B63 | #92B39E |
| `chart-exit` | Série de saídas, hachurada em gráficos agrupados | #9A6474 | #CDA6B0 |

### Aplicação dos tokens

- No claro, use azul pastel no monograma, no saldo e nas seleções, aplicando `action` em links e controles. No escuro, os três planos grafite organizam o conteúdo. A marca aparece em pontos de ação, no marcador do saldo e no indicador da rota atual.
- O foco usa um contorno de 3 px com afastamento de 3 px. Cenários selecionados têm também rótulo, peso do texto ou indicador de posição. Avisos de orçamento descrevem o limite ultrapassado em texto.
- Educação, conversa e IA compartilham o azul de ação. Os painéis de orientação, exemplos de consulta e seleção do modelo usam azul suave no claro e grafite no escuro. Livro, balão de conversa e chip acompanham rótulos explícitos e são decorativos para tecnologias assistivas. Verde, rosa e amarelo seguem reservados aos respectivos estados e dados semânticos.
- Entradas e saídas usam preenchimentos sólido e listrado quando agrupados. A legenda textual e a tabela equivalente acompanham o gráfico. Valores negativos preservam o sinal, inclusive quando apresentados com rosa. Um terceiro grupo, quando necessário, usa `info` e uma marcação distinta.
- Aparência segue a preferência do sistema até o usuário escolher Claro ou Escuro. Preserve a escolha localmente e aplique o tema também a formulários nativos.

## Tipografia e densidade

- Newsreader 500/600 para títulos editoriais e Roboto 400/500/600/700 para interface. Previsão de WOFF2 locais, licenças no pacote e glifos pt-BR verificados. Fallback Georgia para títulos e `system-ui` para interface. O protótipo usa os fallbacks.
- Escala em rem com referência de 16 px. Metadados 0,875/1,4; corpo 1/1,5; apoio 1,125/1,45; título de painel 1,25/1,3; título de seção 1,5/1,25; título de página 2–3/1,1. Cifra principal 2–3/1,15. Cifras tabulares, números alinhados à direita em tabelas, texto à esquerda.
- Espaçamento em múltiplos de 4 px. Tokens 4, 8, 12, 16, 20, 24, 32, 40, 48 e 64. Componentes usam 8–16 internamente, cartões 20–24, seções 24–48. Texto corrido até 68 caracteres e chat até 72.
- Raio 8 px em controles, 14 em cartões e 20 em painéis de destaque. Borda de 1 px e fundo opaco. Sombra discreta em sobreposição (`0 16px 40px #14251D20` em claro, `0 16px 40px #00000055` em escuro); cartões do fluxo usam borda. Camadas base 0, navegação 10, popover 20, modal 40.

## Componentes e estados

| Família | Regra |
| --- | --- |
| AppShell, NavLink, ModeSwitcher, PageHeader | Destino atual com texto e indicador. Nome do modo de dados sempre visível. Um título por tela e uma ação primária por região. |
| Button, Link, Field, Select, DateRange, FilterChip | Controles nativos quando possível. Rótulo permanente. Hover e pressionado sem deslocamento. Foco com 3 px externos e 3 px de separação. |
| Surface, MetricCard, StatusBanner, EmptyState, LoadingState | Reserva de espaço durante carregamento. Ausência de dados com uma ação contextual. Erro junto do ponto de falha. Antes de substituir conteúdo, avalie se dados parciais continuam válidos. |
| Dialog, Disclosure, ProgressSteps | Modal com título, cancelamento, Esc e retorno de foco. Use progresso determinado só com dado real; estados técnicos sob expansão voluntária. |
| DataTable, ChartCard, Legend, MoneyValue | Cabeçalhos e legenda explícitos. Ordenação por controle de cabeçalho e `aria-sort`. CSV e agregação futuros dependem do contrato. |
| ChatComposer, Message, ResponseBlock, SourceList | Mensagens por autor e ordem cronológica. Texto e blocos validados convivem. Ações rápidas encaminham intenções prontas ao mesmo serviço. |
| ModelCard, HardwareSummary, DownloadDialog | Opção sem modelo sempre disponível. Tags e evidência detalhada sob expansão. Progresso de download somente após confirmar. |

Ícones previstos no frontend pela biblioteca Phosphor empacotada. Grade de 16/20/24 px e peso regular; uso junto ao texto na navegação. Ícone decorativo fica oculto para tecnologia assistiva. Controle com ícone isolado recebe nome e estado acessível. Wordmark tipográfico provisório.

- Desabilitado usa atributo nativo e motivo em texto quando útil. Leitura usa estado próprio. Ação em andamento protege contra duplicação, conserva rótulo e relata estado via região de status. Erro usa texto, ícone e recuperação; em formulários, vincule a mensagem ao campo e mova foco ao primeiro erro ou resumo apropriado. Sucesso aparece junto ao resultado.
- Transições de 120 ms para estados e até 200 ms para sobreposição com opacidade. Preferência por movimento reduzido elimina transições de movimento e animações de gráfico ou espera.

## Responsividade e acessibilidade

- Até 767 px, coluna única com 16 px de margem e navegação expansível em fluxo. Entre 768 e 1023 px, grade de oito colunas, margem de 24 px e navegação expansível. A partir de 1024 px, sidebar de cerca de 224 px e grade de 12 colunas; até 1440 px de área total com margens de 32 px em telas largas. Conteúdo e controles refluem com zoom e texto ampliado. Tabelas extensas podem ter rolagem local com legenda, foco e retorno pelo teclado.
- Alvo WCAG 2.2 AA. Texto normal ≥ 4,5:1, texto grande ≥ 3:1, contornos funcionais, foco e marcas de dados ≥ 3:1 contra a superfície aplicável. Área de 44 × 44 CSS px para botões, campos e navegação como padrão do produto. Use landmarks, link de salto, foco visível e destinos com nome. Ao navegar, leve o foco ao título e conserve filtros e rascunhos no retorno conforme a tela. [WCAG 2.2](https://www.w3.org/TR/WCAG22/).
- Evite que cabeçalho, compositor ou diálogos cubram o foco. Anuncie atualizações assíncronas via `role="status"` sem mover o foco, salvo erros de formulário conforme o fluxo previsto. Valide teclado, 200% de zoom, 320/375/768/1024/1440 px, paisagem, contraste dos dois temas e leitor de tela antes da adoção.

## Gráficos e valores financeiros

- Resumo por período com unidade e moeda. Série contínua de saldo em linha com pontos e rótulo; até três pontos em tabela ou cartões. Entradas e saídas por mês em barras agrupadas com zero visível e padrão para saídas. Gastos por categoria em barras horizontais ordenadas por valor. Meta em barra com valor atual, objetivo e prazo. Cenários em séries diferenciadas por cor e traço, com premissas junto ao gráfico.
- Unidade nos eixos, período e granularidade no título ou subtítulo, legenda próxima e resumo curto. Ofereça tabela equivalente e valores por foco ou toque quando houver interação. Diferencie zero, ausência e indisponibilidade. Preserve sinal; formate moeda, data e percentuais em pt-BR. Valores, totais, comparações e cenários vêm dos serviços financeiros. A interface aplica apenas formatação e geometria de apresentação.
- Tabelas e estados vazios têm prioridade sobre gráficos sem base adequada. Em erro, preserve dados previamente válidos com rótulo do recorte e opção de repetir. Use biblioteca gráfica somente quando a interação justificar o bundle, carregada na rota ou no bloco.

## Regras por página

[Onboarding](pages/onboarding.md) · [Visão geral](pages/visao-geral.md) · [Assistente](pages/assistente.md) · [Transações](pages/transacoes.md) · [Orçamento](pages/orcamento.md) · [Metas](pages/metas.md) · [Simuladores](pages/simuladores.md) · [Base educativa](pages/aprender.md) · [Modelos](pages/modelos.md) · [Configurações](pages/configuracoes.md)
