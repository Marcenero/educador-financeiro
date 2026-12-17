import { useId } from 'react';
import {
    Bar,
    CartesianGrid,
    ComposedChart,
    Line,
    ReferenceLine,
    ResponsiveContainer,
    Tooltip,
    XAxis,
    YAxis,
} from 'recharts';
import { moeda } from '@/components/dados';
import type { MesFinanceiro } from '@/types/financas';

const eixo = new Intl.NumberFormat('pt-BR', { notation: 'compact', maximumFractionDigits: 1 });

export default function Evolucao({ meses }: { meses: MesFinanceiro[] }) {
    const hachura = `saidas-${useId().replace(/[^a-zA-Z0-9-]/g, '')}`;
    return (
        <>
            <div className="finance-chart" aria-hidden="true">
                <ResponsiveContainer width="100%" height="100%" minWidth={0}>
                    <ComposedChart
                        data={meses}
                        accessibilityLayer={false}
                        margin={{ right: 12, top: 12, left: 3 }}
                    >
                        <defs>
                            <pattern
                                id={hachura}
                                width="6"
                                height="6"
                                patternUnits="userSpaceOnUse"
                            >
                                <rect width="6" height="6" fill="var(--chart-exit)" />
                                <path
                                    d="M-1,1 l2,-2 M0,6 l6,-6 M5,7 l2,-2"
                                    stroke="var(--surface)"
                                    strokeWidth="1.5"
                                />
                            </pattern>
                        </defs>
                        <CartesianGrid stroke="var(--border)" vertical={false} />
                        <XAxis
                            dataKey="mes"
                            tick={{ fill: 'var(--muted)', fontSize: 12 }}
                            minTickGap={18}
                            tickFormatter={(mes: string) => `${mes.slice(5)}/${mes.slice(2, 4)}`}
                        />
                        <YAxis
                            width={58}
                            tick={{ fill: 'var(--muted)', fontSize: 12 }}
                            tickFormatter={(valor: number) => eixo.format(valor)}
                        />
                        <ReferenceLine y={0} stroke="var(--control)" />
                        <Tooltip
                            formatter={(valor) =>
                                typeof valor === 'number' ? moeda.format(valor) : valor
                            }
                            contentStyle={{
                                background: 'var(--surface)',
                                color: 'var(--text)',
                                borderColor: 'var(--control)',
                            }}
                            labelStyle={{ color: 'var(--text)' }}
                            itemStyle={{ color: 'var(--text)' }}
                            cursor={{ fill: 'var(--raised)' }}
                        />
                        <Bar
                            name="Receitas"
                            dataKey="entradas"
                            fill="var(--chart-entry)"
                            isAnimationActive={false}
                        />
                        <Bar
                            name="Despesas"
                            dataKey="saidas"
                            fill={`url(#${hachura})`}
                            isAnimationActive={false}
                        />
                        <Line
                            name="Saldo mensal"
                            dataKey="saldo"
                            stroke="var(--action)"
                            strokeDasharray="5 3"
                            strokeWidth={2}
                            dot={{ r: 3 }}
                            isAnimationActive={false}
                        />
                    </ComposedChart>
                </ResponsiveContainer>
            </div>
            <ul className="chart-legend" aria-label="Legenda">
                <li>
                    <i className="legend-entry" aria-hidden="true" />
                    Receitas
                </li>
                <li>
                    <i className="legend-exit" aria-hidden="true" />
                    Despesas
                </li>
                <li>
                    <i className="legend-balance" aria-hidden="true" />
                    Saldo mensal
                </li>
            </ul>
        </>
    );
}
