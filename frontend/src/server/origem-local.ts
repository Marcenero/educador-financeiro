import type { NextRequest } from 'next/server';

export function origemLocal(request: NextRequest) {
    const host = request.headers.get('host') ?? '';
    const origin = request.headers.get('origin');
    const site = request.headers.get('sec-fetch-site');
    return (
        /^(?:127\.0\.0\.1|localhost)(?::\d{1,5})?$/.test(host) &&
        (origin === null || origin === `http://${host}`) &&
        (site === null || site === 'same-origin' || site === 'none')
    );
}

export function enderecoFastApi(caminho: string) {
    const porta = process.env.FINGUIA_API_PORT ?? '8000';
    if (!/^\d{1,5}$/.test(porta) || Number(porta) < 1 || Number(porta) > 65535) {
        throw new Error('Configure FINGUIA_API_PORT com uma porta TCP local.');
    }
    return new URL(caminho, `http://127.0.0.1:${porta}`);
}
