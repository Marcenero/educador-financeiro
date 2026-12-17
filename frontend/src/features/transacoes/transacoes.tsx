import { useCallback, useState, type FormEvent } from 'react';
import { moeda, TabelaDados } from '@/components/dados';
import { Aviso, Botao, Painel } from '@/components/interface';
import { lerMovimentacoes } from '@/clients/pessoal';
import { useLeituraLocal } from '@/hooks/use-leitura-local';
import type { FiltroMovimentacoes, FonteFinanceira } from '@/types/financas';

const inicial: FiltroMovimentacoes = {
    inicio: '',
    fim: '',
    categoria: '',
    descricao: '',
    tipo: '',
    ordem: 'data',
    direcao: 'desc',
    pagina: 1,
};
const ordenaveis = ['data', 'descricao', 'categoria', null, 'valor', null] as const;

export function Transacoes({ fonte }: { fonte: FonteFinanceira }) {
    const [rascunho, setRascunho] = useState(inicial);
    const [filtro, setFiltro] = useState(inicial);
    const [invalido, setInvalido] = useState(false);
    const ler = useCallback(
        (signal: AbortSignal) => lerMovimentacoes(fonte, filtro, signal),
        [fonte, filtro],
    );
    const consulta = useLeituraLocal(JSON.stringify([fonte, filtro]), ler);
    const dados = consulta.dados;
    const categorias = new Set([...(dados?.categorias ?? []), rascunho.categoria].filter(Boolean));
    const paginas = dados ? Math.max(1, Math.ceil(dados.total / dados.tamanho)) : 1;

    function filtrar(evento: FormEvent) {
        evento.preventDefault();
        const falha = !!rascunho.inicio && !!rascunho.fim && rascunho.inicio > rascunho.fim;
        setInvalido(falha);
        if (!falha)
            setFiltro({ ...rascunho, pagina: 1, ordem: filtro.ordem, direcao: filtro.direcao });
    }

    return (
        <div className="grid gap-4">
            <Painel>
                <h2>Filtrar movimentações</h2>
                <form onSubmit={filtrar} className="filter-form">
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
                            aria-invalid={invalido}
                            aria-describedby={invalido ? 'erro-periodo' : undefined}
                            onChange={(e) => {
                                setInvalido(false);
                                setRascunho({ ...rascunho, fim: e.target.value });
                            }}
                        />
                    </label>
                    <label>
                        Categoria
                        <select
                            value={rascunho.categoria}
                            onChange={(e) =>
                                setRascunho({ ...rascunho, categoria: e.target.value })
                            }
                        >
                            <option value="">Todas</option>
                            {[...categorias].map((categoria) => (
                                <option key={categoria}>{categoria}</option>
                            ))}
                        </select>
                    </label>
                    <label>
                        Tipo
                        <select
                            value={rascunho.tipo}
                            onChange={(e) =>
                                setRascunho({
                                    ...rascunho,
                                    tipo: e.target.value as FiltroMovimentacoes['tipo'],
                                })
                            }
                        >
                            <option value="">Todos</option>
                            <option value="entrada">Receita</option>
                            <option value="saida">Despesa</option>
                        </select>
                    </label>
                    <label>
                        Buscar por descrição
                        <input
                            type="search"
                            maxLength={120}
                            value={rascunho.descricao}
                            onChange={(e) =>
                                setRascunho({ ...rascunho, descricao: e.target.value })
                            }
                        />
                    </label>
                    <Botao primario type="submit">
                        Aplicar filtros
                    </Botao>
                    <Botao
                        onClick={() => {
                            setRascunho(inicial);
                            setFiltro(inicial);
                            setInvalido(false);
                        }}
                    >
                        Limpar filtros
                    </Botao>
                </form>
                {invalido && (
                    <p id="erro-periodo" role="alert" className="field-error">
                        A data final deve ser igual ou posterior à inicial.
                    </p>
                )}
            </Painel>
            <div role="status" aria-atomic="true">
                {consulta.carregando && <p>Carregando movimentações…</p>}
                {consulta.erro && (
                    <Aviso tipo="danger">
                        <p>{consulta.erro}</p>
                        <Botao onClick={consulta.tentarNovamente}>Tentar novamente</Botao>
                    </Aviso>
                )}
                {dados && (
                    <p>
                        {dados.total}{' '}
                        {dados.total === 1
                            ? 'movimentação encontrada'
                            : 'movimentações encontradas'}
                        .
                    </p>
                )}
            </div>
            {dados &&
                (dados.total ? (
                    <Painel>
                        <h2>Resultados</h2>
                        <dl className="transaction-totals">
                            <div>
                                <dt>Receitas</dt>
                                <dd>{moeda.format(dados.receitas)}</dd>
                            </div>
                            <div>
                                <dt>Despesas</dt>
                                <dd>{moeda.format(dados.despesas)}</dd>
                            </div>
                            <div>
                                <dt>Saldo</dt>
                                <dd>{moeda.format(dados.saldo)}</dd>
                            </div>
                        </dl>
                        <TabelaDados
                            titulo="Movimentações no recorte"
                            colunas={[
                                'Data',
                                'Descrição',
                                'Categoria',
                                'Tipo',
                                'Valor',
                                'Verificação',
                            ]}
                            numericas={[4]}
                            ordenar={{
                                ativa: ordenaveis.indexOf(filtro.ordem),
                                direcao: filtro.direcao,
                                colunas: [0, 1, 2, 4],
                                selecionar: (indice) => {
                                    const ordem = ordenaveis[indice];
                                    if (ordem)
                                        setFiltro({
                                            ...filtro,
                                            ordem,
                                            pagina: 1,
                                            direcao:
                                                ordem === filtro.ordem && filtro.direcao === 'asc'
                                                    ? 'desc'
                                                    : 'asc',
                                        });
                                },
                            }}
                            linhas={dados.itens.map((item) => [
                                item.data.split('-').reverse().join('/'),
                                item.descricao,
                                item.categoria,
                                item.tipo === 'entrada' ? 'Receita' : 'Despesa',
                                moeda.format(item.tipo === 'saida' ? -item.valor : item.valor),
                                item.possivel_duplicidade ? 'Possível duplicidade' : '—',
                            ])}
                        />
                        <div className="actions mt-3" aria-label="Paginação">
                            <Botao
                                disabled={dados.pagina === 1}
                                onClick={() => setFiltro({ ...filtro, pagina: dados.pagina - 1 })}
                            >
                                Página anterior
                            </Botao>
                            <span>
                                Página {dados.pagina} de {paginas}
                            </span>
                            <Botao
                                disabled={dados.pagina >= paginas}
                                onClick={() => setFiltro({ ...filtro, pagina: dados.pagina + 1 })}
                            >
                                Próxima página
                            </Botao>
                        </div>
                        <p className="muted mt-3">
                            A verificação compara data, tipo, valor e descrição. A edição de
                            lançamentos depende da etapa de armazenamento seguro.
                        </p>
                    </Painel>
                ) : (
                    <Aviso>
                        <p>Nenhuma movimentação para esses filtros.</p>
                    </Aviso>
                ))}
        </div>
    );
}
