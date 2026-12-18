import { expect, test, type Page } from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';
import type { PainelFinanceiro } from '../src/types/financas';

const axeTags = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa'];
const brl = new Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'BRL' });

async function entrar(page: Page, modelo: string | null = null) {
    await page.addInitScript((tag) => {
        if (!localStorage.getItem('finguia.preferencias')) {
            localStorage.setItem(
                'finguia.preferencias',
                JSON.stringify({
                    schema: 1,
                    onboarding: { versao: 1, concluido: true },
                    tema: 'system',
                    modo: tag ? 'llm' : 'sem-llm',
                    modelo: tag,
                }),
            );
        }
    }, modelo);
    await page.goto('/');
    await expect(page.getByRole('heading', { level: 1 })).toHaveText('Visão geral');
}

async function demonstracao(page: Page, perfil = 'CLI-0001') {
    await page.getByLabel('Modo de dados').selectOption('demonstracao');
    await page.getByLabel('Perfil sintético').selectOption(perfil);
}

async function perguntar(page: Page, texto: string) {
    await page.getByLabel('Sua pergunta').fill(texto);
    const resposta = page.waitForResponse(
        (res) => res.request().method() === 'POST' && res.url().endsWith('/turnos'),
    );
    await page.getByRole('button', { name: 'Enviar pergunta' }).click();
    const resultado = await resposta;
    expect(resultado.ok()).toBeTruthy();
    const turno = await resultado.json();
    await expect(page.getByRole('button', { name: 'Enviar pergunta' })).toBeDisabled();
    await expect(page.getByLabel('Sua pergunta')).toHaveValue('');
    return turno;
}

test('retoma, corrige, confirma e cancela um plano sem modelo', async ({ page }) => {
    test.skip(process.env.FINGUIA_TEST_API !== '1', 'Requer o FastAPI local.');
    await entrar(page);
    await demonstracao(page);
    await page.getByRole('link', { name: 'Assistente', exact: true }).click();
    await perguntar(page, '/plano meta de 1200');
    await perguntar(page, '100');
    await perguntar(page, 'corrigir guardado 200');
    await perguntar(page, '4 meses');
    await page.getByRole('button', { name: 'Confirmar plano' }).click();
    await expect(page.getByText(/1 de 1 consultas concluídas/)).toBeVisible();
    await expect(page.getByText(/250,00/).first()).toBeVisible();
    await perguntar(page, '/plano comparar');
    await page.getByRole('button', { name: 'Cancelar plano' }).click();
    await expect(page.getByText(/Plano cancelado/)).toBeVisible();
});

test('esclarece o ano e preserva o recorte na conversa', async ({ page }) => {
    test.skip(process.env.FINGUIA_TEST_API !== '1', 'Requer o FastAPI local.');
    await entrar(page);
    await demonstracao(page);
    await page.getByRole('link', { name: 'Assistente', exact: true }).click();
    const incompleta = await perguntar(page, 'Saldo em janeiro?');
    expect(incompleta.resposta.interpretacao.validacao).toBe('pendente');
    await expect(page.getByText(/Informe o mês com o ano/)).toBeVisible();
    await page.getByRole('button', { name: 'Completar pergunta' }).click();
    await expect(page.getByLabel('Sua pergunta')).toHaveValue('Saldo em janeiro?');
    const saldo = await perguntar(page, 'Saldo em janeiro de 2026');
    expect(saldo.resposta.dados.saldo).toBe(1485.57);
    const despesas = await perguntar(page, 'E despesas no mesmo período?');
    expect(despesas.resposta.dados.saidas).toBe(3514.43);
    expect(despesas.resposta.completude).toBe('completa');
    expect(despesas.resposta.interpretacao.natureza).toBe('contextual');
    expect(despesas.resposta.chamadas_llm).toBe(0);
    await expect(page.getByText(/Consulta completada pelo período informado/)).toBeVisible();
});

test('dashboard real com perfis, recortes, vazio e acessibilidade', async ({
    page,
    request,
}, info) => {
    test.skip(process.env.FINGUIA_TEST_API !== '1', 'Requer o FastAPI local.');
    const dados: PainelFinanceiro = await (
        await request.get('/api/local/clientes/CLI-0001/painel')
    ).json();
    await entrar(page);
    await demonstracao(page);
    await expect(page.getByText('Dados sintéticos', { exact: true })).toBeVisible();
    await expect(page.locator('.balance-value')).toHaveText(brl.format(dados.resumo.saldo));
    await expect(page.getByRole('table', { name: 'Evolução mensal em reais' })).toBeVisible();
    const categoria = Object.keys(dados.categorias)[0];
    await page.getByLabel('Consultar categoria').selectOption(categoria);
    await expect(page.getByText(`${categoria} ·`, { exact: false })).toBeVisible();
    await expect(page.getByRole('heading', { name: 'Metas e dívidas' })).toBeVisible();
    for (const viewport of [
        { width: 375, height: 812 },
        { width: 812, height: 375 },
        { width: 1440, height: 900 },
    ]) {
        await page.setViewportSize(viewport);
        expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(
            viewport.width,
        );
    }
    await page.emulateMedia({ colorScheme: 'dark', reducedMotion: 'reduce' });
    expect((await new AxeBuilder({ page }).withTags(axeTags).analyze()).violations).toEqual([]);
    if (process.env.FINGUIA_VISUAL === '1')
        await page.screenshot({ path: info.outputPath('dashboard-escuro.png'), fullPage: true });
    await page.emulateMedia({ colorScheme: 'light', reducedMotion: 'reduce' });
    expect((await new AxeBuilder({ page }).withTags(axeTags).analyze()).violations).toEqual([]);
    await page.getByLabel('Data inicial').fill('2000-01-01');
    await page.getByLabel('Data final').fill('2000-01-02');
    await page.getByRole('button', { name: 'Aplicar período' }).click();
    await expect(
        page.getByText('Sem movimentações no período selecionado.', { exact: false }),
    ).toBeVisible();
    await page.getByRole('button', { name: 'Todo o histórico' }).click();
    const outro: PainelFinanceiro = await (
        await request.get('/api/local/clientes/CLI-0002/painel')
    ).json();
    await demonstracao(page, 'CLI-0002');
    await expect(page.locator('.balance-value')).toHaveText(brl.format(outro.resumo.saldo));
});

test('conversa real sem modelo retoma, isola perfis e limpa a sessão', async ({
    page,
    browser,
}, info) => {
    test.skip(process.env.FINGUIA_TEST_API !== '1', 'Requer o FastAPI local.');
    await entrar(page);
    await page.getByRole('button', { name: 'Abrir assistente' }).click();
    const educativo = await perguntar(page, 'O que é liquidez?');
    expect(educativo.resposta.rota).toBe('conhecimento');
    await expect(page.getByRole('link', { name: /gov.br/ })).toBeVisible();
    await demonstracao(page);
    const saldo = await perguntar(page, 'Qual foi meu saldo?');
    expect(saldo.resposta.dados.saldo).toBe(9548.39);
    expect(saldo.resposta.chamadas_llm).toBe(0);
    const mensagem = page
        .getByRole('region', { name: 'Conversa', exact: true })
        .getByText('Qual foi meu saldo?', { exact: true });
    await expect(page.getByRole('heading', { name: 'Conversa', exact: true })).toBeVisible();
    if (process.env.FINGUIA_VISUAL === '1') {
        await page.setViewportSize({ width: 375, height: 812 });
        await page.screenshot({ path: info.outputPath('assistente-mobile.png'), fullPage: true });
        await page.setViewportSize({ width: 1280, height: 720 });
    }
    await page.reload();
    await expect(mensagem).toBeVisible();
    await demonstracao(page, 'CLI-0002');
    await expect(mensagem).toHaveCount(0);
    await demonstracao(page);
    await expect(mensagem).toBeVisible();
    await page.getByRole('button', { name: 'Nova conversa' }).click();
    await expect(mensagem).toHaveCount(0);
    await page
        .getByLabel('Histórico deste contexto')
        .selectOption({ label: 'Qual foi meu saldo?' });
    await expect(mensagem).toBeVisible();
    const outra = await browser.newContext({ baseURL: 'http://127.0.0.1:3000' });
    try {
        const outraPagina = await outra.newPage();
        await entrar(outraPagina);
        await demonstracao(outraPagina);
        await outraPagina.goto('/#assistente');
        await expect(outraPagina.getByRole('heading', { level: 1 })).toHaveText('Assistente');
        await expect(outraPagina.getByText('Qual foi meu saldo?', { exact: true })).toHaveCount(0);
    } finally {
        await outra.close();
    }
    await page.getByRole('button', { name: 'Limpar histórico da sessão' }).click();
    await page.getByRole('button', { name: 'Apagar conversas' }).click();
    await expect(page.getByLabel('Histórico deste contexto')).toHaveCount(0);
    await expect(mensagem).toHaveCount(0);
});

test('preserva os indicadores quando a explicação falha', async ({ page }) => {
    await page.route('**/api/local/clientes', (rota) =>
        rota.fulfill({ json: [{ cliente_id: 'CLI-0001', nome: 'Perfil de teste' }] }),
    );
    await page.route('**/api/local/conversas**', (rota) => {
        const requisicao = rota.request();
        if (requisicao.url().endsWith('/turnos')) {
            return rota.fulfill({
                json: {
                    ...requisicao.postDataJSON(),
                    consulta: null,
                    aviso: null,
                    resposta: {
                        texto: 'A explicação do modelo está indisponível.',
                        rota: 'explicacao',
                        status: 'erro',
                        dados: { saldo: 42 },
                        fontes: ['transacoes.csv'],
                        chamadas_llm: 1,
                        duracao_ms: 5,
                        ferramentas: [],
                    },
                },
            });
        }
        return rota.fulfill({
            json:
                requisicao.method() === 'GET'
                    ? []
                    : {
                          id: '00000000-0000-0000-0000-000000000001',
                          titulo: 'Nova conversa',
                          turnos: [],
                      },
        });
    });
    await entrar(page, 'modelo:teste');
    await page.getByRole('button', { name: 'Abrir assistente' }).click();
    await demonstracao(page);
    await perguntar(page, '/explicar saldo');
    await expect(page.getByText('A explicação do modelo está indisponível.')).toBeVisible();
    await expect(page.getByText(brl.format(42), { exact: true })).toBeVisible();
});

test('proxy financeiro restringe origem, método e destino', async ({ request }) => {
    expect(
        (
            await request.get('/api/local/clientes', {
                headers: { origin: 'https://externo.example' },
            })
        ).status(),
    ).toBe(403);
    expect((await request.get('/api/local/fluxo')).status()).toBe(404);
    expect((await request.post('/api/local/conversas', { data: 'modo=visitante' })).status()).toBe(
        415,
    );
});

test('valida planejamento com modelo instalado e autorização explícita', async ({ page }) => {
    const modelo = process.env.FINGUIA_TEST_AGENTE;
    test.skip(!modelo, 'Requer Ollama com um modelo instalado elegível.');
    test.setTimeout(190_000);
    await entrar(page, modelo);
    await page.getByRole('button', { name: 'Abrir assistente' }).click();
    await demonstracao(page);
    await page.getByText('Planejamento supervisionado', { exact: true }).click();
    const opcao = page.getByRole('checkbox', { name: /Habilitar planejamento/ });
    await expect(opcao).not.toBeChecked();
    await opcao.check();
    const turno = await perguntar(
        page,
        '/agente Qual foi meu saldo? Consulte com a ferramenta de resumo financeiro.',
    );
    expect(turno.resposta.rota).toBe('agente');
    expect(turno.resposta.status).toBe('sucesso');
    expect(turno.resposta.chamadas_llm).toBeGreaterThan(0);
    expect(turno.resposta.ferramentas.some((item: { sucesso: boolean }) => item.sucesso)).toBe(
        true,
    );
});
