import { randomBytes } from 'node:crypto';
import { NextResponse, type NextRequest } from 'next/server';
import { enderecoFastApi, origemLocal } from '@/server/origem-local';

const cookie = 'finguia_sessao';
const cookiePessoal = 'finguia_pessoal';
const opcoesCookie = { httpOnly: true, sameSite: 'strict', path: '/api/local' } as const;
const tokenValido = /^[a-f0-9]{64}$/;
const cache = { 'Cache-Control': 'no-store' };
let uploads = 0;
const uuid = '[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}';
const permitidas: Record<string, RegExp> = {
    GET: new RegExp(
        `^(?:clientes(?:/CLI-[0-9]{4}/(?:painel|categoria|compromissos))?|conversas(?:/${uuid})?|pessoal/(?:estado|rascunho|conversa))$`,
    ),
    POST: new RegExp(
        `^(?:conhecimento|simulador/(?:prazo|aporte)|clientes/CLI-[0-9]{4}/transacoes|conversas(?:/${uuid}/turnos)?|pessoal/(?:arquivo|previa|revisao|confirmacao|painel|categoria|transacoes|conversa))$`,
    ),
    DELETE: /^(?:conversas|pessoal\/(?:dados|rascunho|conversa))$/,
};

function erro(detail: string, status: number) {
    return NextResponse.json({ detail }, { status, headers: cache });
}

async function lerCorpo(request: NextRequest, limite: number) {
    const leitor = request.body?.getReader();
    if (!leitor) return null;
    let tamanho = 0;
    const partes: Uint8Array[] = [];
    for (;;) {
        const { value, done } = await leitor.read();
        if (done) return Buffer.concat(partes);
        tamanho += value.byteLength;
        if (tamanho > limite) {
            await leitor.cancel();
            return null;
        }
        partes.push(value);
    }
}

async function encaminhar(
    request: NextRequest,
    { params }: { params: Promise<{ rota: string[] }> },
) {
    if (!origemLocal(request)) return erro('Origem não permitida.', 403);
    const rota = (await params).rota.join('/');
    if (!permitidas[request.method]?.test(rota)) return erro('Rota local não encontrada.', 404);
    if (request.nextUrl.search.length > 1200)
        return erro('Parâmetros da consulta muito longos.', 414);
    const arquivo = rota === 'pessoal/arquivo';
    if (arquivo && uploads >= 3) return erro('Há importações em andamento. Tente novamente.', 429);
    if (arquivo) uploads += 1;
    try {
        return await encaminharPermitida(request, rota, arquivo);
    } finally {
        if (arquivo) uploads -= 1;
    }
}

async function encaminharPermitida(request: NextRequest, rota: string, arquivo: boolean) {
    const headers = new Headers();
    const pessoal = rota.startsWith('pessoal/');
    const salva = request.cookies.get(cookie)?.value;
    const temSessao = !!salva && tokenValido.test(salva);
    const sessao =
        pessoal || rota.startsWith('conversas')
            ? temSessao
                ? salva
                : randomBytes(32).toString('hex')
            : undefined;
    if (sessao) headers.set('X-FinGuia-Sessao', sessao);
    const anterior = request.cookies.get(cookiePessoal)?.value;
    let credencial = temSessao && anterior && tokenValido.test(anterior) ? anterior : undefined;
    if (pessoal && !credencial && !arquivo)
        return erro('Inicie uma sessão pessoal enviando um arquivo.', 401);
    let body: string | ArrayBuffer | undefined;
    if (request.method === 'POST') {
        const tipo = arquivo ? 'application/octet-stream' : 'application/json';
        if (request.headers.get('content-type')?.split(';')[0].trim() !== tipo) {
            return erro(arquivo ? 'Selecione um CSV ou XLSX.' : 'Envie um corpo JSON.', 415);
        }
        if (arquivo) {
            const formato = request.headers.get('X-FinGuia-Formato');
            if (formato !== 'csv' && formato !== 'xlsx')
                return erro('Formatos aceitos: CSV e XLSX.', 415);
            headers.set('X-FinGuia-Formato', formato);
        }
        const recebido = await lerCorpo(request, arquivo ? 5 * 1024 * 1024 : 12_288);
        if (!recebido) return erro('Corpo ausente ou maior que o limite.', 413);
        body = arquivo ? Uint8Array.from(recebido).buffer : recebido.toString('utf8');
        headers.set('Content-Type', tipo);
    }

    const prazo = AbortSignal.timeout(
        rota.endsWith('/turnos') ? 180_000 : pessoal ? 45_000 : 12_000,
    );
    try {
        const signal = AbortSignal.any([prazo, request.signal]);
        if (arquivo && !credencial) {
            const emissao = await fetch(enderecoFastApi('/v1/pessoal/sessao'), {
                method: 'POST',
                headers: { 'X-FinGuia-Sessao': sessao! },
                cache: 'no-store',
                redirect: 'error',
                signal,
            });
            const dados = await emissao.json();
            if (!emissao.ok)
                return erro(
                    typeof dados.detail === 'string'
                        ? dados.detail
                        : 'Sessão pessoal indisponível.',
                    emissao.status,
                );
            if (typeof dados.token !== 'string' || !tokenValido.test(dados.token))
                return erro('Sessão pessoal indisponível.', 502);
            credencial = dados.token;
        }
        if (pessoal && credencial) headers.set('X-FinGuia-Pessoal', credencial);
        const destino = enderecoFastApi(`/v1/${rota}${request.nextUrl.search}`);
        const origem = await fetch(destino, {
            method: request.method,
            headers,
            body,
            cache: 'no-store',
            redirect: 'error',
            signal,
        });
        const resposta =
            origem.status === 204
                ? new NextResponse(null, { status: 204, headers: cache })
                : NextResponse.json(await origem.json(), { status: origem.status, headers: cache });
        if (sessao && !temSessao) {
            resposta.cookies.set(cookie, sessao, opcoesCookie);
        }
        if (pessoal && origem.status === 401) {
            resposta.cookies.set(cookiePessoal, '', { ...opcoesCookie, maxAge: 0 });
        } else if (pessoal && credencial && credencial !== anterior) {
            resposta.cookies.set(cookiePessoal, credencial, opcoesCookie);
        }
        return resposta;
    } catch (falha) {
        if (prazo.aborted) return erro('A consulta local excedeu o tempo limite.', 504);
        if (falha instanceof SyntaxError) return erro('Resposta inválida do FastAPI.', 502);
        return erro(
            'O backend FastAPI está indisponível. Inicie a API local e tente novamente.',
            503,
        );
    }
}

export { encaminhar as GET, encaminhar as POST, encaminhar as DELETE };
