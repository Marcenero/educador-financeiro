# FinGuia · Planejamento do frontend

Para a estrutura entregue, os comandos e o contrato de onboarding, consulte o [guia da etapa 12](12-frontend-e-onboarding.md).

Proposta da etapa 11. O [protótipo](prototipo-finguia/index.html) usa dados fictícios. Rotas de interface abaixo são caminhos Next.js previstos. O [Design System](../design-system/finguia/MASTER.md) traz as regras de cada tela.

## Arquitetura de informação e contratos

Navegação principal com **Visão geral**, **Assistente** e **Transações**. O grupo **Planejar** reúne Orçamento, Metas e Simuladores. **Aprender**, **Modelos** e **Configurações** completam o menu. Onboarding é ponto de entrada no primeiro uso e pode ser reaberto em Configurações. Cada tela tem endereço próprio. Modos de dados aparecem no cabeçalho, independentes da seleção de modelo.

| Tela / rota | Contrato HTTP disponível na árvore atual | Dependência para a experiência completa |
| --- | --- | --- |
| Onboarding · `/onboarding` | `GET /v1/diagnostico`, `GET /v1/hardware`, `GET /v1/modelos`, `GET /v1/recomendacoes` | Listagem de perfis sintéticos se o produto disponibilizar mais de um; download aprovado e acompanhado; contrato pessoal para a opção Meus dados. |
| Visão geral · `/visao-geral` | Em Demonstração, `POST /v1/fluxo` com `/resumo`, `/comparar`, `/categorias` e recorte quando cabível | Contrato dedicado com série tipada e dataset pessoal, se necessário. Exibir os resultados disponíveis sem compor totais no cliente. |
| Assistente · `/assistente` | `POST /v1/fluxo` para Visitante e Demonstração | Blocos versionados, esclarecimento com opções tipadas e contexto pessoal isolado. Histórico persistente ou fluxo incremental seriam contratos adicionais. |
| Transações · `/transacoes` | Fluxo em Demonstração para `/categoria "nome"`, `/recorrentes`, `/maiores` e outros recortes agregados | Listagem de lançamentos com filtros, ordenação e paginação. Upload, validação, confirmação e remoção do dataset pessoal. |
| Orçamento · `/orcamento` | Fluxo em Demonstração para despesas, categorias e `/essenciais` | Taxonomia estável, persistência de limites, CRUD e comparação planejado × realizado. |
| Metas · `/metas` | `POST /v1/fluxo` com `/metas` em Demonstração | CRUD e aportes pessoais. Reaproveitar progresso em `servico_metas.py`. |
| Simuladores · `/simuladores` | Sem rota HTTP de cálculo. O Streamlit usa serviços de metas, incluindo `calcular_aporte_mensal_necessario` | Rota tipada para simulação determinística. Começar pelo aporte sem rentabilidade; cenários de juros precisam de serviço e premissas próprias. |
| Base educativa · `/aprender` | Pergunta por tema via `POST /v1/fluxo`; conhecimento local retorna texto e fontes | Catálogo, dados de artigo e busca estruturada. Uma coleção local empacotada é opção para leitura offline. |
| Modelos · `/modelos` | Diagnóstico, hardware, inventário e recomendações. Modelo escolhido é informado por pedido de fluxo | Download via trabalho local com confirmação, progresso e erro. Atualização e remoção de modelos só se entrarem no escopo do produto. |
| Configurações · `/configuracoes` | Consultas auxiliares de diagnóstico; tema e preferências de interface podem ficar no navegador | Persistência, exportação e exclusão de datasets dependem do armazenamento escolhido. Preferências de interface dispensam rota própria na primeira versão. |

O FastAPI expõe `GET /openapi.json`. As rotas e tipos atuais estão em [src/api.py](../src/api.py) e [src/fluxo.py](../src/fluxo.py). A sintaxe dos comandos está em [src/roteamento.py](../src/roteamento.py). Importação e contexto pessoal já existem no [Streamlit](../src/interface_pessoal.py), com validação em [src/importacao.py](../src/importacao.py). O FinGuia Lab segue como aplicação independente.

## Fluxo inicial adaptativo

1. **Uso local.** Explique onde o processamento acontece e quando há saída para a internet, como ao baixar modelo ou abrir fonte externa. Dê acesso imediato a **Continuar sem modelo**, entrando como Visitante ou usando o modo selecionado. Escolha de dados: Visitante para conceitos, Demonstração para perfis fictícios, Meus dados para o fluxo pessoal assim que a API suportar importação.
2. **Diagnóstico opcional.** Após **Verificar computador**, solicite hardware e diagnóstico em paralelo. Mostre CPU, RAM disponível, disco e GPU/VRAM quando detectável. Para informação ausente, use “Não detectado” ou “Indisponível”. Distinga API local inacessível de resposta bem-sucedida com Ollama indisponível. Em timeout, ofereça **Tentar novamente** e **Continuar sem modelo**.
3. **Inventário e recomendação.** Após a verificação, carregue inventário e recomendações. Preserve a ordem do backend, exiba tag e estado instalado/catálogo e explique os critérios. Diferencie “compatível com a estimativa” de “instalação avaliada”. O backend associa evidência ao digest e estima RAM, VRAM e disco. A interface mostra tentativas e condições em detalhes, sem transformar resultado de benchmark em garantia. Se a sonda de inventário divergir entre respostas, ofereça atualizar e revalide ao aplicar. [Critérios e medições](08-api-e-lab.md).
4. **Escolha.** Ofereça usar a recomendação instalada, escolher manualmente tag instalada mesmo fora do catálogo, seguir sem modelo ou abrir detalhes de download. Se o Ollama estiver indisponível, habilite nova verificação e o caminho sem modelo. Com inventário vazio ou nenhuma recomendação, distinga as situações e preserve o caminho manual quando houver tags instaladas. O primeiro uso começa sem modelo. A opção experimental só é oferecida em Demonstração com elegibilidade no backend e ativação explícita.
5. **Download futuro.** Diálogo com tag, tamanho estimado, disco disponível, acesso à internet e opções Cancelar/Confirmar. Só o evento de confirmação inicia o trabalho. Acompanhe progresso, falha e conclusão; ofereça cancelamento quando o contrato garantir esse estado. Atualize inventário após conclusão e permita escolher a tag baixada. A API atual oferece consulta de catálogo, inventário e recomendação. O download confirmado já existe na interface Streamlit.
6. **Retomada.** Guarde versão da preferência, tema, onboarding concluído, modo e tag opcional. No retorno, salte para a experiência escolhida e disponibilize **Revisar configuração**. Revalide uma tag salva antes de usar. Se desaparecer ou ficar incompatível, entre no caminho determinístico, informe o ocorrido e disponibilize a revisão da preferência. Nomes de arquivos, mensagens e dados financeiros ficam fora das preferências do navegador.

## Assistente e modelo de apresentação

**Integração imediata.** `PedidoFluxo` recebe `pergunta` (até 2000), `modo` (`visitante` ou `demonstracao`), `cliente_id` da fixture obrigatório somente em Demonstração, `modelo` opcional e `agente_experimental` opcional. Para “Sem modelo”, omita `modelo` e o sinalizador experimental. O endpoint retorna `texto`, `rota`, `status`, `dados`, `fontes`, `chamadas_llm`, `duracao_ms` e `ferramentas`. O contrato não devolve o campo de fallback interno. Cada pedido é independente. Histórico e rascunho em memória pertencem ao contexto ativo; ao trocar modo/perfil, o histórico do contexto anterior deixa de ser exibido.

**Adaptação inicial.** Trate `dados` como valor desconhecido e valide as formas documentadas por operação. Mapear `saldo`, `entradas`, `saidas` para cartões, `categorias` e `comparacao_mensal` para gráfico com tabela, listas válidas de recorrentes, maiores gastos e metas para tabelas ou barras de progresso. A escolha do renderizador não depende de interpretar `texto` nem de inferir números. Para dados ausentes, incompatíveis ou operação desconhecida, mantenha a mensagem e as fontes reconhecidas. Monte Markdown com parser sem HTML bruto, sem imagens externas e com política explícita de URLs. Nomes de arquivo e rótulos de fonte são texto; URLs aceitas ficam em links identificados, abertos por ação do usuário.

| Estado | Comportamento da interface |
| --- | --- |
| Envio e espera | Inserir a pergunta uma vez. Preservar posição de leitura e indicar “Consultando…” em região de status. Cancelar a espera local quando possível; descarte de resposta antiga se mudar modo ou enviar nova tentativa. O POST atual responde de uma vez. |
| Sucesso | Mostrar texto, blocos validados, recorte, dados de origem e fontes. Quando houver cálculo e explicação, mantenha os valores do serviço mesmo se a explicação falhar. |
| Esclarecimento | Exibir a pergunta de seguimento com sugestões de completar categoria, período ou comando. Com a API sem estado, a ação monta uma nova pergunta completa com os critérios fornecidos. |
| Bloqueado / 422 | Mensagem do domínio ou erros de formulário associados ao campo. Preserve a entrada para edição e exiba ajuda contextual. |
| 409 / 503 | Modelo inválido/incompatível ou Ollama indisponível, respectivamente. Ofereça revisar modelo, repetir com a mesma tag ou reenviar explicitamente sem modelo. |
| Timeout / falha da API | Exiba estado de espera encerrada, guarde a pergunta e ofereça repetir ou voltar aos atalhos. Se o erro de domínio vier com dados válidos, mantenha-os e indique falha parcial. |
| Detalhes da execução | Use expansão opcional para rota, duração e contagem de chamadas. Filtre campos técnicos antes da apresentação e mantenha argumentos de ferramentas fora do chat comum. |

Após validação com o backend, adotar união discriminada para os blocos. Exemplo conceitual do **modelo de apresentação**, que pode ser preenchido pelo adaptador atual e servir de base para um contrato versionado futuro.

```ts
type ResponseBlock =
  | { type: "markdown"; text: string }
  | { type: "metric"; label: string; money: Money; period?: Period }
  | { type: "chart"; series: Series[]; summary: string; table: TableData }
  | { type: "table"; data: TableData }
  | { type: "simulation"; inputs: SimulationInputs; result: SimulationResult }
  | { type: "sources"; entries: Source[] }
  | { type: "clarification"; prompt: string; options?: ClarificationOption[] }
  | { type: "notice"; level: "info" | "warning" | "error"; text: string }
```

O modelo acima é ilustrativo. `Money`, séries, tabelas, premissas e opções viriam de esquemas de domínio validados. Padronize unidades monetárias e representação decimal com o backend antes de estabilizar os blocos.

## Componentes React e estrutura Next.js

| Local | Componentes e responsabilidades |
| --- | --- |
| `components/ui` | Button, Field, Select, Disclosure, Dialog, ProgressSteps, StatusBanner e estados de dados. HTML semântico, foco e acessibilidade. |
| `components/layout` | AppShell, Navigation, PageHeader, ModeSwitcher e ThemeControl. Modo e tema vêm de preferências locais validadas. |
| `components/data` | MoneyValue, MetricCard, PeriodSelector, DataTable e ChartCard. Formatação, taxonomia visual, rótulos e alternativas acessíveis. |
| `features/onboarding`, `features/models` | OnboardingFlow, HardwareSummary, ModelPicker, EvidenceDetails e DownloadDialog. Seleção e sondas compartilhadas. |
| `features/assistant` | ChatComposer, MessageList, ResponseBlockRenderer, SourceList e ClarificationActions. Renderização por tipo, fila local e estado de foco. |
| `features/overview`, `transactions`, `budget`, `goals`, `simulators`, `education`, `settings` | Composição por tela com primitivas compartilhadas. ImportWizard e SimulationForm consomem contratos HTTP quando disponíveis. |
| `lib/api`, `lib/preferences` | Tipos gerados de uma cópia local de OpenAPI, validação de dados flexíveis, adaptador do fluxo, bootstrap e versão das preferências. |

```text
frontend/
  src/
    app/
      layout.tsx
      page.tsx                       # Entrada e retomada de preferências
      onboarding/page.tsx
      (app)/
        layout.tsx                   # AppShell
        visao-geral/page.tsx
        assistente/page.tsx
        transacoes/page.tsx
        orcamento/page.tsx
        metas/page.tsx
        simuladores/page.tsx
        aprender/page.tsx
        modelos/page.tsx
        configuracoes/page.tsx
      api/local/...                  # Adaptadores locais com destinos explícitos
    components/{ui,layout,data}/
    features/
    lib/{api,preferences}/
    styles/{tokens.css,globals.css}
    assets/fonts/
```

Use App Router com estruturas estáticas em componentes de servidor e componentes de cliente onde houver formulários, gráficos interativos, tema ou preferências do navegador. Empacote WOFF2 e licenças, usando `next/font/local`. Carregue gráficos por demanda. Prefira paginação de dados do backend e avalie otimização de listas a partir de medições. [App Router e fronteira servidor/cliente](https://nextjs.org/docs/app/getting-started/server-and-client-components) · [Fontes locais](https://nextjs.org/docs/app/getting-started/fonts).

A topologia proposta é navegador → Next.js local em loopback → FastAPI local em loopback → serviços Python e Ollama local opcional. A camada Next encaminha somente operações permitidas a destinos fixos, preserva código HTTP e valida a origem de operações de alteração antes de expô-las. Use caminhos relativos de mesma origem no navegador, sem cache compartilhado de dados financeiros. Distribua JS, estilos, fontes, ícones, dependências e conteúdo local com a instalação. Se a internet cair, o uso local continua enquanto os respectivos processos locais estiverem disponíveis. Se o FastAPI parar, indique “Serviço local indisponível” e ofereça nova tentativa. A interface prevê conteúdo educativo empacotado para o estado sem serviço, mediante seleção editorial.

## Backlog de backend

1. **Prioridade inicial depois da aprovação.** Servir os contratos já existentes para Onboarding, Modelos, Assistente e Visão geral em Visitante/Demonstração. Validar fixture inicial e eventual listagem de perfis sintéticos. Cobrir casos OpenAPI e erros de contrato e domínio.
2. **Importação e isolamento pessoal.** Expor prévia, mapeamento, validação, confirmação e descarte de CSV/XLSX reaproveitando `importacao.py`. Definir contrato de dataset, escopo local por sessão, limites e remoção. Vincular o dataset confirmado ao contexto do fluxo em Meus dados. Atualização atômica e repetição segura da confirmação. Definir política de retenção antes de persistir dados pessoais.
3. **Organização financeira.** Criar listagem paginada de lançamentos e taxonomia revisável. Entregar orçamento com limites por categoria/período, progresso e agregação no servidor; metas pessoais e aportes com validação. Reutilizar serviços determinísticos existentes.
4. **Simulações e educação.** Expor a simulação de aporte existente com entradas, premissas e resultado tipados. Definir artigo, busca, slugs, procedência e revisão editorial para base navegável.
5. **Contrato de conversa.** Publicar blocos discriminados com versão, motivo explícito de falha parcial e opções de esclarecimento. Historizar somente se fizer parte do escopo. Streaming e cancelamento real de processamento são extensões opcionais com contrato próprio.
6. **Operações de modelo.** Definir trabalho de download com consentimento explícito por tag, progresso, deduplicação de pedidos simultâneos, falhas recuperáveis, atualização de inventário e cancelamento se suportado. Reusar a integração local do Ollama.

