import type { Ambiente } from '@/types/ambiente';

export class ErroAmbiente extends Error {}

export async function consultarAmbiente(
    { completo = false, modelo }: { completo?: boolean; modelo?: string } = {},
    signal?: AbortSignal,
): Promise<Ambiente> {
    const consulta = new URLSearchParams();
    if (completo) consulta.set('completo', '1');
    if (modelo) consulta.set('modelo', modelo);
    const prazo = AbortSignal.timeout(completo ? 28000 : 10000);
    let resposta: Response;
    try {
        resposta = await fetch(`/api/ambiente?${consulta}`, {
            cache: 'no-store',
            signal: signal ? AbortSignal.any([signal, prazo]) : prazo,
        });
    } catch {
        throw new ErroAmbiente(
            prazo.aborted
                ? 'A verificação do ambiente excedeu o tempo limite.'
                : 'A conexão com o FinGuia local foi interrompida.',
        );
    }

    if (!resposta.ok) {
        const mensagens: Record<number, string> = {
            403: 'Abra o FinGuia pelo endereço local http://127.0.0.1:3000.',
            503: 'O backend FastAPI está indisponível. Inicie a API local e tente novamente.',
            504: 'O backend FastAPI excedeu o tempo limite.',
        };
        throw new ErroAmbiente(
            mensagens[resposta.status] ?? 'O backend FastAPI respondeu com um erro.',
        );
    }
    try {
        const ambiente: Ambiente = await resposta.json();
        if (
            Array.isArray(ambiente.instalados) &&
            ['disponivel', 'sem_modelos', 'indisponivel', 'nao_detectado'].includes(ambiente.ollama)
        )
            return ambiente;
    } catch {
        // A resposta do serviço deve seguir o contrato do FastAPI.
    }
    throw new ErroAmbiente('O backend FastAPI retornou um diagnóstico inválido.');
}
