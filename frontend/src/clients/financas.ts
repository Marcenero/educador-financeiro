import type {
    Artigo,
    CategoriaFinanceira,
    Compromissos,
    Conversa,
    EscopoConversa,
    PainelFinanceiro,
    PedidoTurno,
    PerfilSintetico,
    Periodo,
    ResumoConversa,
    Turno,
} from '@/types/financas';

export class ErroApiLocal extends Error {
    constructor(
        message: string,
        readonly status: number,
    ) {
        super(message);
    }
}

export async function consultar<T>(
    rota: string,
    {
        method = 'GET',
        body,
        signal,
        arquivo,
    }: {
        method?: 'GET' | 'POST' | 'DELETE';
        body?: unknown;
        signal?: AbortSignal;
        arquivo?: { dados: File; formato: 'csv' | 'xlsx' };
    } = {},
): Promise<T> {
    let resposta: Response;
    try {
        resposta = await fetch(`/api/local/${rota}`, {
            method,
            cache: 'no-store',
            signal,
            ...(arquivo
                ? {
                      body: arquivo.dados,
                      headers: {
                          'Content-Type': 'application/octet-stream',
                          'X-FinGuia-Formato': arquivo.formato,
                      },
                  }
                : body !== undefined
                  ? { body: JSON.stringify(body), headers: { 'Content-Type': 'application/json' } }
                  : {}),
        });
    } catch (erro) {
        if (signal?.aborted) throw erro;
        throw new ErroApiLocal('A conexão com o FinGuia local foi interrompida.', 0);
    }
    if (resposta.status === 204) return undefined as T;
    const dados = await resposta.json().catch(() => null);
    if (!resposta.ok || dados === null) {
        throw new ErroApiLocal(
            typeof dados?.detail === 'string'
                ? dados.detail
                : 'O serviço local não conseguiu concluir a consulta.',
            resposta.status,
        );
    }
    return dados;
}

export const listarPerfis = (signal?: AbortSignal) =>
    consultar<PerfilSintetico[]>('clientes', { signal });

function parametrosPeriodo(periodo: Periodo) {
    const busca = new URLSearchParams();
    if (periodo.inicio) busca.set('inicio', periodo.inicio);
    if (periodo.fim) busca.set('fim', periodo.fim);
    return busca;
}

export function carregarPainel(id: string, periodo: Periodo, signal?: AbortSignal) {
    const busca = parametrosPeriodo(periodo);
    return consultar<PainelFinanceiro>(`clientes/${encodeURIComponent(id)}/painel?${busca}`, {
        signal,
    });
}

export function consultarCategoria(
    id: string,
    categoria: string,
    periodo: Periodo,
    signal?: AbortSignal,
) {
    const busca = parametrosPeriodo(periodo);
    busca.set('categoria', categoria);
    return consultar<CategoriaFinanceira>(`clientes/${encodeURIComponent(id)}/categoria?${busca}`, {
        signal,
    });
}

export const carregarCompromissos = (id: string, signal?: AbortSignal) =>
    consultar<Compromissos>(`clientes/${encodeURIComponent(id)}/compromissos`, { signal });

export function listarConversas(escopo: EscopoConversa, signal?: AbortSignal) {
    const busca = new URLSearchParams({
        modo: escopo.modo,
        agente_experimental: String(escopo.agente_experimental),
    });
    if (escopo.cliente_id) busca.set('cliente_id', escopo.cliente_id);
    if (escopo.modelo) busca.set('modelo', escopo.modelo);
    return consultar<ResumoConversa[]>(`conversas?${busca}`, { signal });
}

export const lerConversa = (id: string, signal?: AbortSignal) =>
    consultar<Conversa>(`conversas/${encodeURIComponent(id)}`, { signal });
export const criarConversa = (escopo: EscopoConversa) =>
    consultar<Conversa>('conversas', { method: 'POST', body: escopo });
export const enviarTurno = (id: string, turno: PedidoTurno) =>
    consultar<Turno>(`conversas/${encodeURIComponent(id)}/turnos`, { method: 'POST', body: turno });
export const limparConversas = () => consultar<void>('conversas', { method: 'DELETE' });
export const consultarConceito = (pergunta: string, signal?: AbortSignal) =>
    consultar<Artigo[]>('conhecimento', { method: 'POST', body: { pergunta }, signal });
