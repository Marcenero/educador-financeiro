import { useCallback, useRef, useState, type FormEvent } from 'react';
import { Aviso, Botao, Painel } from '@/components/interface';
import {
    criarConversa,
    enviarTurno,
    ErroApiLocal,
    lerConversa,
    limparConversas,
    listarConversas,
} from '@/clients/financas';
import { useLeituraLocal } from '@/hooks/use-leitura-local';
import type { Conversa, EscopoConversa, PedidoTurno } from '@/types/financas';
import { RespostaAssistente } from './resposta';

export function Assistente({
    modo,
    perfil,
    modelo,
    inicial = '',
}: {
    modo: EscopoConversa['modo'];
    perfil: string | null;
    modelo: string | null;
    inicial?: string;
}) {
    const [experimental, setExperimental] = useState(false);
    const podeOptar = modo === 'demonstracao' && !!modelo && !!perfil;
    const escopo: EscopoConversa = {
        modo,
        cliente_id: perfil,
        modelo,
        agente_experimental: podeOptar && experimental,
    };
    return (
        <div className="chat-layout grid gap-4">
            {podeOptar && (
                <Painel className="education-panel">
                    <details>
                        <summary>Planejamento supervisionado</summary>
                        <label className="check-label">
                            <input
                                type="checkbox"
                                checked={experimental}
                                onChange={(evento) => setExperimental(evento.target.checked)}
                            />
                            Habilitar planejamento experimental nesta conversa
                        </label>
                        <p>
                            Use <code>/plano-ia metas e dívidas</code> para revisar o plano antes
                            de autorizar a proposta do modelo. O comando <code>/agente</code>
                            continua disponível para consultas com ferramentas. O FinGuia verifica a
                            capacidade do modelo, o digest e a evidência do benchmark antes de
                            executar. A opção abre um contexto de conversa separado.
                        </p>
                    </details>
                </Painel>
            )}
            {modo === 'demonstracao' && !perfil ? (
                <Aviso>
                    <p>Selecione um perfil sintético para começar a conversa em Demonstração.</p>
                </Aviso>
            ) : (
                <ConversaLocal key={JSON.stringify(escopo)} escopo={escopo} inicial={inicial} />
            )}
        </div>
    );
}

function ConversaLocal({ escopo, inicial }: { escopo: EscopoConversa; inicial: string }) {
    const { modo, cliente_id, modelo, agente_experimental } = escopo;
    const lerLista = useCallback(
        (signal: AbortSignal) =>
            listarConversas({ modo, cliente_id, modelo, agente_experimental }, signal),
        [modo, cliente_id, modelo, agente_experimental],
    );
    const lista = useLeituraLocal('conversas', lerLista);
    const [selecionada, setSelecionada] = useState<string | null>(null);
    const [editada, setEditada] = useState<Conversa>();
    const [pergunta, setPergunta] = useState(inicial);
    const [pendente, setPendente] = useState<string>();
    const [ocupada, setOcupada] = useState(false);
    const [erro, setErro] = useState('');
    const [confirmarLimpeza, setConfirmarLimpeza] = useState(false);
    const campo = useRef<HTMLTextAreaElement>(null);
    const operacao = useRef(false);
    const reenvio = useRef<{ conversa: string; turno: PedidoTurno } | null>(null);
    const id = selecionada ?? lista.dados?.[0]?.id ?? '';
    const alterada = editada?.id === id ? editada : undefined;
    const lerAtiva = useCallback((signal: AbortSignal) => lerConversa(id, signal), [id]);
    const historico = useLeituraLocal(id && !alterada ? id : null, lerAtiva);
    const conversa = alterada ?? historico.dados;
    const carregando = lista.carregando || historico.carregando;

    async function agir(acao: () => Promise<void>) {
        if (operacao.current) return;
        operacao.current = true;
        setOcupada(true);
        setErro('');
        try {
            await acao();
        } catch (falha) {
            setErro(falha instanceof Error ? falha.message : 'Ocorreu uma falha na conversa.');
            if (falha instanceof ErroApiLocal && falha.status === 409) {
                reenvio.current = null;
                setEditada(undefined);
                historico.tentarNovamente();
            }
            if (falha instanceof ErroApiLocal && falha.status === 404) {
                setSelecionada(null);
                setEditada(undefined);
                reenvio.current = null;
                lista.tentarNovamente();
            }
        } finally {
            operacao.current = false;
            setOcupada(false);
            setPendente(undefined);
        }
    }

    function escolher(atual: Conversa) {
        setSelecionada(atual.id);
        setEditada(atual);
    }

    function preparar(texto: string) {
        setPergunta(texto);
        campo.current?.focus();
    }

    function enviar(evento: FormEvent) {
        evento.preventDefault();
        enviarTexto(pergunta.trim());
    }

    function enviarTexto(texto: string) {
        if (!texto || carregando || (id && !conversa)) return;
        void agir(async () => {
            setPendente(texto);
            const atual = conversa ?? (await criarConversa(escopo));
            escolher(atual);
            const salvo = reenvio.current;
            const turno =
                salvo?.conversa === atual.id && salvo.turno.pergunta === texto
                    ? salvo.turno
                    : { id: crypto.randomUUID(), pergunta: texto,
                        revisao: atual.turnos.at(-1)?.planejamento?.revisao };
            reenvio.current = { conversa: atual.id, turno };
            const resposta = await enviarTurno(atual.id, turno);
            escolher({
                ...atual,
                titulo: atual.turnos.length ? atual.titulo : texto.slice(0, 65),
                turnos: [...atual.turnos.filter((item) => item.id !== resposta.id), resposta],
            });
            reenvio.current = null;
            setPergunta('');
            lista.tentarNovamente();
        });
    }

    const opcoes = lista.dados ?? [];
    const atalhos =
        modo === 'visitante'
            ? ['O que é liquidez?', 'O que são juros compostos?', 'O que é reserva de emergência?']
            : ['/saldo', '/comparar', '/recorrentes', '/metas', '/dividas', '/plano meta',
               '/plano orçamento e dívidas', ...(agente_experimental ? ['/plano-ia metas e dívidas'] : [])];

    return (
        <>
            <Painel>
                <h2>Conversas</h2>
                <div className="actions">
                    {(opcoes.length > 0 || conversa) && (
                        <label className="stack-field">
                            Histórico deste contexto
                            <select
                                value={id}
                                disabled={ocupada || carregando}
                                onChange={(e) => {
                                    setSelecionada(e.target.value);
                                    setEditada(undefined);
                                    setErro('');
                                }}
                            >
                                {!id && <option value="">Selecione uma conversa</option>}
                                {conversa && !opcoes.some((item) => item.id === conversa.id) && (
                                    <option value={conversa.id}>{conversa.titulo}</option>
                                )}
                                {opcoes.map((item) => (
                                    <option key={item.id} value={item.id}>
                                        {item.titulo}
                                    </option>
                                ))}
                            </select>
                        </label>
                    )}
                    <Botao
                        disabled={ocupada || carregando || !!lista.erro}
                        onClick={() =>
                            void agir(async () => {
                                escolher(await criarConversa(escopo));
                                setPergunta('');
                                lista.tentarNovamente();
                            })
                        }
                    >
                        Nova conversa
                    </Botao>
                    <Botao
                        disabled={ocupada || carregando}
                        onClick={() => setConfirmarLimpeza(true)}
                    >
                        Limpar histórico da sessão
                    </Botao>
                </div>
                {confirmarLimpeza && (
                    <Aviso tipo="warning">
                        <p>
                            Apagar todas as conversas desta sessão, incluindo as de outros perfis e
                            modelos?
                        </p>
                        <div className="actions">
                            <Botao disabled={ocupada} onClick={() => setConfirmarLimpeza(false)}>
                                Cancelar
                            </Botao>
                            <Botao
                                disabled={ocupada}
                                onClick={() =>
                                    void agir(async () => {
                                        await limparConversas();
                                        setConfirmarLimpeza(false);
                                        setSelecionada('');
                                        setEditada(undefined);
                                        reenvio.current = null;
                                        lista.tentarNovamente();
                                    })
                                }
                            >
                                Apagar conversas
                            </Botao>
                        </div>
                    </Aviso>
                )}
            </Painel>
            {!conversa?.turnos.length && !pendente && !carregando && (
                <Painel className="education-panel">
                    <h2>Comece com uma consulta</h2>
                    <div className="actions">
                        {atalhos.map((atalho) => (
                            <Botao key={atalho} onClick={() => preparar(atalho)}>
                                {atalho}
                            </Botao>
                        ))}
                    </div>
                </Painel>
            )}
            {(conversa?.turnos.length ? true : !!pendente) && (
                <section aria-label="Conversa" className="chat-thread grid gap-3">
                    <h2>Conversa</h2>
                    {conversa?.turnos.map((turno) => (
                        <div key={turno.id} className="grid gap-3">
                            <Painel className="chat-user">
                                <h3>Você</h3>
                                <p>{turno.pergunta}</p>
                            </Painel>
                            <RespostaAssistente turno={turno} completar={preparar}
                                ativo={turno.id === conversa.turnos.at(-1)?.id}
                                enviar={enviarTexto} ocupado={ocupada || carregando} />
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
            <div role="status" aria-atomic="true">
                {carregando
                    ? 'Carregando conversas…'
                    : pendente
                      ? 'FinGuia está processando a pergunta…'
                      : ocupada
                        ? 'Atualizando conversas…'
                        : conversa?.turnos.length
                          ? 'Conversa atualizada.'
                          : ''}
            </div>
            {(erro || historico.erro || lista.erro) && (
                <Aviso tipo="danger">
                    <p role="alert">{erro || historico.erro || lista.erro}</p>
                    {historico.erro && (
                        <Botao onClick={historico.tentarNovamente}>Tentar carregar conversa</Botao>
                    )}
                    {lista.erro && (
                        <Botao onClick={lista.tentarNovamente}>Tentar carregar histórico</Botao>
                    )}
                </Aviso>
            )}
            <Painel className="education-panel">
                <form onSubmit={enviar} className="grid gap-3">
                    <label className="stack-field">
                        Sua pergunta
                        <textarea
                            ref={campo}
                            rows={3}
                            maxLength={2000}
                            value={pergunta}
                            disabled={ocupada}
                            onChange={(evento) => setPergunta(evento.target.value)}
                            required
                        />
                    </label>
                    <div>
                        <Botao
                            primario
                            type="submit"
                            disabled={
                                ocupada ||
                                carregando ||
                                !!lista.erro ||
                                !!historico.erro ||
                                !pergunta.trim()
                            }
                        >
                            Enviar pergunta
                        </Botao>
                    </div>
                </form>
            </Painel>
        </>
    );
}
