import { useEffect, useRef, useState, type FormEvent } from 'react';
import { Aviso, Botao, Painel } from '@/components/interface';
import { TabelaDados } from '@/components/dados';
import { Revisao } from './revisao';
import { useLeituraLocal } from '@/hooks/use-leitura-local';
import {
    carregarRascunho,
    confirmarPrevia,
    descartarRascunho,
    enviarArquivo,
    removerDados,
    validarArquivo,
} from '@/clients/pessoal';
import type { EstadoImportacao, PreviaImportacao } from '@/types/financas';

type Props = {
    estado?: EstadoImportacao;
    atualizar: () => void;
    abrirDashboard: () => void;
};

export function Importacao(props: Props) {
    const [aviso, setAviso] = useState('');
    const { estado } = props;
    return (
        <>
            <div role="status">{aviso}</div>
            {estado && (
                <Formulario
                    key={estado.rascunho_id ?? estado.dataset_id ?? 'novo'}
                    {...props}
                    setAviso={setAviso}
                />
            )}
        </>
    );
}

function Formulario({
    estado,
    atualizar,
    abrirDashboard,
    setAviso,
}: Props & { setAviso: (texto: string) => void }) {
    const [arquivo, setArquivo] = useState<File>();
    const [mapa, setMapa] = useState<Record<string, string>>();
    const [local, setPrevia] = useState<PreviaImportacao | null>();
    const [ocupada, setOcupada] = useState('');
    const [erro, setErro] = useState('');
    const [remover, setRemover] = useState(false);
    const focoErro = useRef<HTMLDivElement>(null);
    const campoArquivo = useRef<HTMLInputElement>(null);
    const existente = useLeituraLocal(estado?.rascunho_id ?? null, carregarRascunho);
    const rascunho = existente.dados?.id === estado?.rascunho_id ? existente.dados : undefined;
    const colunas = mapa ?? rascunho?.sugeridas ?? {};
    const previa = local === undefined ? rascunho?.previa : local;
    const etapa = previa ? 2 : rascunho ? 1 : estado?.dataset_id ? 3 : 0;

    useEffect(() => {
        if (erro) focoErro.current?.focus();
    }, [erro]);

    async function executar(acao: string, tarefa: () => Promise<void>) {
        if (ocupada) return;
        setOcupada(acao);
        setErro('');
        setAviso('');
        try {
            await tarefa();
        } catch (falha) {
            setErro(falha instanceof Error ? falha.message : 'A operação não pôde ser concluída.');
        } finally {
            setOcupada('');
        }
    }

    function limparInterface() {
        setMapa(undefined);
        setPrevia(null);
        setArquivo(undefined);
        if (campoArquivo.current) campoArquivo.current.value = '';
    }

    function enviar(evento: FormEvent) {
        evento.preventDefault();
        if (!arquivo) return;
        setPrevia(null);
        void executar('Lendo arquivo…', async () => {
            await enviarArquivo(arquivo);
            setMapa(undefined);
            setAviso('Arquivo lido. Revise o mapeamento antes de validar.');
            atualizar();
            setArquivo(undefined);
            if (campoArquivo.current) campoArquivo.current.value = '';
        });
    }

    return (
        <div className="grid gap-4">
            <Aviso>
                <p>
                    Revise e confirme para usar os dados. O rascunho dura 15 minutos. A sessão local
                    expira após 30 minutos sem uso ou 4 horas no total. Trocar de modo mantém os
                    dados até a remoção ou expiração.
                </p>
            </Aviso>
            <ol className="import-steps" aria-label="Etapas da importação">
                {['Arquivo', 'Mapeamento', 'Prévia', 'Confirmação'].map((rotulo, indice) => (
                    <li key={rotulo} aria-current={etapa === indice ? 'step' : undefined}>
                        {rotulo}
                    </li>
                ))}
            </ol>
            <div role="status" aria-atomic="true">
                {ocupada || (existente.carregando ? 'Carregando o rascunho…' : '')}
            </div>
            {erro && (
                <div ref={focoErro} tabIndex={-1} role="alert">
                    <Aviso tipo="danger">
                        <p className="preservar-linhas">{erro}</p>
                    </Aviso>
                </div>
            )}
            {existente.erro && (
                <Aviso tipo="warning">
                    <p>{existente.erro}</p>
                    <Botao onClick={existente.tentarNovamente}>Atualizar rascunho</Botao>
                </Aviso>
            )}
            {estado?.dataset_id && (
                <Painel className="highlight">
                    <h2>Dados confirmados</h2>
                    <p>
                        {estado.movimentacoes}{' '}
                        {estado.movimentacoes === 1
                            ? 'movimentação disponível'
                            : 'movimentações disponíveis'}{' '}
                        para o dashboard e o assistente.
                    </p>
                    <div className="actions">
                        <Botao primario onClick={abrirDashboard}>
                            Abrir minha visão geral
                        </Botao>
                        <Botao disabled={!!ocupada} onClick={() => setRemover(true)}>
                            Remover dados pessoais
                        </Botao>
                    </div>
                    {remover && (
                        <Aviso tipo="warning">
                            <p>
                                Confirme a remoção das movimentações, da prévia e da conversa
                                pessoal desta sessão.
                            </p>
                            <div className="actions">
                                <Botao disabled={!!ocupada} onClick={() => setRemover(false)}>
                                    Cancelar
                                </Botao>
                                <Botao
                                    className="danger-action"
                                    disabled={!!ocupada}
                                    onClick={() =>
                                        void executar('Removendo dados…', async () => {
                                            await removerDados();
                                            limparInterface();
                                            setRemover(false);
                                            atualizar();
                                            setAviso('Dados e conversa pessoal removidos.');
                                        })
                                    }
                                >
                                    Confirmar remoção
                                </Botao>
                            </div>
                        </Aviso>
                    )}
                </Painel>
            )}
            <Painel>
                <h2>{estado?.dataset_id ? 'Substituir importação' : 'Selecionar arquivo'}</h2>
                <p id="limites-importacao">
                    CSV ou primeira aba de um XLSX, até 5 MiB, 10 mil movimentações e 30 colunas.
                    Use células com valores.
                </p>
                <form className="filter-form" onSubmit={enviar}>
                    <label>
                        Arquivo de movimentações
                        <input
                            ref={campoArquivo}
                            type="file"
                            accept=".csv,.xlsx"
                            aria-describedby="limites-importacao"
                            disabled={!!ocupada}
                            onChange={(evento) => {
                                setArquivo(evento.target.files?.[0]);
                                setPrevia(null);
                                setErro('');
                            }}
                        />
                    </label>
                    <Botao primario type="submit" disabled={!arquivo || !!ocupada}>
                        Ler arquivo
                    </Botao>
                </form>
            </Painel>
            {rascunho && (
                <Painel>
                    <h2>Mapear colunas</h2>
                    <p>
                        Data e Valor são obrigatórios. Sem uma coluna de Tipo, o sinal classifica
                        receitas e despesas.
                    </p>
                    <details>
                        <summary>Ver amostra do arquivo</summary>
                        <TabelaDados
                            titulo="Amostra do arquivo original"
                            colunas={rascunho.colunas}
                            linhas={rascunho.amostra}
                        />
                    </details>
                    <fieldset className="mapping-fields" disabled={!!ocupada}>
                        <legend>Campos das movimentações</legend>
                        <div className="mapping-grid">
                            {Object.entries(rascunho.campos).map(([campo, rotulo]) => (
                                <label className="stack-field" key={campo}>
                                    {rotulo}
                                    {rascunho.obrigatorios.includes(campo) ? ' (obrigatório)' : ''}
                                    <select
                                        value={colunas[campo] ?? ''}
                                        onChange={(evento) => {
                                            setMapa({ ...colunas, [campo]: evento.target.value });
                                            setPrevia(null);
                                        }}
                                    >
                                        <option value="">Sem coluna</option>
                                        {rascunho.colunas.map((coluna) => (
                                            <option key={coluna}>{coluna}</option>
                                        ))}
                                    </select>
                                </label>
                            ))}
                        </div>
                    </fieldset>
                    <div className="actions mt-3">
                        <Botao
                            primario
                            disabled={
                                !!ocupada || rascunho.obrigatorios.some((campo) => !colunas[campo])
                            }
                            onClick={() => {
                                setPrevia(null);
                                void executar('Validando movimentações…', async () => {
                                    setPrevia(
                                        await validarArquivo(
                                            rascunho.id,
                                            Object.fromEntries(
                                                Object.entries(colunas).filter(
                                                    ([, valor]) => valor,
                                                ),
                                            ),
                                        ),
                                    );
                                    setAviso(
                                        'Prévia validada. Revise os valores antes de confirmar.',
                                    );
                                });
                            }}
                        >
                            Validar e gerar prévia
                        </Botao>
                        <Botao
                            disabled={!!ocupada}
                            onClick={() =>
                                void executar('Descartando rascunho…', async () => {
                                    await descartarRascunho();
                                    limparInterface();
                                    atualizar();
                                    setAviso('Rascunho descartado.');
                                })
                            }
                        >
                            Descartar rascunho
                        </Botao>
                    </div>
                </Painel>
            )}
            {previa && (
                <Painel>
                    <h2>Revisar prévia</h2>
                    <p>
                        {previa.movimentacoes}{' '}
                        {previa.movimentacoes === 1
                            ? 'movimentação válida'
                            : 'movimentações válidas'}
                        .
                    </p>
                    {previa.possiveis_duplicatas > 0 && (
                        <Aviso tipo="warning">
                            <p>
                                {previa.possiveis_duplicatas} movimentações sinalizadas como
                                possíveis duplicidades. Elas serão mantidas. Revise o arquivo de
                                origem se desejar corrigi-las.
                            </p>
                        </Aviso>
                    )}
                    <Revisao previa={previa} atualizar={setPrevia} ocupada={!!ocupada} executar={executar} />
                    {estado?.dataset_id && (
                        <p>Confirmar substitui o conjunto atual e apaga a conversa associada.</p>
                    )}
                    <Botao
                        primario
                        disabled={!!ocupada}
                        onClick={() =>
                            void executar('Confirmando importação…', async () => {
                                await confirmarPrevia(previa.id);
                                limparInterface();
                                atualizar();
                                setAviso(
                                    'Importação confirmada. Os indicadores pessoais estão disponíveis.',
                                );
                            })
                        }
                    >
                        Confirmar importação
                    </Botao>
                </Painel>
            )}
        </div>
    );
}
