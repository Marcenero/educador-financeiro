import {
    BookOpenIcon,
    ChatCircleIcon,
    ChartPieSliceIcon,
    CpuIcon,
    GearIcon,
    HouseIcon,
    ListChecksIcon,
    PiggyBankIcon,
    ReceiptIcon,
    TargetIcon,
    FolderOpenIcon,
    WalletIcon,
} from '@phosphor-icons/react';
import type { ReactNode } from 'react';

export const titulosTela = {
    inicio: 'Visão geral',
    assistente: 'Assistente',
    importacao: 'Meus dados',
    transacoes: 'Transações',
    orcamento: 'Orçamento',
    metas: 'Metas',
    dividas: 'Dívidas',
    simuladores: 'Simuladores',
    educacao: 'Base educativa',
    configuracoes: 'Configurações',
} as const;
export type Tela = keyof typeof titulosTela;

const planejamento = [
    ['orcamento', ChartPieSliceIcon],
    ['metas', TargetIcon],
    ['dividas', WalletIcon],
    ['simuladores', PiggyBankIcon],
    ['educacao', BookOpenIcon],
] as const;

export function Estrutura({
    tela,
    navegar,
    configurando,
    controles,
    children,
}: {
    tela: Tela;
    navegar: (tela: Tela) => void;
    configurando: boolean;
    controles?: ReactNode;
    children: ReactNode;
}) {
    return (
        <div className="layout">
            <a
                className="skip button"
                href="#conteudo"
                onClick={(event) => {
                    const conteudo = document.getElementById('conteudo');
                    if (conteudo) {
                        event.preventDefault();
                        conteudo.focus();
                    }
                }}
            >
                Ir para o conteúdo
            </a>
            <aside className="sidebar">
                <div className="brand">
                    <span className="brand-mark" aria-hidden="true">
                        F
                    </span>
                    FinGuia
                </div>
                {!configurando && (
                    <>
                        <details className="mobile-nav">
                            <summary>Navegação</summary>
                            <Navegacao tela={tela} navegar={navegar} />
                        </details>
                        <div className="desktop-nav">
                            <Navegacao tela={tela} navegar={navegar} />
                        </div>
                        <p className="sidebar-note">
                            <CpuIcon aria-hidden="true" /> Aplicativo local
                        </p>
                    </>
                )}
            </aside>
            <div className="min-w-0">
                <header className="toolbar">
                    {configurando ? (
                        <span>
                            Modo de dados <strong>Visitante</strong>
                        </span>
                    ) : (
                        controles
                    )}
                </header>
                <main id="conteudo" tabIndex={-1}>
                    {children}
                </main>
            </div>
        </div>
    );
}

function Navegacao({ tela, navegar }: { tela: Tela; navegar: (tela: Tela) => void }) {
    return (
        <nav aria-label="Principal">
            <a
                href="#inicio"
                aria-current={tela === 'inicio' ? 'page' : undefined}
                onClick={() => navegar('inicio')}
            >
                <HouseIcon aria-hidden="true" /> Visão geral
            </a>
            <a
                href="#assistente"
                aria-current={tela === 'assistente' ? 'page' : undefined}
                onClick={() => navegar('assistente')}
            >
                <ChatCircleIcon aria-hidden="true" /> Assistente
            </a>
            <a
                href="#transacoes"
                aria-current={tela === 'transacoes' ? 'page' : undefined}
                onClick={() => navegar('transacoes')}
            >
                <ReceiptIcon aria-hidden="true" /> Transações
            </a>
            <a
                href="#importacao"
                aria-current={tela === 'importacao' ? 'page' : undefined}
                onClick={() => navegar('importacao')}
            >
                <FolderOpenIcon aria-hidden="true" /> Meus dados
            </a>
            <details open={planejamento.some(([id]) => id === tela) || undefined}>
                <summary>
                    <ListChecksIcon aria-hidden="true" /> Planejamento
                </summary>
                {planejamento.map(([id, Icone]) => (
                    <a
                        key={id}
                        href={`#${id}`}
                        aria-current={tela === id ? 'page' : undefined}
                        onClick={() => navegar(id)}
                    >
                        <Icone aria-hidden="true" />
                        {titulosTela[id]}
                    </a>
                ))}
            </details>
            <a
                href="#configuracoes"
                aria-current={tela === 'configuracoes' ? 'page' : undefined}
                onClick={() => navegar('configuracoes')}
            >
                <GearIcon aria-hidden="true" /> Configurações
            </a>
        </nav>
    );
}
