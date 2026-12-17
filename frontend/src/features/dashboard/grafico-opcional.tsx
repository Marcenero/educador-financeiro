'use client';

import dynamic from 'next/dynamic';
import { Component } from 'react';
import type { MesFinanceiro } from '@/types/financas';

const Evolucao = dynamic(() => import('./evolucao'), {
    ssr: false,
    loading: () => <p>Preparando gráfico…</p>,
});

export class GraficoOpcional extends Component<{ meses: MesFinanceiro[] }, { falhou: boolean }> {
    state = { falhou: false };

    static getDerivedStateFromError() {
        return { falhou: true };
    }

    render() {
        return this.state.falhou ? (
            <p>Gráfico indisponível. Os valores seguem disponíveis na tabela.</p>
        ) : (
            <Evolucao meses={this.props.meses} />
        );
    }
}
