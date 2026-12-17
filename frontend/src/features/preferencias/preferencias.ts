export const CHAVE_PREFERENCIAS = 'finguia.preferencias';
export const VERSAO_ONBOARDING = 1;
const VERSAO_SCHEMA = 1;

export type Tema = 'system' | 'light' | 'dark';
export type UsoModelo = { modo: 'sem-llm'; modelo: null } | { modo: 'llm'; modelo: string };
export type Preferencias = UsoModelo & {
    schema: typeof VERSAO_SCHEMA;
    onboarding: { versao: number; concluido: boolean };
    tema: Tema;
};

export const SEM_MODELO: UsoModelo = { modo: 'sem-llm', modelo: null };

export function montarPreferencias(uso: UsoModelo, tema: Tema): Preferencias {
    return {
        ...uso,
        tema,
        schema: VERSAO_SCHEMA,
        onboarding: { versao: VERSAO_ONBOARDING, concluido: true },
    };
}

export function lerPreferencias(valor: string | null | undefined): Preferencias | null {
    try {
        const dados = JSON.parse(valor ?? 'null');
        if (
            dados?.schema !== VERSAO_SCHEMA ||
            !Number.isSafeInteger(dados.onboarding?.versao) ||
            dados.onboarding.versao < 1 ||
            typeof dados.onboarding?.concluido !== 'boolean' ||
            !['system', 'light', 'dark'].includes(dados.tema)
        )
            return null;
        const uso =
            dados.modo === 'llm' &&
            typeof dados.modelo === 'string' &&
            /^(?:[\w.-]+\/)*[\w.-]+:[\w.-]+$/.test(dados.modelo) &&
            dados.modelo.length <= 180
                ? { modo: 'llm' as const, modelo: dados.modelo }
                : dados.modo === 'sem-llm' && dados.modelo === null
                  ? SEM_MODELO
                  : null;
        if (!uso) return null;
        return {
            ...uso,
            schema: VERSAO_SCHEMA,
            tema: dados.tema,
            onboarding: { versao: dados.onboarding.versao, concluido: dados.onboarding.concluido },
        };
    } catch {
        return null;
    }
}
