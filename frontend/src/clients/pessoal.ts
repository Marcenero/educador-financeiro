import { carregarPainel, consultarCategoria, consultar, ErroApiLocal } from './financas';
import type {
    ArquivoLido,
    CategoriaFinanceira,
    EstadoImportacao,
    FiltroMovimentacoes,
    FonteFinanceira,
    PaginaMovimentacoes,
    PainelFinanceiro,
    PedidoTurno,
    Periodo,
    PreviaImportacao,
    Turno,
} from '@/types/financas';

const rota = 'pessoal';
export const estadoVazio: EstadoImportacao = {
    dataset_id: null,
    rascunho_id: null,
    movimentacoes: 0,
    segundos_restantes: 0,
};

export async function consultarEstadoPessoal(signal?: AbortSignal) {
    try {
        return await consultar<EstadoImportacao>(`${rota}/estado`, { signal });
    } catch (erro) {
        if (erro instanceof ErroApiLocal && erro.status === 401) return estadoVazio;
        throw erro;
    }
}

export function enviarArquivo(dados: File) {
    const sufixo = dados.name.split('.').at(-1)?.toLowerCase();
    if (sufixo !== 'csv' && sufixo !== 'xlsx') throw new Error('Selecione um arquivo CSV ou XLSX.');
    if (!dados.size || dados.size > 5 * 1024 * 1024)
        throw new Error('O arquivo deve ter conteúdo e no máximo 5 MiB.');
    return consultar<ArquivoLido>(`${rota}/arquivo`, {
        method: 'POST',
        arquivo: { dados, formato: sufixo },
    });
}

export const carregarRascunho = (signal?: AbortSignal) =>
    consultar<ArquivoLido>(`${rota}/rascunho`, { signal });
export const descartarRascunho = () => consultar<void>(`${rota}/rascunho`, { method: 'DELETE' });
export const removerDados = () => consultar<void>(`${rota}/dados`, { method: 'DELETE' });

export const validarArquivo = (id: string, colunas: Record<string, string>) =>
    consultar<PreviaImportacao>(`${rota}/previa`, {
        method: 'POST',
        body: { rascunho_id: id, colunas },
    });
export function revisarPrevia(
    previa_id: string,
    pagina: number,
    somente_pendentes: boolean,
    correcao?: { linha: number; categoria: string },
) {
    return consultar<PreviaImportacao>(`${rota}/revisao`, {
        method: 'POST',
        body: { previa_id, pagina, somente_pendentes, correcao },
    });
}

export const confirmarPrevia = (id: string) =>
    consultar<EstadoImportacao>(`${rota}/confirmacao`, { method: 'POST', body: { previa_id: id } });

function recorte(periodo: Periodo) {
    return { inicio: periodo.inicio || null, fim: periodo.fim || null };
}

export const lerPainel = (fonte: FonteFinanceira, periodo: Periodo, signal?: AbortSignal) =>
    fonte.modo === 'pessoal'
        ? consultar<PainelFinanceiro>(`${rota}/painel`, {
              method: 'POST',
              body: { dataset_id: fonte.id, ...recorte(periodo) },
              signal,
          })
        : carregarPainel(fonte.id, periodo, signal);

export const lerCategoria = (
    fonte: FonteFinanceira,
    categoria: string,
    periodo: Periodo,
    signal?: AbortSignal,
) =>
    fonte.modo === 'pessoal'
        ? consultar<CategoriaFinanceira>(`${rota}/categoria`, {
              method: 'POST',
              body: { dataset_id: fonte.id, categoria, ...recorte(periodo) },
              signal,
          })
        : consultarCategoria(fonte.id, categoria, periodo, signal);

export const lerMovimentacoes = (
    fonte: FonteFinanceira,
    filtro: FiltroMovimentacoes,
    signal?: AbortSignal,
) =>
    consultar<PaginaMovimentacoes>(
        fonte.modo === 'pessoal'
            ? `${rota}/transacoes`
            : `clientes/${encodeURIComponent(fonte.id)}/transacoes`,
        {
            method: 'POST',
            signal,
            body: {
                ...filtro,
                ...recorte(filtro),
                ...(fonte.modo === 'pessoal' ? { dataset_id: fonte.id } : {}),
            },
        },
    );

export const lerConversaPessoal = (id: string, signal?: AbortSignal) =>
    consultar<Turno[]>(`${rota}/conversa?dataset_id=${encodeURIComponent(id)}`, { signal });
export const apagarConversaPessoal = (id: string) =>
    consultar<void>(`${rota}/conversa?dataset_id=${encodeURIComponent(id)}`, { method: 'DELETE' });
export const enviarTurnoPessoal = (id: string, turno: PedidoTurno) =>
    consultar<Turno>(`${rota}/conversa`, { method: 'POST', body: { dataset_id: id, ...turno } });
