import { useCallback, useState, type FormEvent } from 'react';
import { carregarCompromissos, consultar } from '@/clients/financas';
import { moeda, percentual, TabelaDados } from '@/components/dados';
import { Aviso, Botao, Painel } from '@/components/interface';
import { useLeituraLocal } from '@/hooks/use-leitura-local';

export function CadastroFinanceiro({
    perfil,
    pagina,
}: {
    perfil: string | null;
    pagina: 'metas' | 'dividas';
}) {
    const ler = useCallback(
        (signal: AbortSignal) => carregarCompromissos(perfil!, signal),
        [perfil],
    );
    const consulta = useLeituraLocal(perfil, ler);
    if (!perfil)
        return (
            <Aviso>
                <p>
                    Os cadastros de metas e dívidas estão disponíveis para perfis de Demonstração. A
                    planilha pessoal contém somente movimentações.
                </p>
            </Aviso>
        );
    const metas = consulta.dados?.metas;
    const dividas = consulta.dados?.dividas;
    return (
        <Painel>
            <h2>
                {pagina === 'metas'
                    ? 'Progresso das metas cadastradas'
                    : 'Resumo das dívidas cadastradas'}
            </h2>
            <p className="muted">Dados sintéticos do perfil selecionado.</p>
            <div role="status">
                {consulta.carregando && <p>Consultando cadastro…</p>}
                {consulta.erro && (
                    <Aviso tipo="danger">
                        <p>{consulta.erro}</p>
                        <Botao onClick={consulta.tentarNovamente}>Tentar novamente</Botao>
                    </Aviso>
                )}
            </div>
            {pagina === 'metas' &&
                metas &&
                (metas.length ? (
                    <TabelaDados
                        titulo="Metas sintéticas"
                        colunas={['Meta', 'Atual', 'Objetivo', 'Progresso', 'Prazo']}
                        numericas={[1, 2, 3]}
                        linhas={metas.map((meta) => [
                            meta.nome,
                            moeda.format(meta.valor_atual),
                            moeda.format(meta.valor_alvo),
                            percentual(meta.percentual_concluido),
                            meta.prazo,
                        ])}
                    />
                ) : (
                    <p>Nenhuma meta cadastrada neste perfil.</p>
                ))}
            {pagina === 'dividas' &&
                dividas &&
                (dividas.quantidade_dividas_ativas ? (
                    <dl className="facts">
                        <div>
                            <dt>Dívidas ativas</dt>
                            <dd>{dividas.quantidade_dividas_ativas}</dd>
                        </div>
                        <div>
                            <dt>Saldo devedor</dt>
                            <dd>{moeda.format(dividas.saldo_devedor_total)}</dd>
                        </div>
                        <div>
                            <dt>Parcelas mensais</dt>
                            <dd>{moeda.format(dividas.parcelas_mensais_total)}</dd>
                        </div>
                        <div>
                            <dt>Comprometimento da renda</dt>
                            <dd>{percentual(dividas.comprometimento_renda_percentual)}</dd>
                        </div>
                    </dl>
                ) : (
                    <p>Nenhuma dívida ativa neste perfil.</p>
                ))}
        </Painel>
    );
}

type Resultado =
    | { tipo: 'prazo'; meses_estimados: number; data_estimada: string; valor_faltante: number }
    | {
          tipo: 'aporte';
          aporte_mensal_necessario: number;
          meses_restantes: number;
          valor_faltante: number;
      };

export function Simuladores() {
    const [tipo, setTipo] = useState<'prazo' | 'aporte'>('prazo');
    const [meta, setMeta] = useState('');
    const [atual, setAtual] = useState('0');
    const [aporte, setAporte] = useState('');
    const [meses, setMeses] = useState('');
    const [resultado, setResultado] = useState<Resultado>();
    const [ocupado, setOcupado] = useState(false);
    const [erro, setErro] = useState('');
    async function simular(evento: FormEvent) {
        evento.preventDefault();
        setOcupado(true);
        setErro('');
        setResultado(undefined);
        const valores = { valor_meta: Number(meta), valor_atual: Number(atual) };
        try {
            if (tipo === 'prazo') {
                const resposta = await consultar<
                    Omit<Extract<Resultado, { tipo: 'prazo' }>, 'tipo'>
                >('simulador/prazo', {
                    method: 'POST',
                    body: { ...valores, aporte_mensal: Number(aporte) },
                });
                setResultado({ tipo, ...resposta });
            } else {
                const resposta = await consultar<
                    Omit<Extract<Resultado, { tipo: 'aporte' }>, 'tipo'>
                >('simulador/aporte', {
                    method: 'POST',
                    body: { ...valores, meses_restantes: Number(meses) },
                });
                setResultado({ tipo, ...resposta });
            }
        } catch (falha) {
            setErro(falha instanceof Error ? falha.message : 'Não foi possível simular.');
        } finally {
            setOcupado(false);
        }
    }
    return (
        <div className="grid gap-4">
            <Painel>
                <h2>Simular aportes para um objetivo</h2>
                <p>A simulação considera aportes mensais constantes, sem rentabilidade.</p>
                <form
                    onSubmit={(evento) => void simular(evento)}
                    onChange={() => setResultado(undefined)}
                >
                    <fieldset disabled={ocupado} className="filter-form">
                        <legend>Parâmetros da simulação</legend>
                        <label>
                            Quero estimar
                            <select
                                value={tipo}
                                onChange={(e) => setTipo(e.target.value as 'prazo' | 'aporte')}
                            >
                                <option value="prazo">Prazo para alcançar a meta</option>
                                <option value="aporte">Aporte mensal necessário</option>
                            </select>
                        </label>
                        <label>
                            Valor da meta (R$)
                            <input
                                required
                                type="number"
                                min="0.01"
                                max="1000000000"
                                step="0.01"
                                value={meta}
                                onChange={(e) => setMeta(e.target.value)}
                            />
                        </label>
                        <label>
                            Valor já guardado (R$)
                            <input
                                required
                                type="number"
                                min="0"
                                max="1000000000"
                                step="0.01"
                                value={atual}
                                onChange={(e) => setAtual(e.target.value)}
                            />
                        </label>
                        {tipo === 'prazo' ? (
                            <label>
                                Aporte mensal (R$)
                                <input
                                    required
                                    type="number"
                                    min="0.01"
                                    max="1000000000"
                                    step="0.01"
                                    value={aporte}
                                    onChange={(e) => setAporte(e.target.value)}
                                />
                            </label>
                        ) : (
                            <label>
                                Prazo (meses)
                                <input
                                    required
                                    type="number"
                                    min="1"
                                    max="1200"
                                    step="1"
                                    value={meses}
                                    onChange={(e) => setMeses(e.target.value)}
                                />
                            </label>
                        )}
                        <Botao primario type="submit" disabled={ocupado}>
                            Calcular
                        </Botao>
                    </fieldset>
                </form>
                {erro && (
                    <p role="alert" className="field-error">
                        {erro}
                    </p>
                )}
            </Painel>
            <div role="status">
                {ocupado && <p>Calculando a simulação…</p>}
                {resultado && (
                    <Painel className="highlight">
                        <h2>Resultado da simulação</h2>
                        <p>Valor faltante · {moeda.format(resultado.valor_faltante)}</p>
                        {resultado.tipo === 'prazo' ? (
                            <p>
                                Prazo estimado · {resultado.meses_estimados}{' '}
                                {resultado.meses_estimados === 1 ? 'mês' : 'meses'} ·{' '}
                                {resultado.data_estimada.split('-').reverse().join('/')}
                            </p>
                        ) : (
                            <p>
                                Aporte mensal estimado ·{' '}
                                {moeda.format(resultado.aporte_mensal_necessario)}
                            </p>
                        )}
                    </Painel>
                )}
            </div>
        </div>
    );
}
