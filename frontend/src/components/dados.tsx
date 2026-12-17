import type { ReactNode } from 'react';

export const moeda = new Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'BRL' });
export const numero = new Intl.NumberFormat('pt-BR', { maximumFractionDigits: 2 });
export const percentual = (valor: number | null) =>
    valor === null ? 'Sem base' : `${numero.format(valor)}%`;

export function TabelaDados({
    titulo,
    colunas,
    linhas,
    numericas = [],
    ordenar,
}: {
    titulo: string;
    colunas: string[];
    linhas: ReactNode[][];
    numericas?: number[];
    ordenar?: {
        ativa: number;
        direcao: 'asc' | 'desc';
        colunas: number[];
        selecionar: (indice: number) => void;
    };
}) {
    return (
        <div className="data-scroll" tabIndex={0} role="region" aria-label={titulo}>
            <table className="data-table">
                <caption>{titulo}</caption>
                <thead>
                    <tr>
                        {colunas.map((nome, indice) => (
                            <th
                                key={nome}
                                scope="col"
                                className={numericas.includes(indice) ? 'number' : undefined}
                                aria-sort={
                                    ordenar?.ativa === indice
                                        ? ordenar.direcao === 'asc'
                                            ? 'ascending'
                                            : 'descending'
                                        : undefined
                                }
                            >
                                {ordenar?.colunas.includes(indice) ? (
                                    <button
                                        type="button"
                                        className="sort-button"
                                        onClick={() => ordenar.selecionar(indice)}
                                    >
                                        {nome}{' '}
                                        <span aria-hidden="true">
                                            {ordenar.ativa === indice
                                                ? ordenar.direcao === 'asc'
                                                    ? '↑'
                                                    : '↓'
                                                : '↕'}
                                        </span>
                                    </button>
                                ) : (
                                    nome
                                )}
                            </th>
                        ))}
                    </tr>
                </thead>
                <tbody>
                    {linhas.map((linha, i) => (
                        <tr key={i}>
                            {linha.map((celula, j) => (
                                <td
                                    key={j}
                                    className={numericas.includes(j) ? 'number' : undefined}
                                >
                                    {celula}
                                </td>
                            ))}
                        </tr>
                    ))}
                </tbody>
            </table>
        </div>
    );
}
