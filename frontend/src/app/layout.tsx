import type { Metadata } from 'next';
import type { ReactNode } from 'react';
import '@fontsource-variable/newsreader/wght.css';
import '@fontsource-variable/roboto/wght.css';
import '@/styles/globals.css';
import { CHAVE_PREFERENCIAS } from '@/features/preferencias/preferencias';

export const metadata: Metadata = {
    title: 'FinGuia',
    description: 'Configuração local do FinGuia.',
};

const inicializarTema = `try {
  const tema = JSON.parse(localStorage.getItem(${JSON.stringify(CHAVE_PREFERENCIAS)}))?.tema;
  if (tema === 'light' || tema === 'dark') document.documentElement.dataset.theme = tema;
} catch {}`;

export default function RootLayout({ children }: { children: ReactNode }) {
    return (
        <html lang="pt-BR" data-theme="system" suppressHydrationWarning>
            <head>
                <script dangerouslySetInnerHTML={{ __html: inicializarTema }} />
            </head>
            <body>{children}</body>
        </html>
    );
}
