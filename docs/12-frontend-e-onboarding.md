# FinGuia · Frontend local e onboarding

A etapa 12 implementa a fundação Next.js com App Router, React, TypeScript e Tailwind CSS. A interface segue o [Design System aprovado](../design-system/finguia/MASTER.md) e o protótipo histórico da etapa 11. Newsreader, Roboto e os ícones Phosphor são empacotados com a aplicação. Após a instalação das dependências, a configuração funciona com os processos locais e sem acesso à internet.

## Estrutura

| Caminho | Responsabilidade |
| --- | --- |
| `frontend/src/app` | Entrada do App Router, layout HTML e rota HTTP local |
| `frontend/src/components` | Navegação, superfícies, estados, botões e controle de aparência |
| `frontend/src/features` | Fluxo de configuração, visão geral, configurações e regras de preferências |
| `frontend/src/hooks` | Consulta de ambiente cancelável e persistência das preferências |
| `frontend/src/clients` e `frontend/src/types` | Cliente HTTP tipado e contrato de ambiente |
| `frontend/src/styles` | Estilos compartilhados e tokens semânticos nos dois temas |
| `frontend/tests` | Fluxos Playwright, verificação assistida por axe e teste com API real |

## Instalação e execução

Na raiz, com o ambiente Python do projeto ativo, instale as dependências existentes e inicie o backend.

```sh
python -m pip install -r requirements.txt
python -m uvicorn api:app --app-dir src --host 127.0.0.1 --port 8000 --no-proxy-headers
```

Em outro terminal, use Node.js 20.9 ou superior para instalar e iniciar o frontend.

```sh
cd frontend
npm ci
npm run dev
```

Abra `http://127.0.0.1:3000`. Para a versão de produção local, execute `npm run build` e depois `npm run start`. Os scripts do projeto desabilitam a telemetria do Next.js.

## Comunicação e contratos

O navegador usa `GET /api/ambiente` na mesma origem. O route handler encaminha somente a operação de onboarding ao destino fixo `http://127.0.0.1:8000/v1/onboarding`. A rota verifica Host, Origin e Fetch Metadata quando aplicável, rejeita redirecionamentos do upstream e desabilita cache. O FastAPI restringe conexões a loopback e hosts locais e também verifica a origem do onboarding. A interface diferencia indisponibilidade, tempo limite e respostas inválidas.

O [OpenAPI](http://127.0.0.1:8000/openapi.json) descreve os contratos. `GET /v1/onboarding` reutiliza a sonda de hardware, o inventário e o ranking existentes. `diagnostico_completo=true` inclui os recursos e uma recomendação para o inventário observado. O backend verifica no Ollama até os três candidatos instalados mais bem colocados. O ranking combina memória disponível, compatibilidade e evidência de benchmark quando o digest corresponde ao artefato medido. `modelo_preferido` verifica uma tag específica no inventário e consulta suas capacidades. A verificação rápida dispensa a sonda de hardware.

## Fluxo e preferências

Boas-vindas, proposta local, diagnóstico iniciado sob demanda, escolha de um modelo instalado, aparência e revisão. A opção sem modelo está disponível desde as boas-vindas e durante o diagnóstico e a escolha de modelo. A confirmação revalida o modelo escolhido. A navegação de retorno preserva as escolhas pendentes. O tipo de dados deste frontend é Visitante.

O navegador guarda em `localStorage`, na chave `finguia.preferencias`, o schema v1, a versão e conclusão do onboarding, o modo com ou sem LLM, a tag preferida e o tema. As preferências pertencem à origem usada no navegador. A aplicação valida o payload antes de usar e aceita apenas esses campos. Se o armazenamento estiver bloqueado, usa memória até recarregar a página e informa essa condição.

Usuários com a versão atual concluída entram na visão geral e recebem uma verificação rápida. Uma falha mantém o modelo preferido até o usuário confirmar outro modelo ou o modo sem LLM. Configurações permite alternar a aparência, reconfigurar o modelo ou iniciar de novo o onboarding, com cancelamento da revisão.

## Limites e próximas etapas

- A detecção da instalação do Ollama cobre o PATH e locais comuns em Windows e macOS. Instalações em caminhos personalizados podem aparecer como “não detectado”. O inventário é restrito a modelos locais.
- O onboarding consulta inventário e capacidades, sem rodar inferência. A recomendação é uma estimativa de adequação baseada nos recursos livres e nas medições do projeto.
- A API HTTP desta etapa oferece consultas. Para acrescentar modelos, instale ou abra o Ollama por conta própria e, se desejar, execute `ollama pull <tag>` manualmente. Depois use **Verificar novamente**.
- A visão geral apresenta configuração e conectividade reais. Dashboards financeiros, transações, orçamento, metas, simuladores, base educativa e chat avançado ficam para etapas posteriores. Streamlit e Lab continuam disponíveis pelos comandos do projeto.

## Validação

```sh
cd frontend
npm run lint
npm run typecheck
npm run build
npx playwright install chromium
npm test
```

O Playwright também pode usar um navegador instalado por meio de `FINGUIA_BROWSER_CHANNEL`, com `msedge` ou `chrome`, por exemplo. Para incluir o teste real do backend, inicie o FastAPI e defina `FINGUIA_TEST_API=1` antes de `npm test`. Para validar o build de produção, defina também `FINGUIA_PRODUCTION_TEST=1`. Na raiz do projeto, execute `python -m pytest -m "not integration" -q` para a suíte offline.
