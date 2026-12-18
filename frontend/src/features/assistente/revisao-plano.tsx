import { moeda } from '@/components/dados';
import { Botao } from '@/components/interface';
import type { Planejamento } from '@/types/financas';

const nomes: Record<string, string> = {
    orcamento: 'Orçamento', metas: 'Metas', dividas: 'Dívidas', 'divida-taxa': 'Dívida com maior taxa',
    receitas: 'Receitas', despesas: 'Despesas', saldo: 'Saldo', simulacao: 'Simulação sem rentabilidade',
    comparacao: 'Comparação', recorrentes: 'Recorrentes', categorias: 'Categorias',
};

export function RevisaoPlano({ progresso, ativo, ocupado, enviar, preencher }: {
    progresso: Planejamento;
    ativo: boolean;
    ocupado: boolean;
    enviar: (mensagem: string) => void;
    preencher: (mensagem: string) => void;
}) {
    const { objetivo: o, plano, realizadas, pendencias, estado } = progresso;
    const revisando = ativo && estado === 'aguardando';
    const detalhes = [
        o.valor_meta != null && 'Meta de ' + moeda.format(o.valor_meta),
        o.valor_atual != null && 'Guardado ' + moeda.format(o.valor_atual),
        o.aporte != null && 'Aporte mensal de ' + moeda.format(o.aporte),
        o.meses && o.meses + ' meses',
        o.criterio && nomes[o.criterio], o.primeiro, o.segundo,
        o.restricoes.prioridade && 'Prioridade para ' + nomes[o.restricoes.prioridade],
        o.restricoes.limite_mensal && 'Limite mensal de ' + moeda.format(o.restricoes.limite_mensal),
    ].filter(Boolean);
    return (
        <section className="grid gap-2" aria-label="Revisão do plano">
            <h4>Plano · Turno {progresso.turnos}</h4>
            {detalhes.length > 0 && <p>{detalhes.join(' · ')}</p>}
            {plano && (
                <>
                    <p>{realizadas.length} de {plano.etapas.length} consultas concluídas</p>
                    <ol>
                        {plano.etapas.map((e) => (
                            <li key={e.id}>
                                {e.id}. {nomes[e.ferramenta] ?? e.ferramenta}
                                {e.argumentos.inicio && ` · ${e.argumentos.inicio} a ${e.argumentos.fim}`}
                                {e.depende.length > 0 && ' · Após a etapa ' + e.depende.join(', ')}
                                {realizadas.includes(e.id) && ' · Concluída'}
                            </li>
                        ))}
                    </ol>
                </>
            )}
            {progresso.origem === 'fallback' && <p>Usamos a ordem local após falha do plano experimental.</p>}
            {progresso.origem === 'modelo' && <p>Ordem proposta pelo modelo local e validada pelo FinGuia.</p>}
            {revisando && (
                <>
                    <p>Para mudar de objetivo, envie /plano seguido do novo pedido.</p>
                    {o.tipo === 'simulacao' && <p>Você pode enviar “corrigir meta 1500”, “guardado 200” ou “limite 300”.</p>}
                    {o.tipo === 'comparacao' && <p>Para corrigir, envie “primeiro janeiro de 2026” ou “segundo fevereiro de 2026”.</p>}
                    <div className="actions">
                        {pendencias[0] === 'confirmacao' &&
                            <Botao disabled={ocupado} onClick={() => enviar('confirmar')}>Confirmar plano</Botao>}
                        {plano && plano.etapas.length > 1 &&
                            <Botao disabled={ocupado} onClick={() => preencher('prioridade ')}>Definir prioridade</Botao>}
                        <Botao disabled={ocupado} onClick={() => enviar('reiniciar')}>Reiniciar plano</Botao>
                        <Botao disabled={ocupado} onClick={() => enviar('cancelar')}>Cancelar plano</Botao>
                    </div>
                </>
            )}
        </section>
    );
}
