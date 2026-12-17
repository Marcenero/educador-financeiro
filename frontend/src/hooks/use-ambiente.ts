import { useCallback, useEffect, useRef, useState } from 'react';
import { consultarAmbiente, ErroAmbiente } from '@/clients/ambiente';
import type { Ambiente } from '@/types/ambiente';

type Consulta = Parameters<typeof consultarAmbiente>[0];
export type Verificacao =
    | { estado: 'inicial' | 'carregando' }
    | { estado: 'erro'; mensagem: string }
    | { estado: 'pronto'; ambiente: Ambiente };

export function useAmbiente() {
    const [verificacao, setVerificacao] = useState<Verificacao>({ estado: 'inicial' });
    const pendente = useRef<AbortController>(null);

    const limpar = useCallback(() => {
        pendente.current?.abort();
        setVerificacao({ estado: 'inicial' });
    }, []);

    const verificar = useCallback(async (consulta?: Consulta) => {
        pendente.current?.abort();
        const cancelamento = new AbortController();
        pendente.current = cancelamento;
        setVerificacao({ estado: 'carregando' });
        try {
            const ambiente = await consultarAmbiente(consulta, cancelamento.signal);
            if (!cancelamento.signal.aborted) {
                setVerificacao({ estado: 'pronto', ambiente });
                return ambiente;
            }
        } catch (erro) {
            if (!cancelamento.signal.aborted) {
                setVerificacao({
                    estado: 'erro',
                    mensagem:
                        erro instanceof ErroAmbiente
                            ? erro.message
                            : 'Não foi possível verificar o ambiente.',
                });
            }
        }
    }, []);

    useEffect(() => () => pendente.current?.abort(), []);
    return { verificacao, verificar, limpar };
}
