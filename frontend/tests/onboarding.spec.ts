import { expect, test, type Page } from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';
import type { Ambiente } from '../src/types/ambiente';

const fixture: Ambiente = {
    ollama: 'disponivel',
    recursos: {
        cpu: 'CPU da fixture',
        cpus_logicas: 8,
        ram_disponivel: 16e9,
        disco_livre: 50e9,
        gpus: [],
    },
    instalados: [
        { tag: 'llama3.2:3b', bytes: 2e9, quantizacao: 'Q4_K_M', capacidades: ['completion'] },
        { tag: 'outro:latest', bytes: 3e9, quantizacao: '', capacidades: [] },
    ],
    recomendado: {
        tag: 'llama3.2:3b',
        instalado: true,
        capacidades: ['completion'],
        evidencia: {
            hibrido_aprovados: 27,
            hibrido_tentativas: 36,
        },
        agente_experimental: false,
    },
    modelo_preferido_disponivel: null,
};

const botao = (page: Page, name: string) => page.getByRole('button', { name, exact: true });
const axeTags = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa'];

async function irAoDiagnostico(page: Page) {
    await botao(page, 'Começar').click();
    await botao(page, 'Continuar').click();
    await expect(page.getByRole('heading', { level: 1 })).toHaveText('Diagnóstico do ambiente');
}

test('conclui sem LLM, mantém o tema e permite revisar a configuração', async ({ page }) => {
    await page.route('**/api/ambiente?*', (route) => route.fulfill({ status: 503 }));
    await page.goto('/');
    await expect(page.getByRole('heading', { level: 1 })).toBeFocused();
    await page.keyboard.press('Shift+Tab');
    await expect(page.getByRole('link', { name: 'Ir para o conteúdo' })).toBeFocused();
    await page.keyboard.press('Enter');
    await expect(page.getByRole('main')).toBeFocused();
    await botao(page, 'Continuar sem modelo').click();
    await page.getByLabel('Aparência').selectOption('dark');
    await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark');
    await botao(page, 'Continuar').click();
    await botao(page, 'Concluir configuração').click();
    await expect(page.getByRole('heading', { level: 1 })).toHaveText('Visão geral');
    await page.reload();
    await expect(
        page.getByText('O backend FastAPI está indisponível.', { exact: false }),
    ).toBeVisible();
    await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark');
    await botao(page, 'Abrir configurações').click();
    await botao(page, 'Reiniciar onboarding').click();
    await expect(page.getByRole('heading', { level: 1 })).toHaveText('Boas-vindas ao FinGuia');
    await botao(page, 'Cancelar revisão').click();
    await expect(page.getByRole('heading', { level: 1 })).toHaveText('Configurações');
});

test('consulta o diagnóstico, seleciona manualmente e recupera modelo removido', async ({
    page,
}) => {
    let removido = false;
    await page.route('**/api/ambiente?*', (route) => {
        const url = new URL(route.request().url());
        return route.fulfill({
            json: {
                ...fixture,
                instalados: removido ? fixture.instalados.slice(0, 1) : fixture.instalados,
                modelo_preferido_disponivel: url.searchParams.has('modelo') ? !removido : null,
            },
        });
    });
    await page.goto('/');
    await irAoDiagnostico(page);
    await botao(page, 'Verificar ambiente').click();
    await page.getByText('Recursos detectados').click();
    await expect(page.getByText('CPU da fixture', { exact: false })).toBeVisible();
    await botao(page, 'Ver modelos').click();
    await expect(page.getByText('27 de 36', { exact: false })).toBeVisible();
    expect((await new AxeBuilder({ page }).withTags(axeTags).analyze()).violations).toEqual([]);
    await page.getByRole('radio', { name: /outro:latest/ }).check();
    await botao(page, 'Continuar').click();
    await botao(page, 'Voltar').click();
    await expect(page.getByRole('radio', { name: /outro:latest/ })).toBeChecked();
    await botao(page, 'Continuar').click();
    await botao(page, 'Continuar').click();

    removido = true;
    await botao(page, 'Concluir configuração').click();
    await expect(page.getByText('está indisponível', { exact: false })).toBeVisible();
    removido = false;
    await botao(page, 'Concluir configuração').click();
    await expect(page.getByText('Modelo outro:latest disponível.')).toBeVisible();
    removido = true;
    await page.reload();
    await expect(page.getByText('está indisponível', { exact: false })).toBeVisible();
    await botao(page, 'Escolher outro modelo').click();
    await expect(page.getByRole('heading', { level: 1 })).toHaveText('Diagnóstico do ambiente');
    await botao(page, 'Cancelar revisão').click();
    await botao(page, 'Usar sem modelo').click();
    await expect(page.getByText('Sem modelo', { exact: true })).toBeVisible();
});

for (const [estado, texto] of [
    ['nao_detectado', 'Ollama não detectado.'],
    ['indisponivel', 'Instalação do Ollama detectada'],
    ['sem_modelos', 'Ollama disponível, sem modelos locais instalados.'],
] as const) {
    test(`orienta e permite seguir sem LLM em ${estado}`, async ({ page }) => {
        await page.route('**/api/ambiente?*', (route) =>
            route.fulfill({
                json: {
                    ...fixture,
                    ollama: estado,
                    instalados: [],
                    recomendado: null,
                },
            }),
        );
        await page.goto('/');
        await irAoDiagnostico(page);
        await botao(page, 'Verificar ambiente').click();
        await expect(page.getByText(texto, { exact: false })).toBeVisible();
        await expect(botao(page, 'Ver modelos')).toBeDisabled();
        await botao(page, 'Continuar sem modelo').click();
        await expect(page.getByLabel('Aparência')).toBeVisible();
    });
}

test('mantém o layout e os estados automáticos acessíveis em ambos os temas', async ({
    page,
}, info) => {
    const externos: string[] = [];
    page.on('request', (request) => {
        if (
            /^https?:/.test(request.url()) &&
            new URL(request.url()).origin !== 'http://127.0.0.1:3000'
        ) {
            externos.push(request.url());
        }
    });
    await page.emulateMedia({ colorScheme: 'dark', reducedMotion: 'reduce' });
    await page.goto('/');
    await expect(page.getByRole('heading', { level: 1 })).toBeFocused();
    await expect(page.locator('body')).toHaveCSS('background-color', 'rgb(24, 24, 24)');
    if (process.env.FINGUIA_VISUAL === '1') {
        await page.setViewportSize({ width: 375, height: 812 });
        await page.screenshot({ path: info.outputPath('onboarding-mobile-escuro.png') });
    }
    for (const viewport of [
        { width: 320, height: 640 },
        { width: 375, height: 812 },
        { width: 812, height: 375 },
        { width: 768, height: 800 },
        { width: 1024, height: 800 },
        { width: 1440, height: 900 },
    ]) {
        await page.setViewportSize(viewport);
        expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(
            viewport.width,
        );
    }
    await page.setViewportSize({ width: 375, height: 812 });
    const textoAmpliado = await page.addStyleTag({ content: 'html { font-size: 200% }' });
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(375);
    await textoAmpliado.evaluate((style) => style.parentNode?.removeChild(style));
    await page.setViewportSize({ width: 1440, height: 900 });
    await botao(page, 'Continuar sem modelo').click();
    expect((await new AxeBuilder({ page }).withTags(axeTags).analyze()).violations).toEqual([]);
    await page.emulateMedia({ colorScheme: 'light', reducedMotion: 'reduce' });
    await expect(page.locator('body')).toHaveCSS('background-color', 'rgb(245, 248, 251)');
    await expect(page.locator('.brand-mark')).toHaveCSS('background-color', 'rgb(201, 223, 244)');
    expect((await new AxeBuilder({ page }).withTags(axeTags).analyze()).violations).toEqual([]);
    if (process.env.FINGUIA_VISUAL === '1') {
        await page.screenshot({ path: info.outputPath('onboarding-desktop-claro.png') });
    }
    expect(externos).toEqual([]);
});

test('recusa solicitações ao proxy de uma origem externa', async ({ request }) => {
    const resposta = await request.get('/api/ambiente', {
        headers: { origin: 'https://externo.example' },
    });
    expect(resposta.status()).toBe(403);
});

test('integração real com FastAPI e OpenAPI via loopback', async ({ page, request }) => {
    test.skip(process.env.FINGUIA_TEST_API !== '1', 'Requer FastAPI local iniciado na porta 8000.');
    const openapi = await request.get(
        `http://127.0.0.1:${process.env.FINGUIA_API_PORT ?? '8000'}/openapi.json`,
    );
    expect(openapi.ok()).toBeTruthy();
    expect((await openapi.json()).paths['/v1/onboarding'].get.responses['200']).toBeTruthy();
    await page.goto('/');
    await irAoDiagnostico(page);
    const resposta = page.waitForResponse((res) => res.url().includes('/api/ambiente?completo=1'));
    await botao(page, 'Verificar ambiente').click();
    const diagnostico = await resposta;
    expect(diagnostico.ok()).toBeTruthy();
    const dados: Ambiente = await diagnostico.json();
    expect(dados.recursos?.cpus_logicas).toBeGreaterThan(0);
    await page.getByText('Recursos detectados').click();
    await expect(page.getByText('RAM disponível')).toBeVisible();
    if (dados.instalados.length > 0) {
        await botao(page, 'Ver modelos').click();
        await expect(page.getByRole('radio')).toHaveCount(dados.instalados.length);
        const tag = dados.recomendado?.tag ?? dados.instalados[0].tag;
        const revalidacao = await request.get('/api/ambiente', { params: { modelo: tag } });
        expect(revalidacao.ok()).toBeTruthy();
        const disponivel = (await revalidacao.json()).modelo_preferido_disponivel;
        if (dados.recomendado) expect(disponivel).toBe(true);
        if (disponivel) {
            await page
                .getByRole('radio')
                .and(page.locator(`[value="${tag}"]`))
                .check();
            await botao(page, 'Continuar').click();
            await botao(page, 'Continuar').click();
            await botao(page, 'Concluir configuração').click();
            await expect(page.getByRole('heading', { level: 1 })).toHaveText('Visão geral');
        }
    } else {
        if (dados.ollama === 'sem_modelos') {
            await expect(
                page.getByText('Ollama disponível, sem modelos locais instalados.', {
                    exact: false,
                }),
            ).toBeVisible();
        }
        await botao(page, 'Continuar sem modelo').click();
        await botao(page, 'Continuar').click();
        await botao(page, 'Concluir configuração').click();
        await expect(page.getByText('Sem modelo', { exact: true })).toBeVisible();
    }
});
