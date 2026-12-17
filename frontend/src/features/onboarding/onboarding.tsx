'use client';

import { useEffect, useRef, useState } from 'react';
import {
    ArrowLeftIcon,
    ArrowRightIcon,
    CheckCircleIcon,
    CpuIcon,
    LockKeyIcon,
} from '@phosphor-icons/react';
import { Aviso, Botao, Painel, SeletorTema } from '@/components/interface';
import { useAmbiente } from '@/hooks/use-ambiente';
import {
    SEM_MODELO,
    montarPreferencias,
    type Preferencias,
    type Tema,
    type UsoModelo,
} from '@/features/preferencias/preferencias';
import type { Ambiente } from '@/types/ambiente';
import { StatusAmbiente, emGB } from './ambiente';

const etapas = [
    ['Boas-vindas', 'Boas-vindas ao FinGuia'],
    ['Privacidade', 'Planeje suas finanças no seu computador'],
    ['Ambiente', 'Diagnóstico do ambiente'],
    ['Modelos', 'Escolha um modelo local'],
    ['Aparência', 'Como você prefere usar o FinGuia?'],
    ['Revisão', 'Revise suas preferências'],
] as const;

const nomesTema = { system: 'Sistema (automático)', light: 'Claro', dark: 'Escuro' };

export function Onboarding({
    inicial,
    reconfigurando,
    tema,
    mudarTema,
    concluir,
    cancelar,
}: {
    inicial: Preferencias | null;
    reconfigurando: boolean;
    tema: Tema;
    mudarTema: (tema: Tema) => void;
    concluir: (preferencias: Preferencias) => void;
    cancelar?: () => void;
}) {
    const [etapa, setEtapa] = useState(reconfigurando ? 2 : 0);
    const [uso, setUso] = useState<UsoModelo>(inicial ?? SEM_MODELO);
    const [pulou, setPulou] = useState(false);
    const [validando, setValidando] = useState(false);
    const [verificado, setVerificado] = useState(false);
    const titulo = useRef<HTMLHeadingElement>(null);
    const diagnostico = useAmbiente();
    const confirmacao = useAmbiente();
    const ambiente =
        diagnostico.verificacao.estado === 'pronto' ? diagnostico.verificacao.ambiente : null;
    const selecionado = ambiente?.instalados.some((modelo) => modelo.tag === uso.modelo);
    const aguardando = diagnostico.verificacao.estado === 'carregando';

    useEffect(() => {
        titulo.current?.focus();
    }, [etapa]);

    function semModelo() {
        diagnostico.limpar();
        confirmacao.limpar();
        setUso(SEM_MODELO);
        setPulou(true);
        setVerificado(false);
        setEtapa(4);
    }

    function voltar() {
        if (aguardando) diagnostico.limpar();
        confirmacao.limpar();
        setVerificado(false);
        setEtapa(etapa === 4 && pulou ? 2 : etapa - 1);
    }

    async function confirmar() {
        if (uso.modo === 'sem-llm') {
            concluir(montarPreferencias(uso, tema));
            return;
        }
        setValidando(true);
        setVerificado(false);
        try {
            const resultado = await confirmacao.verificar({ modelo: uso.modelo });
            if (resultado?.modelo_preferido_disponivel) {
                concluir(montarPreferencias(uso, tema));
            } else {
                setVerificado(true);
            }
        } finally {
            setValidando(false);
        }
    }

    return (
        <div className="onboarding">
            <header className="page-head">
                <p className="step-label">
                    Etapa {etapa + 1} de {etapas.length} · {etapas[etapa][0]}
                </p>
                <progress
                    max={etapas.length}
                    value={etapa + 1}
                    aria-label="Etapas da configuração"
                />
                <h1 ref={titulo} tabIndex={-1}>
                    {etapas[etapa][1]}
                </h1>
            </header>
            <Painel className="setup-card grid gap-4">
                {etapa === 0 && (
                    <>
                        <p className="intro">
                            Organize sua vida financeira com um guia que roda no seu computador.
                        </p>
                        <Aviso>
                            <p>
                                Você pode configurar um modelo de linguagem local ou usar o FinGuia
                                sem modelo.
                            </p>
                        </Aviso>
                    </>
                )}
                {etapa === 1 && (
                    <>
                        <span className="feature-icon">
                            <LockKeyIcon aria-hidden="true" />
                        </span>
                        <p className="intro">
                            O navegador conversa com o FinGuia no próprio computador. Se escolher um
                            modelo, o processamento usa o Ollama local.
                        </p>
                        <p>
                            O modo Visitante está disponível nesta etapa. A preferência de modelo e
                            a aparência ficam neste navegador. A configuração dispensa contas e
                            dados financeiros.
                        </p>
                    </>
                )}
                {etapa === 2 && (
                    <>
                        <span className="feature-icon">
                            <CpuIcon aria-hidden="true" />
                        </span>
                        <p>
                            O diagnóstico consulta o processador, a memória, o disco e as GPUs
                            detectáveis, além de verificar o Ollama e os modelos locais.
                        </p>
                        <StatusAmbiente
                            verificacao={diagnostico.verificacao}
                            modelo={uso.modelo}
                            mostrarHardware
                        />
                        <div className="actions">
                            <Botao
                                disabled={aguardando}
                                onClick={() =>
                                    void diagnostico.verificar({
                                        completo: true,
                                        modelo: uso.modelo ?? undefined,
                                    })
                                }
                            >
                                {diagnostico.verificacao.estado === 'inicial'
                                    ? 'Verificar ambiente'
                                    : 'Verificar novamente'}
                            </Botao>
                        </div>
                    </>
                )}
                {etapa === 3 && ambiente && (
                    <Modelos
                        ambiente={ambiente}
                        selecionado={uso.modelo}
                        escolher={(modelo) => {
                            setUso({ modo: 'llm', modelo });
                            setPulou(false);
                        }}
                    />
                )}
                {etapa === 4 && (
                    <>
                        <p>
                            Escolha um tema para ver como ele fica. A opção Sistema acompanha a
                            aparência do seu sistema operacional.
                        </p>
                        <SeletorTema tema={tema} onChange={mudarTema} />
                    </>
                )}
                {etapa === 5 && (
                    <>
                        <dl className="facts">
                            <div>
                                <dt>Modo de dados</dt>
                                <dd>Visitante</dd>
                            </div>
                            <div>
                                <dt>Modelo de linguagem</dt>
                                <dd>{uso.modelo ?? 'Sem modelo'}</dd>
                            </div>
                            <div>
                                <dt>Aparência</dt>
                                <dd>{nomesTema[tema]}</dd>
                            </div>
                        </dl>
                        <p>Você pode mudar essas escolhas depois em Configurações.</p>
                        {(validando || verificado) && (
                            <StatusAmbiente
                                verificacao={confirmacao.verificacao}
                                modelo={uso.modelo}
                            />
                        )}
                        {verificado && (
                            <div>
                                <Botao
                                    onClick={() => {
                                        setUso(SEM_MODELO);
                                        setVerificado(false);
                                    }}
                                >
                                    Usar sem modelo
                                </Botao>
                            </div>
                        )}
                    </>
                )}
                <div className="actions setup-actions">
                    {etapa > 0 && (
                        <Botao disabled={validando} onClick={voltar}>
                            <ArrowLeftIcon aria-hidden="true" /> Voltar
                        </Botao>
                    )}
                    {[0, 2, 3].includes(etapa) && (
                        <Botao onClick={semModelo}>Continuar sem modelo</Botao>
                    )}
                    {etapa < 5 ? (
                        <Botao
                            primario
                            disabled={
                                (etapa === 2 && ambiente?.ollama !== 'disponivel') ||
                                (etapa === 3 && !selecionado)
                            }
                            onClick={() => {
                                if (etapa === 3) setPulou(false);
                                setEtapa(etapa + 1);
                            }}
                        >
                            {etapa === 0 ? 'Começar' : etapa === 2 ? 'Ver modelos' : 'Continuar'}{' '}
                            <ArrowRightIcon aria-hidden="true" />
                        </Botao>
                    ) : (
                        <Botao primario disabled={validando} onClick={() => void confirmar()}>
                            Concluir configuração <CheckCircleIcon aria-hidden="true" />
                        </Botao>
                    )}
                </div>
                {cancelar && (
                    <button type="button" className="text-button" onClick={cancelar}>
                        Cancelar revisão
                    </button>
                )}
            </Painel>
        </div>
    );
}

function Modelos({
    ambiente,
    selecionado,
    escolher,
}: {
    ambiente: Ambiente;
    selecionado: string | null;
    escolher: (modelo: string) => void;
}) {
    const recomendado = ambiente.recomendado;
    return (
        <>
            <Aviso>
                {recomendado ? (
                    <>
                        <p>
                            <strong>Recomendação do FinGuia</strong> · {recomendado.tag}
                        </p>
                        <p>
                            O backend considerou a memória disponível e verificou as capacidades
                            reportadas pelo Ollama.
                        </p>
                        {recomendado.evidencia ? (
                            <p>
                                Benchmark do projeto para esta versão:{' '}
                                {recomendado.evidencia.hibrido_aprovados} de{' '}
                                {recomendado.evidencia.hibrido_tentativas} casos aprovados no modo
                                híbrido.
                            </p>
                        ) : (
                            <p>
                                Esta versão ainda não tem resultado correspondente no benchmark do
                                projeto.
                            </p>
                        )}
                        {recomendado.capacidades.length > 0 && (
                            <details>
                                <summary>Capacidades reportadas</summary>
                                <p>{recomendado.capacidades.join(', ')}</p>
                            </details>
                        )}
                    </>
                ) : (
                    <p>
                        Nenhum modelo instalado foi recomendado para os recursos detectados. Você
                        pode selecionar um modelo manualmente.
                    </p>
                )}
            </Aviso>
            <fieldset className="model-list">
                <legend>Modelos instalados</legend>
                {ambiente.instalados.map((modelo) => (
                    <label className="model-option" key={modelo.tag}>
                        <input
                            type="radio"
                            name="modelo"
                            value={modelo.tag}
                            checked={modelo.tag === selecionado}
                            onChange={() => escolher(modelo.tag)}
                        />
                        <span>
                            <strong>{modelo.tag}</strong>
                            <span className="muted block">
                                {modelo.bytes > 0 ? emGB(modelo.bytes) : 'Tamanho não informado'}
                                {modelo.quantizacao && ` · ${modelo.quantizacao}`}
                            </span>
                        </span>
                    </label>
                ))}
            </fieldset>
            <details>
                <summary>Como adicionar outro modelo</summary>
                <p>
                    Execute <code>ollama pull &lt;tag&gt;</code> no terminal. Depois volte ao
                    diagnóstico e verifique o ambiente novamente.
                </p>
            </details>
        </>
    );
}
