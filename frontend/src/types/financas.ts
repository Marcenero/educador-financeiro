export type ModoDados = 'visitante' | 'demonstracao' | 'pessoal';
export type FonteFinanceira = { modo: 'demonstracao' | 'pessoal'; id: string };

export interface PerfilSintetico {
    cliente_id: string;
    nome: string;
}

export interface Periodo {
    inicio: string;
    fim: string;
}

export interface ResumoFinanceiro {
    periodo_inicial: string | null;
    periodo_final: string | null;
    entradas: number;
    saidas: number;
    saldo: number;
    taxa_poupanca_percentual: number | null;
    quantidade_transacoes: number;
}

export interface MesFinanceiro {
    mes: string;
    entradas: number;
    saidas: number;
    saldo: number;
}

export interface GastoRecorrente {
    descricao: string;
    categoria: string;
    valor_total: number;
    valor_medio: number;
    ocorrencias: number;
}

export interface PainelFinanceiro {
    resumo: ResumoFinanceiro;
    evolucao: MesFinanceiro[];
    categorias: Record<string, number>;
    recorrentes: GastoRecorrente[];
    essenciais: {
        despesas_totais: number;
        despesas_essenciais: number;
        percentual_essenciais: number | null;
    };
}

export interface CategoriaFinanceira {
    categoria_consultada: string;
    categoria_encontrada: boolean;
    valor_total: number;
    quantidade_transacoes: number;
}

export interface Compromissos {
    metas: {
        meta_id: string;
        nome: string;
        valor_atual: number;
        valor_alvo: number;
        percentual_concluido: number;
        prazo: string;
    }[];
    dividas: {
        quantidade_dividas_ativas: number;
        saldo_devedor_total: number;
        parcelas_mensais_total: number;
        comprometimento_renda_percentual: number | null;
    };
}

export interface Artigo {
    id: string;
    versao: number;
    revisao: string;
    titulo: string;
    texto: string;
    fonte: string;
}

export interface EscopoConversa {
    modo: Exclude<ModoDados, 'pessoal'>;
    cliente_id: string | null;
    modelo: string | null;
    agente_experimental: boolean;
}

export interface RespostaFluxo {
    interpretacao?: {
        intencao: string;
        natureza: 'simples' | 'composta' | 'incompleta' | 'contextual';
        validacao: 'valida' | 'pendente' | 'bloqueada';
        esclarecimento: string | null;
        subconsultas: string[];
    } | null;
    completude?: 'completa' | 'incompleta' | 'nao_aplicavel';
    fallback?: string | null;
    texto: string;
    rota:
        | 'direta'
        | 'conhecimento'
        | 'explicacao'
        | 'educacao_llm'
        | 'agente'
        | 'plano'
        | 'esclarecimento'
        | 'bloqueada';
    status: 'sucesso' | 'esclarecimento' | 'bloqueado' | 'erro';
    dados: Record<string, unknown>;
    fontes: string[];
    chamadas_llm: number;
    duracao_ms: number;
    ferramentas: { nome: string; sucesso: boolean; dados: Record<string, unknown> | null }[];
}

export interface PedidoTurno {
    id: string;
    pergunta: string;
    revisao?: string | null;
}
export interface Planejamento {
    estado: 'aguardando' | 'concluido' | 'parcial' | 'cancelado' | 'recusado' | 'falhou';
    revisao: string | null;
    turnos: number;
    origem: 'deterministica' | 'modelo' | 'fallback';
    realizadas: number[];
    pendencias: string[];
    objetivo: {
        tipo: 'aberto' | 'simulacao' | 'comparacao' | 'consultas';
        valor_meta: number | null;
        valor_atual: number | null;
        aporte: number | null;
        meses: number | null;
        primeiro: string | null;
        segundo: string | null;
        criterio: string | null;
        experimental: boolean;
        restricoes: { prioridade: string | null; limite_mensal: number | null };
    };
    plano: {
        etapas: {
            id: number;
            ferramenta: string;
            depende: number[];
            argumentos: { inicio: string | null; fim: string | null };
        }[];
    } | null;
}
export interface Turno extends PedidoTurno {
    planejamento?: Planejamento | null;
    consulta: string | null;
    resposta: RespostaFluxo;
    aviso: string | null;
}
export interface ResumoConversa {
    id: string;
    titulo: string;
}
export interface Conversa extends ResumoConversa {
    escopo: EscopoConversa;
    turnos: Turno[];
}

export interface FiltroMovimentacoes extends Periodo {
    categoria: string;
    descricao: string;
    tipo: '' | 'entrada' | 'saida';
    ordem: 'data' | 'descricao' | 'categoria' | 'valor';
    direcao: 'asc' | 'desc';
    pagina: number;
}

export interface PaginaMovimentacoes {
    itens: {
        linha: number;
        data: string;
        descricao: string;
        categoria: string;
        tipo: 'entrada' | 'saida';
        valor: number;
        possivel_duplicidade: boolean;
    }[];
    categorias: string[];
    total: number;
    pagina: number;
    tamanho: number;
    receitas: number;
    despesas: number;
    saldo: number;
}

export interface EstadoImportacao {
    dataset_id: string | null;
    rascunho_id: string | null;
    movimentacoes: number;
    segundos_restantes: number;
}

export interface ArquivoLido {
    id: string;
    colunas: string[];
    amostra: string[][];
    campos: Record<string, string>;
    obrigatorios: string[];
    sugeridas: Record<string, string>;
    previa: PreviaImportacao | null;
    movimentacoes: number;
}

export interface PreviaImportacao {
    id: string;
    pendentes: number;
    pagina: number;
    paginas: number;
    somente_pendentes: boolean;
    categorias: string[];
    movimentacoes: number;
    possiveis_duplicatas: number;
    amostra: {
        linha: number;
        origem: 'arquivo' | 'regra' | 'similaridade' | 'abstencao' | 'manual';
        revisao: boolean;
        motivo: string;
        score: number | null;
        data: string;
        descricao: string;
        categoria: string;
        tipo: 'entrada' | 'saida';
        valor: number;
    }[];
}
