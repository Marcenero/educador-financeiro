'use client';

import { useEffect, useMemo, useRef, useState } from 'react';
import { CpuIcon, ShieldCheckIcon } from '@phosphor-icons/react';
import { Estrutura, titulosTela, type Tela } from '@/components/estrutura';
import { Aviso, Botao, Painel, SeletorTema } from '@/components/interface';
import { useAmbiente } from '@/hooks/use-ambiente';
import { salvarPreferencias, usePreferencias } from '@/hooks/use-preferencias';
import { listarPerfis } from '@/clients/financas';
import { consultarEstadoPessoal } from '@/clients/pessoal';
import { useLeituraLocal } from '@/hooks/use-leitura-local';
import type { EstadoImportacao, FonteFinanceira, ModoDados, Periodo } from '@/types/financas';
import { Assistente } from './assistente/assistente';
import { AssistentePessoal } from './pessoal/assistente-pessoal';
import { Importacao } from './pessoal/importacao';
import { Transacoes } from './transacoes/transacoes';
import { CadastroFinanceiro, Simuladores } from './planejamento/planejamento';
import { Dashboard } from './dashboard/dashboard';
import { ConsultaEducativa } from './dashboard/conhecimento';
import { Onboarding } from './onboarding/onboarding';
import { StatusAmbiente } from './onboarding/ambiente';
import {
    SEM_MODELO,
    VERSAO_ONBOARDING,
    type Preferencias,
    type Tema,
} from './preferencias/preferencias';

const chaveModo = 'finguia.contexto';
const canalPessoal = 'finguia-atualizacao-pessoal';
const inicial = { modo: 'visitante' as ModoDados, perfil: '' };

function lerContexto(): typeof inicial {
    try {
        const valor = JSON.parse(window.sessionStorage.getItem(chaveModo) ?? 'null');
        if (
            valor?.modo === 'demonstracao' ||
            valor?.modo === 'visitante' ||
            valor?.modo === 'pessoal'
        ) {
            return {
                modo: valor.modo,
                perfil:
                    typeof valor.perfil === 'string' && /^CLI-[0-9]{4}$/.test(valor.perfil)
                        ? valor.perfil
                        : '',
            };
        }
    } catch {
        /* A seleção também funciona apenas na memória da página. */
    }
    return inicial;
}

export function Aplicativo() {
    const { carregadas, preferencias } = usePreferencias();
    const [revisao, setRevisao] = useState<'completa' | 'modelo' | null>(null);
    const [rascunhoTema, setRascunhoTema] = useState<Tema | null>(null);
    const [avisoLocal, setAvisoLocal] = useState(false);
    const [tela, setTela] = useState<Tela>('inicio');
    const [contexto, setContexto] = useState(lerContexto);
    const [periodo, setPeriodo] = useState<Periodo>({ inicio: '', fim: '' });
    const [periodoPessoal, setPeriodoPessoal] = useState<Periodo>({ inicio: '', fim: '' });
    const [atalho, setAtalho] = useState('');
    const tema = rascunhoTema ?? preferencias?.tema ?? 'system';
    const concluido =
        preferencias?.onboarding.concluido && preferencias.onboarding.versao === VERSAO_ONBOARDING;
    const consultaPerfis = useLeituraLocal(
        concluido && contexto.modo === 'demonstracao' ? 'perfis' : null,
        listarPerfis,
    );
    const pessoal = useLeituraLocal(
        concluido && contexto.modo === 'pessoal' ? 'pessoal' : null,
        consultarEstadoPessoal,
    );
    const atualizarEstado = pessoal.tentarNovamente;
    const perfis = consultaPerfis.dados ?? [];
    const perfil =
        contexto.modo === 'demonstracao'
            ? ((perfis.find((item) => item.cliente_id === contexto.perfil) ?? perfis[0])
                  ?.cliente_id ?? null)
            : null;
    const dataset = pessoal.dados?.dataset_id;
    const fonte = useMemo<FonteFinanceira | null>(() => {
        if (contexto.modo === 'pessoal' && dataset) return { modo: 'pessoal', id: dataset };
        if (contexto.modo === 'demonstracao' && perfil) return { modo: 'demonstracao', id: perfil };
        return null;
    }, [contexto.modo, dataset, perfil]);

    useEffect(() => {
        if (carregadas) document.documentElement.dataset.theme = tema;
    }, [carregadas, tema]);
    useEffect(() => {
        const lerDestino = () => {
            const hash = window.location.hash.slice(1);
            setTela(Object.hasOwn(titulosTela, hash) ? (hash as Tela) : 'inicio');
        };
        lerDestino();
        window.addEventListener('hashchange', lerDestino);
        return () => window.removeEventListener('hashchange', lerDestino);
    }, []);
    useEffect(() => {
        if (!concluido || contexto.modo !== 'pessoal') return;
        const canal =
            typeof BroadcastChannel === 'undefined' ? null : new BroadcastChannel(canalPessoal);
        const controle = new AbortController();
        const aoRetornar = async () => {
            if (document.visibilityState !== 'visible') return;
            if (tela !== 'importacao') return atualizarEstado();
            // Preserva o arquivo selecionado e o mapeamento ao voltar do seletor nativo.
            try {
                const atual = await consultarEstadoPessoal(controle.signal);
                if (
                    atual.dataset_id !== pessoal.dados?.dataset_id ||
                    atual.rascunho_id !== pessoal.dados?.rascunho_id
                ) {
                    atualizarEstado();
                }
            } catch {
                if (!controle.signal.aborted) atualizarEstado();
            }
        };
        canal?.addEventListener('message', atualizarEstado);
        document.addEventListener('visibilitychange', aoRetornar);
        return () => {
            controle.abort();
            canal?.close();
            document.removeEventListener('visibilitychange', aoRetornar);
        };
    }, [concluido, contexto.modo, atualizarEstado, tela, pessoal.dados]);
    useEffect(() => {
        const estado = pessoal.dados;
        if (!estado?.dataset_id && !estado?.rascunho_id) return;
        const prazo = window.setTimeout(
            atualizarEstado,
            Math.max(1, estado.segundos_restantes) * 1000,
        );
        return () => window.clearTimeout(prazo);
    }, [atualizarEstado, pessoal.dados]);

    function gravar(valor: Preferencias) {
        setAvisoLocal(!salvarPreferencias(valor));
    }

    function navegar(destino: Tela) {
        if (destino === 'importacao' && contexto.modo !== 'pessoal')
            selecionar({ ...contexto, modo: 'pessoal' });
        if (window.location.hash !== `#${destino}`) window.location.hash = destino;
        setTela(destino);
    }

    function sairDaRevisao() {
        setRevisao(null);
        setRascunhoTema(null);
    }

    function selecionar(novo: typeof inicial) {
        if (novo.modo !== contexto.modo) atualizarEstado();
        setContexto(novo);
        setAtalho('');
        try {
            window.sessionStorage.setItem(chaveModo, JSON.stringify(novo));
        } catch {
            /* A seleção fica disponível na página atual. */
        }
    }

    function sincronizarImportacao() {
        atualizarEstado();
        if (typeof BroadcastChannel !== 'undefined') {
            const canal = new BroadcastChannel(canalPessoal);
            canal.postMessage('atualizar');
            canal.close();
        }
    }

    function abrirAssistente(pergunta = '') {
        setAtalho(pergunta);
        navegar('assistente');
    }

    return (
        <Estrutura
            tela={tela}
            navegar={navegar}
            configurando={!concluido || revisao !== null}
            controles={
                <>
                    <label className="stack-field">
                        Modo de dados
                        <select
                            value={contexto.modo}
                            onChange={(event) =>
                                selecionar({ ...contexto, modo: event.target.value as ModoDados })
                            }
                        >
                            <option value="visitante">Visitante</option>
                            <option value="demonstracao">Demonstração</option>
                            <option value="pessoal">Meus dados</option>
                        </select>
                    </label>
                    {contexto.modo === 'demonstracao' && (
                        <>
                            <label className="stack-field">
                                Perfil sintético
                                <select
                                    value={perfil ?? ''}
                                    disabled={!perfis.length}
                                    onChange={(event) =>
                                        selecionar({ ...contexto, perfil: event.target.value })
                                    }
                                >
                                    {!perfis.length && <option value="">Aguardando perfis</option>}
                                    {perfis.map((item) => (
                                        <option key={item.cliente_id} value={item.cliente_id}>
                                            {item.nome}
                                        </option>
                                    ))}
                                </select>
                            </label>
                            <span className="muted">Dados sintéticos</span>
                        </>
                    )}
                    {contexto.modo === 'pessoal' && (
                        <span className="muted">Dados temporários nesta sessão</span>
                    )}
                </>
            }
        >
            {avisoLocal && (
                <div className="mb-4" role="status">
                    <Aviso tipo="warning">
                        <p>
                            O navegador bloqueou o armazenamento local. As preferências valem até
                            esta página ser recarregada.
                        </p>
                    </Aviso>
                </div>
            )}
            {concluido && !revisao && contexto.modo === 'demonstracao' && !perfil && (
                <div className="mb-4" role="status">
                    {consultaPerfis.carregando && <p>Carregando perfis sintéticos…</p>}
                    {consultaPerfis.erro && (
                        <Aviso tipo="danger">
                            <p>{consultaPerfis.erro}</p>
                            <Botao onClick={consultaPerfis.tentarNovamente}>Tentar novamente</Botao>
                        </Aviso>
                    )}
                    {consultaPerfis.dados?.length === 0 && (
                        <Aviso>
                            <p>Nenhum perfil sintético disponível.</p>
                        </Aviso>
                    )}
                </div>
            )}
            {concluido &&
                !revisao &&
                contexto.modo === 'pessoal' &&
                (pessoal.carregando || pessoal.erro) && (
                    <div className="mb-4" role="status">
                        {pessoal.carregando && <p>Verificando sessão pessoal…</p>}
                        {pessoal.erro && (
                            <Aviso tipo="danger">
                                <p>{pessoal.erro}</p>
                                <Botao onClick={atualizarEstado}>Tentar novamente</Botao>
                            </Aviso>
                        )}
                    </div>
                )}
            {!carregadas ? (
                <p role="status">Carregando preferências locais…</p>
            ) : concluido && !revisao ? (
                <AreaPrincipal
                    tela={tela}
                    preferencias={preferencias}
                    gravar={gravar}
                    revisar={setRevisao}
                    navegar={navegar}
                    modo={contexto.modo}
                    perfil={perfil}
                    abrirAssistente={abrirAssistente}
                    ativarDemo={() => selecionar({ ...contexto, modo: 'demonstracao' })}
                    periodo={contexto.modo === 'pessoal' ? periodoPessoal : periodo}
                    aplicarPeriodo={contexto.modo === 'pessoal' ? setPeriodoPessoal : setPeriodo}
                    atalho={atalho}
                    fonte={fonte}
                    estadoPessoal={pessoal.dados}
                    atualizarPessoal={sincronizarImportacao}
                />
            ) : (
                <Onboarding
                    inicial={preferencias}
                    reconfigurando={revisao === 'modelo'}
                    tema={tema}
                    mudarTema={setRascunhoTema}
                    cancelar={concluido ? sairDaRevisao : undefined}
                    concluir={(valor) => {
                        gravar(valor);
                        sairDaRevisao();
                        navegar('inicio');
                    }}
                />
            )}
        </Estrutura>
    );
}

function AreaPrincipal({
    tela,
    preferencias,
    gravar,
    revisar,
    navegar,
    modo,
    perfil,
    abrirAssistente,
    ativarDemo,
    periodo,
    aplicarPeriodo,
    atalho,
    fonte,
    estadoPessoal,
    atualizarPessoal,
}: {
    tela: Tela;
    preferencias: Preferencias;
    gravar: (valor: Preferencias) => void;
    revisar: (tipo: 'completa' | 'modelo') => void;
    navegar: (tela: Tela) => void;
    modo: ModoDados;
    perfil: string | null;
    abrirAssistente: (pergunta?: string) => void;
    ativarDemo: () => void;
    periodo: Periodo;
    aplicarPeriodo: (periodo: Periodo) => void;
    atalho: string;
    fonte: FonteFinanceira | null;
    estadoPessoal?: EstadoImportacao;
    atualizarPessoal: () => void;
}) {
    const { verificacao, verificar } = useAmbiente();
    const titulo = useRef<HTMLHeadingElement>(null);
    const modelo = preferencias.modelo;
    const verificarAgora = () => void verificar({ modelo: modelo ?? undefined });
    useEffect(() => {
        const verificarAoRetornar = () => {
            if (document.visibilityState === 'visible')
                void verificar({ modelo: modelo ?? undefined });
        };
        verificarAoRetornar();
        document.addEventListener('visibilitychange', verificarAoRetornar);
        return () => document.removeEventListener('visibilitychange', verificarAoRetornar);
    }, [modelo, verificar]);
    useEffect(() => {
        titulo.current?.focus();
    }, [tela, modo]);
    const precisaRecuperar =
        modelo &&
        (verificacao.estado === 'erro' ||
            (verificacao.estado === 'pronto' &&
                verificacao.ambiente.modelo_preferido_disponivel === false));
    const faltaDados = (
        <Aviso>
            <p>
                {modo === 'pessoal'
                    ? 'Confirme uma importação para consultar suas movimentações.'
                    : 'Escolha um perfil de demonstração ou importe suas movimentações.'}
            </p>
            <div className="actions">
                {modo === 'visitante' && <Botao onClick={ativarDemo}>Abrir demonstração</Botao>}
                <Botao onClick={() => navegar('importacao')}>Abrir Meus dados</Botao>
            </div>
        </Aviso>
    );

    return (
        <>
            <header className="page-head">
                <h1 ref={titulo} tabIndex={-1}>
                    {titulosTela[tela]}
                </h1>
                <p className="muted">
                    {
                        {
                            inicio:
                                modo === 'visitante'
                                    ? 'Explore conceitos ou escolha uma fonte de movimentações.'
                                    : 'Acompanhe os indicadores do conjunto de dados selecionado.',
                            assistente:
                                'Consulte indicadores e explore conceitos financeiros em uma conversa local.',
                            importacao: 'Importe e revise suas movimentações nesta sessão local.',
                            transacoes:
                                'Visualize e filtre receitas e despesas do conjunto selecionado.',
                            orcamento:
                                'Acompanhe os gastos realizados no período. Limites e planejado × realizado dependem de um cadastro futuro.',
                            metas: 'Consulte o progresso das metas de demonstração.',
                            dividas: 'Consulte o resumo das dívidas de demonstração.',
                            simuladores: 'Estime o prazo ou o aporte mensal para um objetivo.',
                            educacao: 'Pesquise conceitos na base educativa local.',
                            configuracoes: 'Gerencie a aparência e o modelo neste navegador.',
                        }[tela]
                    }
                </p>
            </header>
            {tela === 'assistente' &&
                (modo === 'pessoal' ? (
                    fonte ? (
                        <AssistentePessoal key={fonte.id} id={fonte.id} inicial={atalho} />
                    ) : (
                        faltaDados
                    )
                ) : (
                    <Assistente
                        key={`${modo}:${perfil}:${modelo}`}
                        modo={modo}
                        perfil={perfil}
                        modelo={modelo}
                        inicial={atalho}
                    />
                ))}
            {tela === 'importacao' &&
                (modo === 'pessoal' ? (
                    <Importacao
                        estado={estadoPessoal}
                        atualizar={atualizarPessoal}
                        abrirDashboard={() => navegar('inicio')}
                    />
                ) : (
                    <Botao primario onClick={() => navegar('importacao')}>
                        Ativar Meus dados
                    </Botao>
                ))}
            {tela === 'transacoes' &&
                (fonte ? <Transacoes key={fonte.id} fonte={fonte} /> : faltaDados)}
            {(tela === 'orcamento' || (tela === 'inicio' && modo !== 'visitante')) &&
                (fonte ? (
                    <Dashboard
                        key={`${tela}:${fonte.id}`}
                        fonte={fonte}
                        periodo={periodo}
                        aplicarPeriodo={aplicarPeriodo}
                        abrirAssistente={abrirAssistente}
                        orcamento={tela === 'orcamento'}
                    />
                ) : (
                    faltaDados
                ))}
            {(tela === 'metas' || tela === 'dividas') && (
                <CadastroFinanceiro perfil={perfil} pagina={tela} />
            )}
            {tela === 'simuladores' && <Simuladores />}
            {tela === 'educacao' && <ConsultaEducativa />}
            {(tela === 'configuracoes' || (tela === 'inicio' && modo === 'visitante')) && (
                <>
                    <div className="workspace-grid grid gap-4">
                        <Painel className={tela === 'inicio' ? 'highlight' : ''}>
                            {tela === 'inicio' ? (
                                <>
                                    <span className="feature-icon">
                                        <ShieldCheckIcon aria-hidden="true" />
                                    </span>
                                    <h2>Configuração concluída</h2>
                                    <p>Seu perfil de uso local está pronto em modo Visitante.</p>
                                    <p>
                                        Modelo preferido <strong>{modelo ?? 'Sem modelo'}</strong>
                                    </p>
                                    <div className="actions">
                                        <Botao primario onClick={ativarDemo}>
                                            Abrir demonstração
                                        </Botao>
                                        <Botao onClick={() => navegar('importacao')}>
                                            Importar meus dados
                                        </Botao>
                                        <Botao onClick={() => abrirAssistente()}>
                                            Abrir assistente
                                        </Botao>
                                        <Botao onClick={() => navegar('configuracoes')}>
                                            Abrir configurações
                                        </Botao>
                                    </div>
                                </>
                            ) : (
                                <>
                                    <h2>Aparência</h2>
                                    <SeletorTema
                                        tema={preferencias.tema}
                                        onChange={(tema) => gravar({ ...preferencias, tema })}
                                    />
                                    <h2 className="mt-6">Preferências locais</h2>
                                    <p>
                                        Modelo preferido <strong>{modelo ?? 'Sem modelo'}</strong>
                                    </p>
                                    <div className="actions">
                                        <Botao primario onClick={() => revisar('modelo')}>
                                            Reconfigurar modelo
                                        </Botao>
                                        <Botao onClick={() => revisar('completa')}>
                                            Reiniciar onboarding
                                        </Botao>
                                    </div>
                                </>
                            )}
                        </Painel>
                        <Painel>
                            <span className="feature-icon">
                                <CpuIcon aria-hidden="true" />
                            </span>
                            <h2>Ambiente local</h2>
                            <StatusAmbiente verificacao={verificacao} modelo={modelo} />
                            <div className="actions mt-3">
                                <Botao
                                    disabled={verificacao.estado === 'carregando'}
                                    onClick={verificarAgora}
                                >
                                    Verificar novamente
                                </Botao>
                                {precisaRecuperar && (
                                    <>
                                        <Botao onClick={() => revisar('modelo')}>
                                            Escolher outro modelo
                                        </Botao>
                                        <Botao
                                            onClick={() =>
                                                gravar({ ...preferencias, ...SEM_MODELO })
                                            }
                                        >
                                            Usar sem modelo
                                        </Botao>
                                    </>
                                )}
                            </div>
                        </Painel>
                    </div>
                    {tela === 'inicio' && (
                        <div className="mt-4">
                            <ConsultaEducativa />
                        </div>
                    )}
                </>
            )}
        </>
    );
}
