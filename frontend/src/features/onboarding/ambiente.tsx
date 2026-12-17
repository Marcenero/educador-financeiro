import { Aviso } from '@/components/interface';
import type { Verificacao } from '@/hooks/use-ambiente';
import type { Ambiente, Recursos } from '@/types/ambiente';

export function StatusAmbiente({
    verificacao,
    modelo,
    mostrarHardware = false,
}: {
    verificacao: Verificacao;
    modelo?: string | null;
    mostrarHardware?: boolean;
}) {
    return (
        <div className="status-area" role="status" aria-live="polite">
            {verificacao.estado === 'inicial' && <p>Aguardando a verificação do ambiente.</p>}
            {verificacao.estado === 'carregando' && <p>Verificando o ambiente local…</p>}
            {verificacao.estado === 'erro' && (
                <Aviso tipo="danger">
                    <p>{verificacao.mensagem}</p>
                </Aviso>
            )}
            {verificacao.estado === 'pronto' && (
                <>
                    {mostrarHardware && verificacao.ambiente.recursos && (
                        <Hardware recursos={verificacao.ambiente.recursos} />
                    )}
                    <StatusOllama ambiente={verificacao.ambiente} />
                    {modelo && verificacao.ambiente.modelo_preferido_disponivel === false && (
                        <Aviso tipo="warning">
                            <p>
                                O modelo <strong>{modelo}</strong> está indisponível. Tente
                                novamente, escolha outro modelo ou continue sem modelo.
                            </p>
                        </Aviso>
                    )}
                    {modelo && verificacao.ambiente.modelo_preferido_disponivel === true && (
                        <Aviso tipo="positive">
                            <p>
                                Modelo <strong>{modelo}</strong> disponível.
                            </p>
                        </Aviso>
                    )}
                </>
            )}
        </div>
    );
}

function StatusOllama({ ambiente }: { ambiente: Ambiente }) {
    switch (ambiente.ollama) {
        case 'disponivel':
            return (
                <Aviso tipo="positive">
                    <p>
                        Ollama disponível. {ambiente.instalados.length}{' '}
                        {ambiente.instalados.length === 1
                            ? 'modelo local instalado'
                            : 'modelos locais instalados'}
                        .
                    </p>
                </Aviso>
            );
        case 'nao_detectado':
            return (
                <Aviso tipo="warning">
                    <p>
                        Ollama não detectado. Pode estar ausente ou fora dos locais verificados. Se
                        já estiver instalado, inicie o serviço e tente novamente. Você também pode
                        instalar o Ollama manualmente ou seguir sem modelo.
                    </p>
                </Aviso>
            );
        case 'indisponivel':
            return (
                <Aviso tipo="warning">
                    <p>
                        Instalação do Ollama detectada, mas o serviço está indisponível. Abra o
                        Ollama ou execute <code>ollama serve</code> e tente novamente.
                    </p>
                </Aviso>
            );
        case 'sem_modelos':
            return (
                <Aviso tipo="warning">
                    <p>
                        Ollama disponível, sem modelos locais instalados. Instale manualmente um
                        modelo pelo terminal com <code>ollama pull &lt;tag&gt;</code> e verifique
                        novamente.
                    </p>
                </Aviso>
            );
    }
}

const formato = new Intl.NumberFormat('pt-BR', { maximumFractionDigits: 1 });
export const emGB = (bytes: number) => `${formato.format(bytes / 1e9)} GB`;

function Hardware({ recursos }: { recursos: Recursos }) {
    return (
        <details className="my-3">
            <summary>Recursos detectados</summary>
            <dl className="facts">
                <div>
                    <dt>Processador</dt>
                    <dd>
                        {recursos.cpu} · {recursos.cpus_logicas} CPUs lógicas
                    </dd>
                </div>
                <div>
                    <dt>RAM disponível</dt>
                    <dd>{emGB(recursos.ram_disponivel)}</dd>
                </div>
                <div>
                    <dt>Disco livre</dt>
                    <dd>
                        {recursos.disco_livre === null
                            ? 'Não identificado'
                            : emGB(recursos.disco_livre)}
                    </dd>
                </div>
                <div>
                    <dt>GPU</dt>
                    <dd>
                        {recursos.gpus
                            .map((gpu) =>
                                gpu.vram_livre === null
                                    ? gpu.nome
                                    : `${gpu.nome} (${emGB(gpu.vram_livre)} de VRAM livre)`,
                            )
                            .join(', ') || 'Não identificada'}
                    </dd>
                </div>
            </dl>
        </details>
    );
}
