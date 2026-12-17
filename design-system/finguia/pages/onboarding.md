# Onboarding

Veja as regras gerais no [Design System aprovado](../MASTER.md).

Use uma coluna de até 720 px e um indicador de etapa. Ofereça **Continuar sem modelo** no primeiro passo, no diagnóstico e na seleção. Voltar preserva as escolhas. Separe o modo de dados da escolha de modelo.

Privacidade → modo de dados → diagnóstico opcional → recomendação ou instalação existente → revisão. A sonda de hardware é iniciada por ação explícita. Durante a espera, anuncie progresso indeterminado e mantenha a saída sem modelo disponível. Ollama ausente, inventário vazio, ausência de recomendação e erro HTTP têm mensagens e ações próprias.

Caso haja preferência salva, ofereça retomar ou revisar. Revalide o modelo ao retomá-lo. Em caso de falha, ofereça o caminho determinístico e mantenha a seleção anterior como preferência até uma nova confirmação.
