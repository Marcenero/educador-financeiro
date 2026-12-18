import { expect, test, type Page } from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';

const csv = Buffer.from(
    'Dia;Montante;Histórico;Categoria\n' +
        '05/01/2026;100,00;Receita sintética;Serviços\n' +
        '06/01/2026;-15,50;Café sintético;Alimentação\n' +
        '06/01/2026;-15,50;Café sintético;Alimentação\n',
);
const button = (page: Page, name: string) => page.getByRole('button', { name, exact: true });
const menu = (page: Page, name: string) => page.getByRole('link', { name, exact: true });

async function iniciar(page: Page) {
    await page.addInitScript(() => {
        localStorage.setItem(
            'finguia.preferencias',
            JSON.stringify({
                schema: 1,
                onboarding: { versao: 1, concluido: true },
                tema: 'system',
                modo: 'sem-llm',
                modelo: null,
            }),
        );
    });
    await page.goto('/');
    await expect(page.getByRole('heading', { level: 1 })).toHaveText('Visão geral');
}

test('revisa sugestão local e confirma a categoria no painel', async ({ page }) => {
    test.skip(process.env.FINGUIA_TEST_API !== '1', 'Requer o FastAPI local.');
    await iniciar(page);
    await menu(page, 'Meus dados').click();
    await page.getByLabel('Arquivo de movimentações').setInputFiles({
        name: 'categorias.csv',
        mimeType: 'text/csv',
        buffer: Buffer.from('Data;Valor;Descrição\n05/01/2026;-35;Supermercdo\n06/01/2026;-7;PIX Azul'),
    });
    await button(page, 'Ler arquivo').click();
    await button(page, 'Validar e gerar prévia').click();
    await expect(page.getByText(/Grafia semelhante/)).toBeVisible();
    await button(page, 'Somente para revisão').click();
    await expect(button(page, 'Mostrar todas')).toBeVisible();
    await expect(page.getByText('Supermercdo', { exact: false }).filter({ visible: true })).toHaveCount(0);
    await button(page, 'Revisar categoria da movimentação 2').press('Enter');
    const dialogo = page.getByRole('dialog');
    await expect(dialogo).toBeVisible();
    await page.setViewportSize({ width: 375, height: 812 });
    await page.emulateMedia({ colorScheme: 'dark', reducedMotion: 'reduce' });
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(375);
    expect((await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21aa'])
        .analyze()).violations).toEqual([]);
    await page.keyboard.press('Escape');
    await expect(dialogo).toBeHidden();
    await page.setViewportSize({ width: 1280, height: 840 });
    await button(page, 'Revisar categoria da movimentação 2').press('Enter');
    await dialogo.getByLabel('Categoria da movimentação').fill('Cursos');
    await button(page, 'Salvar categoria').click();
    await expect(page.getByText('Nenhuma categoria pendente.')).toBeVisible();
    await page.reload();
    await expect(page.getByText(/Revisão manual/)).toBeVisible();
    await button(page, 'Confirmar importação').click();
    await button(page, 'Abrir minha visão geral').click();
    await page.getByLabel('Consultar categoria').selectOption('cursos');
    await expect(page.getByText('cursos · R$ 7,00', { exact: false })).toBeVisible();
    expect(await page.evaluate(() => JSON.stringify([localStorage, sessionStorage]))).not.toContain('Cursos');
});

async function importar(page: Page) {
    await menu(page, 'Meus dados').click();
    await page
        .getByLabel('Arquivo de movimentações')
        .setInputFiles({ name: 'sintetico.csv', mimeType: 'text/csv', buffer: csv });
    await button(page, 'Ler arquivo').click();
    await page.getByRole('combobox', { name: 'Data (obrigatório)' }).selectOption('Dia');
    await expect(page.getByRole('combobox', { name: 'Valor (obrigatório)' })).toHaveValue(
        'Montante',
    );
    await button(page, 'Validar e gerar prévia').click();
    await expect(page.getByText('2 movimentações sinalizadas', { exact: false })).toBeVisible();
    await button(page, 'Confirmar importação').click();
    await expect(page.getByRole('heading', { name: 'Dados confirmados' })).toBeVisible();
}

test('importa, consulta, isola e remove dados pessoais sintéticos sem usar modelo', async ({
    page,
    context,
    browser,
}) => {
    test.skip(process.env.FINGUIA_TEST_API !== '1', 'Requer o FastAPI local.');
    await iniciar(page);
    await menu(page, 'Meus dados').click();
    await page.getByLabel('Arquivo de movimentações').setInputFiles({
        name: 'invalido.xlsx',
        mimeType: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        buffer: Buffer.from('arquivo sintetico invalido'),
    });
    await button(page, 'Ler arquivo').click();
    const erro = page.getByRole('alert').filter({ hasText: 'Não foi possível ler o arquivo' });
    await expect(erro).toBeVisible();
    await expect(erro).toBeFocused();
    await importar(page);
    const credencial = (await context.cookies()).find(
        (cookie) => cookie.name === 'finguia_pessoal',
    );
    expect(credencial?.httpOnly).toBe(true);
    expect(credencial?.sameSite).toBe('Strict');
    await button(page, 'Abrir minha visão geral').click();
    await expect(page.locator('.balance-value')).toHaveText('R$ 69,00');
    await page.getByLabel('Consultar categoria').selectOption('alimentacao');
    await expect(page.getByText('alimentacao · R$ 31,00', { exact: false })).toBeVisible();

    await menu(page, 'Transações').click();
    await page.getByLabel('Buscar por descrição').fill('cafe sintetico');
    await button(page, 'Aplicar filtros').click();
    await expect(page.getByText('2 movimentações encontradas.')).toBeVisible();
    await expect(page.getByText('Possível duplicidade', { exact: true })).toHaveCount(2);
    await button(page, 'Valor').click();
    await expect(page.getByRole('columnheader', { name: 'Valor' })).toHaveAttribute(
        'aria-sort',
        'ascending',
    );

    await menu(page, 'Assistente').click();
    await page.getByLabel('Sua pergunta').fill('/saldo');
    const resposta = page.waitForResponse(
        (resp) => resp.request().method() === 'POST' && resp.url().endsWith('/pessoal/conversa'),
    );
    await button(page, 'Enviar pergunta').click();
    const turno = await (await resposta).json();
    expect(turno.resposta.chamadas_llm).toBe(0);
    expect(turno.resposta.dados.saldo).toBe(69);
    await expect(page.getByRole('region', { name: 'Conversa pessoal' })).toBeVisible();
    await expect(page.getByText('Planejamento supervisionado', { exact: true })).toHaveCount(0);

    await page.getByLabel('Modo de dados').selectOption('demonstracao');
    await menu(page, 'Visão geral').click();
    await page.getByLabel('Perfil sintético').selectOption('CLI-0001');
    await expect(page.locator('.balance-value')).toHaveText('R$ 9.548,39');
    await page.getByLabel('Modo de dados').selectOption('pessoal');
    await expect(page.locator('.balance-value')).toHaveText('R$ 69,00');
    const outro = await browser.newContext({ baseURL: 'http://127.0.0.1:3000' });
    try {
        const aba = await outro.newPage();
        await iniciar(aba);
        await aba.getByLabel('Modo de dados').selectOption('pessoal');
        await expect(
            aba.getByText('Confirme uma importação para consultar suas movimentações.'),
        ).toBeVisible();
        await expect(aba.locator('.balance-value')).toHaveCount(0);
    } finally {
        await outro.close();
    }
    await menu(page, 'Meus dados').click();
    await button(page, 'Remover dados pessoais').click();
    await button(page, 'Confirmar remoção').click();
    await expect(page.getByText('Dados e conversa pessoal removidos.')).toBeVisible();
    await menu(page, 'Assistente').click();
    await expect(page.getByRole('region', { name: 'Conversa pessoal' })).toHaveCount(0);
    await expect(
        page.getByText('Confirme uma importação para consultar suas movimentações.'),
    ).toBeVisible();
});

test('descartar em outra aba invalida a prévia e mantém o armazenamento sem movimentações', async ({
    page,
    context,
}) => {
    test.skip(process.env.FINGUIA_TEST_API !== '1', 'Requer o FastAPI local.');
    await iniciar(page);
    await menu(page, 'Meus dados').click();
    await page
        .getByLabel('Arquivo de movimentações')
        .setInputFiles({ name: 'teste.csv', mimeType: 'text/csv', buffer: csv });
    await button(page, 'Ler arquivo').click();
    await page.getByRole('combobox', { name: 'Data (obrigatório)' }).selectOption('Dia');
    await button(page, 'Validar e gerar prévia').click();
    await expect(button(page, 'Confirmar importação')).toBeVisible();
    expect(await page.evaluate(() => JSON.stringify([localStorage, sessionStorage]))).not.toContain(
        'Café sintético',
    );
    const outra = await context.newPage();
    await iniciar(outra);
    await menu(outra, 'Meus dados').click();
    await button(outra, 'Descartar rascunho').click();
    await expect(outra.getByText('Rascunho descartado.')).toBeVisible();
    await expect(button(page, 'Confirmar importação')).toHaveCount(0);
    await expect(page.getByText('Café sintético')).toHaveCount(0);
    await expect(page.getByLabel('Arquivo de movimentações')).toBeVisible();
});

test('importação e páginas complementares em viewport móvel e tema escuro', async ({ page }) => {
    test.skip(process.env.FINGUIA_TEST_API !== '1', 'Requer o FastAPI local.');
    await page.setViewportSize({ width: 375, height: 812 });
    await page.emulateMedia({ colorScheme: 'dark', reducedMotion: 'reduce' });
    await iniciar(page);
    await page.getByText('Navegação', { exact: true }).click();
    await importar(page);
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(375);
    expect(
        (
            await new AxeBuilder({ page })
                .withTags(['wcag2a', 'wcag2aa', 'wcag21aa', 'wcag22aa'])
                .analyze()
        ).violations,
    ).toEqual([]);
    await page.setViewportSize({ width: 812, height: 375 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(812);
    await page.locator('.mobile-nav').getByText('Planejamento', { exact: true }).click();
    await menu(page, 'Orçamento').click();
    await expect(page.getByRole('heading', { name: 'Despesas realizadas' })).toBeVisible();
    await menu(page, 'Simuladores').click();
    await page.getByLabel('Valor da meta (R$)').fill('1200');
    await page.getByLabel('Valor já guardado (R$)').fill('200');
    await page.getByLabel('Aporte mensal (R$)').fill('300');
    await button(page, 'Calcular').click();
    await expect(page.getByText('Prazo estimado · 4 meses', { exact: false })).toBeVisible();
    await menu(page, 'Base educativa').click();
    await page.getByLabel('Conceito financeiro').fill('O que é liquidez?');
    await button(page, 'Buscar conceito').click();
    await expect(page.getByRole('heading', { name: 'Liquidez' })).toBeVisible();
    await page.getByLabel('Conceito financeiro').fill('Perda de poder de compra');
    await button(page, 'Buscar conceito').click();
    await expect(page.getByRole('heading', { name: 'Inflação' })).toBeVisible();
    await expect(page.getByText('Versão 1', { exact: false })).toBeVisible();
    await page.getByLabel('Conceito financeiro').fill('Cotação do dólar');
    await button(page, 'Buscar conceito').click();
    await expect(page.getByText(/Nenhum conceito encontrado/)).toBeVisible();
});
