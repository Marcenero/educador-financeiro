import { useCallback, useRef, useState, type FormEvent } from 'react';
import { Aviso, Botao, Painel } from '@/components/interface';
import { useLeituraLocal } from '@/hooks/use-leitura-local';
import { apagarConversaPessoal, enviarTurnoPessoal, lerConversaPessoal } from '@/clients/pessoal';
import type { PedidoTurno } from '@/types/financas';
import { RespostaAssistente } from '../assistente/resposta';

export function AssistentePessoal({ id, inicial }: { id: string; inicial: string }) {
    const ler = useCallback((signal: AbortSignal) => lerConversaPessoal(id, signal), [id]);
    const historico = useLeituraLocal(id, ler);
    const [pergunta, setPergunta] = useState(inicial);
    const [pendente, setPendente] = useState('');
    const [erro, setErro] = useState('');
    const [confirmar, setConfirmar] = useState(false);
    const [limpando, setLimpando] = useState(false);
    const reenvio = useRef<PedidoTurno | null>(null);
    const campo = useRef<HTMLTextAreaElement>(null);
    const ocupada = !!pendente || limpando || historico.carregando;

    function preencher(texto: string) {
        setPergunta(texto);
        campo.current?.focus();
    }

    async function enviar(evento: FormEvent) {
        evento.preventDefault();
        await enviarTexto(pergunta.trim());
    }

    async function enviarTexto(texto: string) {
        if (!texto || ocupada || historico.erro) return;
        setPendente(texto);
        setErro('');
        const pedido =
            reenvio.current?.pergunta === texto
                ? reenvio.current
                : { id: crypto.randomUUID(), pergunta: texto,
                    revisao: historico.dados?.at(-1)?.planejamento?.revisao };
        reenvio.current = pedido;
        try {
            await enviarTurnoPessoal(id, pedido);
            setPergunta('');
            reenvio.current = null;
            historico.tentarNovamente();
        } catch (falha) {
            setErro(falha instanceof Error ? falha.message : 'A consulta pessoal falhou.');
            historico.tentarNovamente();
        } finally {
            setPendente('');
        }
    }

    async function limpar() {
        setLimpando(true);
        setErro('');
        try {
            await apagarConversaPessoal(id);
            setConfirmar(false);
            reenvio.current = null;
            historico.tentarNovamente();
        } catch (falha) {
            setErro(falha instanceof Error ? falha.message : 'A conversa não pôde ser apagada.');
        } finally {
            setLimpando(false);
        }
    }

    return (
        <div className="chat-layout grid gap-4">
            <Painel className="education-panel">
                <h2>Consultas com meus dados</h2>
                <p>
                    Os indicadores são calculados no FinGuia local. Suas movimentações ficam fora
                    dos modelos de linguagem.
                </p>
                <div className="actions">
                    {['/saldo', '/categorias', '/recorrentes', 'O que é liquidez?', '/plano meta'].map(
                        (atalho) => (
                            <Botao
                                key={atalho}
                                disabled={ocupada}
                                onClick={() => preencher(atalho)}
                            >
                                {atalho}
                            </Botao>
                        ),
                    )}
                    <Botao disabled={ocupada} onClick={() => setConfirmar(true)}>
                        Limpar conversa pessoal
                    </Botao>
                </div>
                {confirmar && (
                    <Aviso tipo="warning">
                        <p>Apagar as mensagens pessoais desta sessão?</p>
                        <div className="actions">
                            <Botao disabled={ocupada} onClick={() => setConfirmar(false)}>
                                Cancelar
                            </Botao>
                            <Botao
                                className="danger-action"
                                disabled={ocupada}
                                onClick={() => void limpar()}
                            >
                                Apagar mensagens
                            </Botao>
                        </div>
                    </Aviso>
                )}
            </Painel>
            <div role="status" aria-atomic="true">
                {pendente
                    ? 'Consultando movimentações…'
                    : historico.carregando
                      ? 'Carregando conversa pessoal…'
                      : ''}
            </div>
            {(erro || historico.erro) && (
                <Aviso tipo="danger">
                    <p role="alert">{erro || historico.erro}</p>
                    {historico.erro && (
                        <Botao onClick={historico.tentarNovamente}>Atualizar conversa</Botao>
                    )}
                </Aviso>
            )}
            {((historico.dados?.length ?? 0) > 0 || pendente) && (
                <section aria-label="Conversa pessoal" className="chat-thread grid gap-3">
                    <h2>Conversa pessoal</h2>
                    {historico.dados?.map((turno) => (
                        <div key={turno.id} className="grid gap-3">
                            <Painel className="chat-user">
                                <h3>Você</h3>
                                <p>{turno.pergunta}</p>
                            </Painel>
                            <RespostaAssistente turno={turno} completar={preencher}
                                ativo={turno.id === historico.dados?.at(-1)?.id}
                                enviar={enviarTexto} ocupado={ocupada} />
                        </div>
                    ))}
                    {pendente && (
                        <Painel className="chat-user">
                            <h3>Você</h3>
                            <p>{pendente}</p>
                        </Painel>
                    )}
                </section>
            )}
            <Painel>
                <form onSubmit={(evento) => void enviar(evento)} className="grid gap-3">
                    <label className="stack-field">
                        Sua pergunta
                        <textarea
                            ref={campo}
                            rows={3}
                            maxLength={2000}
                            value={pergunta}
                            disabled={!!pendente}
                            onChange={(evento) => setPergunta(evento.target.value)}
                            required
                        />
                    </label>
                    <div>
                        <Botao
                            primario
                            type="submit"
                            disabled={ocupada || !!historico.erro || !pergunta.trim()}
                        >
                            Enviar pergunta
                        </Botao>
                    </div>
                </form>
            </Painel>
        </div>
    );
}
