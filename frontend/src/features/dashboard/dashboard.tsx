import { useCallback, useState, type FormEvent } from 'react';
import { moeda, numero, percentual, TabelaDados } from '@/components/dados';
import { Aviso, Botao, Painel } from '@/components/interface';
import { carregarCompromissos } from '@/clients/financas';
import { lerPainel, lerCategoria } from '@/clients/pessoal';
import { useLeituraLocal } from '@/hooks/use-leitura-local';
import type { FonteFinanceira, MesFinanceiro, PainelFinanceiro, Periodo } from '@/types/financas';

import { GraficoOpcional } from './grafico-opcional';

const periodoVazio = { inicio: '', fim: '' };

export function TabelaEvolucao({ meses }: { meses: MesFinanceiro[] }) {
    return (
        <TabelaDados
            titulo="Evolução mensal em reais"
            colunas={['Mês', 'Receitas', 'Despesas', 'Saldo']}
            numericas={[1, 2, 3]}
            linhas={meses.map((mes) => [
                mes.mes,
                moeda.format(mes.entradas),
                moeda.format(mes.saidas),
                moeda.format(mes.saldo),
            ])}
        />
    );
}

export function Dashboard({
    fonte,
    periodo,
    aplicarPeriodo,
    abrirAssistente,
    orcamento = false,
}: {
    fonte: FonteFinanceira;
    periodo: Periodo;
    aplicarPeriodo: (periodo: Periodo) => void;
    abrirAssistente: (pergunta?: string) => void;
    orcamento?: boolean;
}) {
    const [rascunho, setRascunho] = useState(periodo);
    const [erroPeriodo, setErroPeriodo] = useState(false);
    const ler = useCallback(
        (signal: AbortSignal) => lerPainel(fonte, periodo, signal),
        [fonte, periodo],
    );
    const consulta = useLeituraLocal(`${fonte.id}:${periodo.inicio}:${periodo.fim}`, ler);
    const trecho =
        periodo.inicio || periodo.fim
            ? `${periodo.inicio ? dataCurta(periodo.inicio) : 'Início dos registros'} a ${periodo.fim ? dataCurta(periodo.fim) : 'fim dos registros'}`
            : 'Todo o histórico';
    function filtrar(evento: FormEvent) {
        evento.preventDefault();
        const invalido = !!rascunho.inicio && !!rascunho.fim && rascunho.inicio > rascunho.fim;
        setErroPeriodo(invalido);
        if (!invalido) aplicarPeriodo(rascunho);
    }
    return (
        <div className="grid gap-4">
            <Painel>
                <h2>Período</h2>
                <form
                    onSubmit={filtrar}
                    className="filter-form"
                    aria-describedby={erroPeriodo ? 'erro-periodo' : undefined}
                >
                    <label>
                        Data inicial
                        <input
                            type="date"
                            value={rascunho.inicio}
                            onChange={(e) => setRascunho({ ...rascunho, inicio: e.target.value })}
                        />
                    </label>
                    <label>
                        Data final
                        <input
                            type="date"
                            value={rascunho.fim}
                            onChange={(e) => setRascunho({ ...rascunho, fim: e.target.value })}
                        />
                    </label>
                    <Botao type="submit" primario>
                        Aplicar período
                    </Botao>
                    <Botao
                        onClick={() => {
                            setRascunho(periodoVazio);
                            setErroPeriodo(false);
                            aplicarPeriodo(periodoVazio);
                        }}
                    >
                        Todo o histórico
                    </Botao>
                </form>
                {erroPeriodo && (
                    <p id="erro-periodo" role="alert" className="field-error">
                        A data final deve ser igual ou posterior à inicial.
                    </p>
                )}
            </Painel>
            <div role="status">
                {consulta.carregando && <p>Carregando indicadores…</p>}
                {consulta.erro && (
                    <Aviso tipo="danger">
                        <p>{consulta.erro}</p>
                        <Botao onClick={consulta.tentarNovamente}>Tentar novamente</Botao>
                    </Aviso>
                )}
            </div>
            {consulta.dados &&
                (orcamento ? (
                    <>
                        <Painel className="highlight">
                            <h2>Despesas realizadas</h2>
                            <p className="metric-value">
                                {moeda.format(consulta.dados.essenciais.despesas_totais)}
                            </p>
                            <p>
                                Despesas essenciais ·{' '}
                                {moeda.format(consulta.dados.essenciais.despesas_essenciais)} (
                                {percentual(consulta.dados.essenciais.percentual_essenciais)})
                            </p>
                        </Painel>
                        <Categorias
                            key={trecho}
                            fonte={fonte}
                            periodo={periodo}
                            categorias={consulta.dados.categorias}
                        />
                    </>
                ) : (
                    <Indicadores
                        key={`${fonte.id}:${trecho}`}
                        dados={consulta.dados}
                        fonte={fonte}
                        periodo={periodo}
                        trecho={trecho}
                        abrirAssistente={abrirAssistente}
                    />
                ))}
            {fonte.modo === 'demonstracao' && !orcamento && (
                <CompromissosAtuais perfil={fonte.id} />
            )}
        </div>
    );
}

function dataCurta(iso: string) {
    return iso.split('-').reverse().join('/');
}

function Indicadores({
    dados,
    fonte,
    periodo,
    trecho,
    abrirAssistente,
}: {
    dados: PainelFinanceiro;
    fonte: FonteFinanceira;
    periodo: Periodo;
    trecho: string;
    abrirAssistente: (pergunta?: string) => void;
}) {
    const { resumo, evolucao, categorias, recorrentes, essenciais } = dados;
    const vazio = resumo.quantidade_transacoes === 0;
    return (
        <>
            {vazio ? (
                <Aviso>
                    <p>
                        Sem movimentações no período selecionado. Experimente outro intervalo ou
                        consulte todo o histórico.
                    </p>
                </Aviso>
            ) : (
                <>
                    <div className="dashboard-top grid gap-4">
                        <Painel className="highlight">
                            <h2>Saldo do período</h2>
                            <p
                                className={`balance-value ${resumo.saldo < 0 ? 'negative-value' : ''}`}
                            >
                                {moeda.format(resumo.saldo)}
                            </p>
                            <p>
                                {trecho} · {numero.format(resumo.quantidade_transacoes)}{' '}
                                movimentações
                            </p>
                        </Painel>
                        <div className="metric-pair grid gap-4">
                            <Painel>
                                <h2>Receitas</h2>
                                <p className="metric-value">{moeda.format(resumo.entradas)}</p>
                            </Painel>
                            <Painel>
                                <h2>Despesas</h2>
                                <p className="metric-value">{moeda.format(resumo.saidas)}</p>
                            </Painel>
                        </div>
                    </div>
                    <div className="dashboard-top grid gap-4">
                        <Painel>
                            <h2>Evolução financeira</h2>
                            <p className="muted">Receitas, despesas e saldo por mês, em reais.</p>
                            {evolucao.length > 1 && <GraficoOpcional meses={evolucao} />}
                            <TabelaEvolucao meses={evolucao} />
                        </Painel>
                        <Painel className="education-panel">
                            <h2>Entenda os seus números</h2>
                            <dl className="facts">
                                <div>
                                    <dt>Taxa de poupança</dt>
                                    <dd>{percentual(resumo.taxa_poupanca_percentual)}</dd>
                                </div>
                                <div>
                                    <dt>Despesas essenciais</dt>
                                    <dd>{percentual(essenciais.percentual_essenciais)}</dd>
                                </div>
                            </dl>
                            <div className="actions mt-3">
                                <Botao
                                    onClick={() =>
                                        abrirAssistente(
                                            periodo.inicio && periodo.fim
                                                ? `/saldo de ${periodo.inicio} a ${periodo.fim}`
                                                : periodo.inicio || periodo.fim
                                                  ? undefined
                                                  : '/saldo',
                                        )
                                    }
                                >
                                    Consultar no assistente
                                </Botao>
                            </div>
                        </Painel>
                    </div>
                    <Categorias fonte={fonte} periodo={periodo} categorias={categorias} />
                    <Painel>
                        <h2>Gastos recorrentes</h2>
                        {recorrentes.length ? (
                            <TabelaDados
                                titulo="Despesas recorrentes no período"
                                colunas={[
                                    'Descrição',
                                    'Categoria',
                                    'Total',
                                    'Valor médio',
                                    'Ocorrências',
                                ]}
                                numericas={[2, 3, 4]}
                                linhas={recorrentes.map((item) => [
                                    item.descricao,
                                    item.categoria,
                                    moeda.format(item.valor_total),
                                    moeda.format(item.valor_medio),
                                    item.ocorrencias,
                                ])}
                            />
                        ) : (
                            <p>Nenhuma despesa recorrente neste período.</p>
                        )}
                    </Painel>
                </>
            )}
        </>
    );
}

function Categorias({
    fonte,
    periodo,
    categorias,
}: {
    fonte: FonteFinanceira;
    periodo: Periodo;
    categorias: Record<string, number>;
}) {
    const [categoria, setCategoria] = useState('');
    const itens = Object.entries(categorias);
    const maior = Math.max(1, ...itens.map(([, valor]) => valor));
    const ler = useCallback(
        (signal: AbortSignal) => lerCategoria(fonte, categoria, periodo, signal),
        [fonte, categoria, periodo],
    );
    const detalhe = useLeituraLocal(categoria || null, ler);
    return (
        <Painel>
            <h2>Gastos por categoria</h2>
            {itens.length ? (
                <>
                    <ul className="category-chart">
                        {itens.map(([nome, valor]) => (
                            <li key={nome}>
                                <span>{nome}</span>
                                <strong className="number">{moeda.format(valor)}</strong>
                                <span className="category-track" aria-hidden="true">
                                    <i style={{ width: `${(valor / maior) * 100}%` }} />
                                </span>
                            </li>
                        ))}
                    </ul>
                    <label className="stack-field">
                        Consultar categoria
                        <select value={categoria} onChange={(e) => setCategoria(e.target.value)}>
                            <option value="">Selecione</option>
                            {itens.map(([nome]) => (
                                <option key={nome}>{nome}</option>
                            ))}
                        </select>
                    </label>
                    <div role="status">
                        {detalhe.carregando && <p>Consultando categoria…</p>}
                        {detalhe.erro && (
                            <Aviso tipo="danger">
                                <p>{detalhe.erro}</p>
                                <Botao onClick={detalhe.tentarNovamente}>Tentar novamente</Botao>
                            </Aviso>
                        )}
                        {detalhe.dados && (
                            <p>
                                {detalhe.dados.categoria_consultada} ·{' '}
                                {moeda.format(detalhe.dados.valor_total)} em{' '}
                                {detalhe.dados.quantidade_transacoes} movimentações.
                            </p>
                        )}
                    </div>
                </>
            ) : (
                <p>Nenhuma despesa neste período.</p>
            )}
        </Painel>
    );
}

function CompromissosAtuais({ perfil }: { perfil: string }) {
    const ler = useCallback(
        (signal: AbortSignal) => carregarCompromissos(perfil, signal),
        [perfil],
    );
    const consulta = useLeituraLocal(perfil, ler);
    const dividas = consulta.dados?.dividas;
    return (
        <Painel>
            <h2>Metas e dívidas</h2>
            <p className="muted">Cadastro atual do perfil sintético.</p>
            <div role="status">
                {consulta.carregando && <p>Carregando compromissos…</p>}
                {consulta.erro && (
                    <Aviso tipo="danger">
                        <p>{consulta.erro}</p>
                        <Botao onClick={consulta.tentarNovamente}>Tentar novamente</Botao>
                    </Aviso>
                )}
            </div>
            {consulta.dados && dividas && (
                <>
                    <p>
                        {dividas.quantidade_dividas_ativas}{' '}
                        {dividas.quantidade_dividas_ativas === 1
                            ? 'dívida ativa'
                            : 'dívidas ativas'}{' '}
                        · {moeda.format(dividas.saldo_devedor_total)} de saldo devedor.
                    </p>
                    {consulta.dados.metas.length ? (
                        <TabelaDados
                            titulo="Progresso das metas"
                            colunas={['Meta', 'Valor atual', 'Objetivo', 'Progresso']}
                            numericas={[1, 2, 3]}
                            linhas={consulta.dados.metas.map((meta) => [
                                meta.nome,
                                moeda.format(meta.valor_atual),
                                moeda.format(meta.valor_alvo),
                                percentual(meta.percentual_concluido),
                            ])}
                        />
                    ) : (
                        <p>Nenhuma meta cadastrada.</p>
                    )}
                </>
            )}
        </Painel>
    );
}
