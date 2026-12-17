import { useCallback, useEffect, useState } from 'react';

export function useLeituraLocal<T>(chave: string | null, ler: (signal: AbortSignal) => Promise<T>) {
    const [tentativa, setTentativa] = useState(0);
    const [leitura, setLeitura] = useState<{
        chave: string;
        tentativa: number;
        dados?: T;
        erro?: string;
    }>();
    useEffect(() => {
        if (chave === null) return;
        const controle = new AbortController();
        void ler(controle.signal).then(
            (dados) => {
                if (!controle.signal.aborted) setLeitura({ chave, tentativa, dados });
            },
            (erro: unknown) => {
                if (!controle.signal.aborted) {
                    setLeitura({
                        chave,
                        tentativa,
                        erro: erro instanceof Error ? erro.message : 'Consulta indisponível.',
                    });
                }
            },
        );
        return () => controle.abort();
    }, [chave, tentativa, ler]);
    const resultado =
        leitura?.chave === chave && leitura.tentativa === tentativa ? leitura : undefined;
    const tentarNovamente = useCallback(() => setTentativa((valor) => valor + 1), []);
    return {
        dados: resultado?.dados,
        erro: resultado?.erro,
        carregando: chave !== null && !resultado,
        tentarNovamente,
    };
}
