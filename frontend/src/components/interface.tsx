import type { ButtonHTMLAttributes, ComponentProps, ReactNode } from 'react';
import type { Tema } from '@/features/preferencias/preferencias';

export function Botao({
    className = '',
    primario,
    ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & {
    primario?: boolean;
}) {
    return (
        <button
            type="button"
            className={`button ${primario ? 'primary' : ''} ${className}`}
            {...props}
        />
    );
}

export function Painel({ className = '', ...props }: ComponentProps<'section'>) {
    return <section className={`card ${className}`} {...props} />;
}

export function Aviso({
    tipo = 'info',
    children,
}: {
    tipo?: 'info' | 'warning' | 'danger' | 'positive';
    children: ReactNode;
}) {
    return <div className={`notice ${tipo}`}>{children}</div>;
}

export function SeletorTema({ tema, onChange }: { tema: Tema; onChange: (tema: Tema) => void }) {
    return (
        <label className="theme-field">
            Aparência
            <select value={tema} onChange={(event) => onChange(event.target.value as Tema)}>
                <option value="system">Sistema (automático)</option>
                <option value="light">Claro</option>
                <option value="dark">Escuro</option>
            </select>
        </label>
    );
}
