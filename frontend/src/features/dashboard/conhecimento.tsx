import { useCallback, useState, type FormEvent } from 'react';
import { Botao, Aviso, Painel } from '@/components/interface';
import { consultarConceito } from '@/clients/financas';
import { useLeituraLocal } from '@/hooks/use-leitura-local';
import { Fonte } from '@/features/assistente/resposta';

export function ConsultaEducativa() {
    const [texto, setTexto] = useState('');
    const [pergunta, setPergunta] = useState('');
    const consultar = useCallback(
        (signal: AbortSignal) => consultarConceito(pergunta, signal),
        [pergunta],
    );
    const busca = useLeituraLocal(pergunta || null, consultar);
    function buscar(evento: FormEvent) {
        evento.preventDefault();
        if (texto.trim() === pergunta) busca.tentarNovamente();
        else setPergunta(texto.trim());
    }
    return (
        <Painel className="education-panel">
            <h2>Base educativa</h2>
            <p>Consulte conceitos como liquidez, reserva de emergência, inflação e diversificação.</p>
            <form onSubmit={buscar} className="filter-form">
                <label>
                    Conceito financeiro
                    <input
                        value={texto}
                        maxLength={2000}
                        onChange={(e) => setTexto(e.target.value)}
                        required
                    />
                </label>
                <Botao type="submit" disabled={!texto.trim() || busca.carregando}>
                    Buscar conceito
                </Botao>
            </form>
            <div role="status" className="mt-3">
                {busca.carregando && <p>Consultando a base educativa…</p>}
                {busca.erro && (
                    <Aviso tipo="danger">
                        <p>{busca.erro}</p>
                        <Botao onClick={busca.tentarNovamente}>Tentar novamente</Botao>
                    </Aviso>
                )}
                {busca.dados?.length === 0 && (
                    <p>Nenhum conceito encontrado. Experimente um dos temas acima.</p>
                )}
                {busca.dados?.map((artigo) => (
                    <article key={artigo.id}>
                        <h3>{artigo.titulo}</h3>
                        <p>{artigo.texto}</p>
                        <p>
                            <Fonte valor={artigo.fonte} />
                            {' · '}Versão {artigo.versao} · Revisão em{' '}
                            <time dateTime={artigo.revisao}>
                                {artigo.revisao.split('-').reverse().join('/')}
                            </time>
                        </p>
                    </article>
                ))}
            </div>
        </Painel>
    );
}
