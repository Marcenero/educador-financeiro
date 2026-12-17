import { NextRequest } from 'next/server';
import { enderecoFastApi, origemLocal } from '@/server/origem-local';

const headers = { 'Cache-Control': 'no-store' };

export async function GET(request: NextRequest) {
    if (!origemLocal(request)) {
        return Response.json({ codigo: 'origem' }, { status: 403, headers });
    }

    const url = enderecoFastApi('/v1/onboarding');
    const modelo = request.nextUrl.searchParams.get('modelo');
    if (modelo !== null) {
        if (!modelo || modelo.length > 180) {
            return Response.json({ codigo: 'modelo_invalido' }, { status: 400, headers });
        }
        url.searchParams.set('modelo_preferido', modelo);
    }
    const completo = request.nextUrl.searchParams.get('completo') === '1';
    if (completo) url.searchParams.set('diagnostico_completo', 'true');

    const prazo = AbortSignal.timeout(completo ? 25000 : 8500);
    try {
        const resposta = await fetch(url, {
            cache: 'no-store',
            redirect: 'error',
            signal: AbortSignal.any([prazo, request.signal]),
        });
        if (!resposta.ok) {
            return Response.json({ codigo: 'resposta' }, { status: 502, headers });
        }
        return Response.json(await resposta.json(), { headers });
    } catch {
        const codigo = prazo.aborted ? 'tempo' : 'indisponivel';
        return Response.json({ codigo }, { status: codigo === 'tempo' ? 504 : 503, headers });
    }
}
