import { useRef, useState } from 'react';
import { Botao } from '@/components/interface';
import { moeda, numero, TabelaDados } from '@/components/dados';
import { revisarPrevia } from '@/clients/pessoal';
import type { PreviaImportacao } from '@/types/financas';

const origens = {
    arquivo: 'Arquivo', regra: 'Regra', similaridade: 'Similaridade',
    abstencao: 'Sem sugestão', manual: 'Revisão manual',
};

type Linha = PreviaImportacao['amostra'][number];

export function Revisao({ previa, atualizar, ocupada, executar }: {
    previa: PreviaImportacao;
    atualizar: (valor: PreviaImportacao) => void;
    ocupada: boolean;
    executar: (acao: string, tarefa: () => Promise<void>) => Promise<void>;
}) {
    const dialogo = useRef<HTMLDialogElement>(null);
    const [edicao, setEdicao] = useState<Linha>();
    const [categoria, setCategoria] = useState('');
    const [aviso, setAviso] = useState('');
    const { pagina, paginas, somente_pendentes: filtro, pendentes } = previa;

    function consultar(destino: number, filtrar = filtro, linha?: number) {
        setAviso('');
        void executar(linha ? 'Salvando categoria…' : 'Carregando prévia…', async () => {
            const nova = await revisarPrevia(previa.id, destino, filtrar,
                linha ? { linha, categoria: categoria.trim() } : undefined);
            atualizar(nova);
            if (linha) setAviso(`Categoria salva na movimentação ${linha}.`);
        });
    }

    return (
        <>
            <p>Ao importar, você aceita as sugestões. Itens sem sugestão ficam como “Sem categoria”.
                Transferências e ajustes continuam nos totais conforme o tipo informado.</p>
            <div className="actions mt-3">
                <Botao disabled={ocupada || (!pendentes && !filtro)} aria-pressed={filtro}
                    onClick={() => consultar(1, !filtro)}>
                    {filtro ? 'Mostrar todas' : 'Somente para revisão'}
                </Botao>
                <span role="status" aria-atomic="true">{aviso} Pendentes de revisão · {pendentes}
                    {' · '}Página {pagina} de {paginas}</span>
            </div>
            {previa.amostra.length ? (
                <TabelaDados titulo="Categorias da prévia"
                    colunas={['Movimentação', 'Tipo e valor', 'Categoria', 'Origem', 'Revisão']}
                    linhas={previa.amostra.map((item) => [
                        <span key="descricao">{item.descricao}<br />{item.data.split('-').reverse().join('/')}</span>,
                        <span key="valor">{item.tipo === 'entrada' ? 'Receita' : 'Despesa'}<br />{moeda.format(item.valor)}</span>,
                        item.categoria,
                        <span key="origem">{origens[item.origem]}{item.score !== null && ` · ${numero.format(item.score)}/100`}
                            <br />{item.motivo}</span>,
                        <Botao key="editar" disabled={ocupada} aria-label={`Revisar categoria da movimentação ${item.linha}`}
                            onClick={() => {
                                setEdicao(item);
                                setCategoria(item.categoria);
                                dialogo.current?.showModal();
                            }}>{item.revisao ? 'Revisar' : 'Editar'}</Botao>,
                    ])} />
            ) : <p>Nenhuma categoria pendente.</p>}
            {paginas > 1 && <div className="actions">
                <Botao disabled={ocupada || pagina === 1} onClick={() => consultar(pagina - 1)}>Anterior</Botao>
                <Botao disabled={ocupada || pagina === paginas} onClick={() => consultar(pagina + 1)}>Próxima</Botao>
            </div>}
            <p className="muted">O índice de similaridade compara grafias de 0 a 100. Ele não indica a probabilidade de acerto.</p>
            <dialog className="card category-dialog" ref={dialogo} aria-labelledby="titulo-categoria">
                <h2 id="titulo-categoria">Revisar categoria</h2>
                <p>{edicao?.descricao} · {edicao && moeda.format(edicao.valor)}</p>
                <form onSubmit={(e) => {
                    e.preventDefault();
                    if (!edicao || !categoria.trim()) return;
                    dialogo.current?.close();
                    consultar(pagina, filtro, edicao.linha);
                }}>
                    <label className="stack-field">Categoria da movimentação
                        <input list="categorias" required maxLength={80} autoComplete="off"
                            value={categoria} onChange={(e) => setCategoria(e.target.value)} />
                    </label>
                    <datalist id="categorias">{previa.categorias.map(c => <option key={c} value={c} />)}</datalist>
                    <div className="actions mt-3">
                        <Botao onClick={() => dialogo.current?.close()}>Cancelar</Botao>
                        <Botao type="submit" primario disabled={!categoria.trim()}>Salvar categoria</Botao>
                    </div>
                </form>
            </dialog>
        </>
    );
}
