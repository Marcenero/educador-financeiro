import { moeda, numero, percentual, TabelaDados } from '@/components/dados';
import { Aviso, Painel } from '@/components/interface';
import type { MesFinanceiro, Turno } from '@/types/financas';

import { GraficoOpcional } from '../dashboard/grafico-opcional';
import { RevisaoPlano } from './revisao-plano';

const rotas = {
    plano: 'Plano de consultas',
    direta: 'Consulta determinística',
    conhecimento: 'Base educativa',
    explicacao: 'Explicação local',
    educacao_llm: 'Educação com modelo local',
    agente: 'Planejamento supervisionado',
    esclarecimento: 'Pedido de esclarecimento',
    bloqueada: 'Consulta bloqueada',
};

const indicadores: Record<string, [string, (valor: number) => string]> = {
    saldo: ['Saldo', moeda.format],
    entradas: ['Receitas', moeda.format],
    saidas: ['Despesas', moeda.format],
    valor_total: ['Total da categoria', moeda.format],
    taxa_poupanca_percentual: ['Taxa de poupança', percentual],
    despesas_essenciais: ['Despesas essenciais', moeda.format],
    percentual_essenciais: ['Percentual essencial', percentual],
    saldo_devedor_total: ['Saldo devedor', moeda.format],
    parcelas_mensais_total: ['Parcelas mensais', moeda.format],
    comprometimento_renda_percentual: ['Comprometimento da renda', percentual],
    quantidade_dividas_ativas: ['Dívidas ativas', numero.format],
    quantidade_transacoes: ['Movimentações', numero.format],
    meses_estimados: ['Prazo em meses', numero.format],
    aporte_mensal_necessario: ['Aporte mensal necessário', moeda.format],
    valor_faltante: ['Valor faltante', moeda.format],
    despesas_totais: ['Despesas realizadas', moeda.format],
};

type Coluna = [chave: string, rotulo: string, formatar?: (valor: number) => string];
const tabelas: Record<string, { titulo: string; colunas: Coluna[] }> = {
    movimentacoes: {
        titulo: 'Movimentações mais recentes',
        colunas: [
            ['data', 'Data'],
            ['descricao', 'Descrição'],
            ['categoria', 'Categoria'],
            ['tipo', 'Tipo'],
            ['valor', 'Valor', moeda.format],
        ],
    },
    comparacao_mensal: {
        titulo: 'Comparação mensal',
        colunas: [
            ['mes', 'Mês'],
            ['entradas', 'Receitas', moeda.format],
            ['saidas', 'Despesas', moeda.format],
            ['saldo', 'Saldo', moeda.format],
        ],
    },
    gastos_recorrentes: {
        titulo: 'Gastos recorrentes',
        colunas: [
            ['descricao', 'Descrição'],
            ['categoria', 'Categoria'],
            ['valor_total', 'Total', moeda.format],
            ['ocorrencias', 'Ocorrências', numero.format],
        ],
    },
    metas: {
        titulo: 'Metas',
        colunas: [
            ['nome', 'Meta'],
            ['valor_atual', 'Atual', moeda.format],
            ['valor_alvo', 'Objetivo', moeda.format],
            ['percentual_concluido', 'Progresso', percentual],
        ],
    },
    transacoes: {
        titulo: 'Movimentações da categoria',
        colunas: [
            ['data', 'Data'],
            ['descricao', 'Descrição'],
            ['valor', 'Valor', moeda.format],
        ],
    },
    maiores_gastos: {
        titulo: 'Maiores gastos',
        colunas: [
            ['data', 'Data'],
            ['descricao', 'Descrição'],
            ['valor', 'Valor', moeda.format],
        ],
    },
};

function registro(valor: unknown): valor is Record<string, unknown> {
    return !!valor && typeof valor === 'object' && !Array.isArray(valor);
}

function mesFinanceiro(valor: unknown): valor is MesFinanceiro {
    return (
        registro(valor) &&
        typeof valor.mes === 'string' &&
        [valor.entradas, valor.saidas, valor.saldo].every(
            (campo) => typeof campo === 'number' && Number.isFinite(campo),
        )
    );
}

function BlocosDados({ dados }: { dados: Record<string, unknown> }) {
    const valores = Object.entries(indicadores).flatMap(([chave, [rotulo, formatar]]) =>
        typeof dados[chave] === 'number' ? [{ rotulo, valor: formatar(dados[chave]) }] : [],
    );
    const categorias = registro(dados.categorias)
        ? Object.entries(dados.categorias).filter(
              (item): item is [string, number] => typeof item[1] === 'number',
          )
        : [];
    const meses = Array.isArray(dados.comparacao_mensal)
        ? dados.comparacao_mensal.filter(mesFinanceiro)
        : [];
    return (
        <>
            {typeof dados.recorte === 'string' && (
                <p className="muted">Período consultado · {dados.recorte}</p>
            )}
            {valores.length > 0 && (
                <dl className="chat-metrics">
                    {valores.map(({ rotulo, valor }) => (
                        <div key={rotulo}>
                            <dt>{rotulo}</dt>
                            <dd>{valor}</dd>
                        </div>
                    ))}
                </dl>
            )}
            {categorias.length > 0 && (
                <TabelaDados
                    titulo="Gastos por categoria"
                    colunas={['Categoria', 'Despesa']}
                    numericas={[1]}
                    linhas={categorias.map(([nome, valor]) => [nome, moeda.format(valor)])}
                />
            )}
            {meses.length > 1 && <GraficoOpcional meses={meses} />}
            {Object.entries(tabelas).map(([chave, { titulo, colunas }]) => {
                const valores = dados[chave];
                if (!Array.isArray(valores)) return null;
                const linhas = valores.filter(registro);
                if (!linhas.length) return null;
                return (
                    <TabelaDados
                        key={chave}
                        titulo={titulo}
                        colunas={colunas.map(([, nome]) => nome)}
                        numericas={colunas.flatMap(([, , fn], i) => (fn ? [i] : []))}
                        linhas={linhas.map((linha) =>
                            colunas.map(([campo, , formatar]) => {
                                const valor = linha[campo];
                                return typeof valor === 'number' && formatar
                                    ? formatar(valor)
                                    : typeof valor === 'string'
                                      ? valor
                                      : '—';
                            }),
                        )}
                    />
                );
            })}
        </>
    );
}

function fonteHttps(valor: string): URL | null {
    try {
        const url = new URL(valor);
        return url.protocol === 'https:' && !url.username && !url.password ? url : null;
    } catch {
        return null;
    }
}

export function Fonte({ valor }: { valor: string }) {
    const url = fonteHttps(valor);
    return url ? (
        <a href={url.href} target="_blank" rel="noreferrer">
            {url.hostname}
            {url.pathname}
        </a>
    ) : (
        <span>{valor}</span>
    );
}

export function RespostaAssistente({
    turno,
    completar,
    ativo, ocupado, enviar,
}: {
    turno: Turno;
    completar: (texto: string) => void;
    ativo: boolean;
    ocupado: boolean;
    enviar: (texto: string) => void;
}) {
    const { resposta } = turno;
    const texto = resposta.texto
        .replace(/\[Consultar a fonte\]\(https?:\/\/[^)]+\)/g, '')
        .replace(/\*\*/g, '');
    return (
        <Painel className="chat-answer">
            <h3>FinGuia</h3>
            {turno.planejamento && (
                <RevisaoPlano progresso={turno.planejamento} ativo={ativo}
                    ocupado={ocupado} enviar={enviar} preencher={completar} />
            )}
            {turno.consulta && (
                <p className="muted">
                    Consulta completada pelo período informado · {turno.consulta}
                </p>
            )}
            {turno.aviso && (
                <Aviso tipo="warning">
                    <p>{turno.aviso}</p>
                </Aviso>
            )}
            {resposta.status === 'erro' && (
                <p className="field-error">A resposta pode estar incompleta.</p>
            )}
            {resposta.status === 'esclarecimento' ? (
                <Aviso tipo="warning">
                    <p role="status">{resposta.interpretacao?.esclarecimento || texto}</p>
                </Aviso>
            ) : <p className="chat-text">{texto}</p>}
            {resposta.rota === 'conhecimento' ? (
                <p>Conteúdo da base local · Sem geração por IA</p>
            ) : (
                <BlocosDados dados={resposta.dados} />
            )}
            {(resposta.rota === 'agente' || resposta.rota === 'plano') &&
                resposta.ferramentas
                    .filter((item) => item.sucesso && item.dados)
                    .map((item, indice) => (
                        <details key={indice}>
                            <summary>Dados da consulta {indice + 1}</summary>
                            <BlocosDados dados={item.dados!} />
                        </details>
                    ))}
            {resposta.fontes.length > 0 && (
                <div className="chat-sources">
                    <h4>Fontes</h4>
                    <ul>
                        {[...new Set(resposta.fontes)].map((fonte) => (
                            <li key={fonte}>
                                <Fonte valor={fonte} />
                            </li>
                        ))}
                    </ul>
                </div>
            )}
            {resposta.status === 'esclarecimento' && !turno.planejamento && (
                <button
                    type="button"
                    className="text-button"
                    onClick={() => completar(turno.pergunta)}
                >
                    Completar pergunta
                </button>
            )}
            <details>
                <summary>Detalhes da execução</summary>
                {resposta.interpretacao && (
                    <p>Intenção · {resposta.interpretacao.intencao.replaceAll('_', ' ')}
                        {' · '}{resposta.interpretacao.natureza}</p>
                )}
                {resposta.completude === 'completa' && <p>Consulta completa</p>}
                <p>
                    {rotas[resposta.rota]} · {resposta.chamadas_llm}{' '}
                    {resposta.chamadas_llm === 1 ? 'chamada' : 'chamadas'} ao modelo ·{' '}
                    {numero.format(resposta.duracao_ms)} ms
                </p>
            </details>
        </Painel>
    );
}
