export type EstadoOllama = 'disponivel' | 'sem_modelos' | 'indisponivel' | 'nao_detectado';

export interface Recursos {
    cpu: string;
    cpus_logicas: number;
    ram_disponivel: number;
    disco_livre: number | null;
    gpus: { nome: string; vram_total: number | null; vram_livre: number | null }[];
}

export interface ModeloInstalado {
    tag: string;
    bytes: number;
    quantizacao: string;
    capacidades: string[];
}

export interface SugestaoModelo {
    tag: string;
    instalado: boolean;
    capacidades: string[];
    evidencia: { hibrido_aprovados: number; hibrido_tentativas: number } | null;
    agente_experimental: boolean;
}

export interface Ambiente {
    ollama: EstadoOllama;
    recursos: Recursos | null;
    instalados: ModeloInstalado[];
    recomendado: SugestaoModelo | null;
    modelo_preferido_disponivel: boolean | null;
}
