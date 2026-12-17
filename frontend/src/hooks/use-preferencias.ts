import { useSyncExternalStore } from 'react';
import {
    CHAVE_PREFERENCIAS,
    lerPreferencias,
    type Preferencias,
} from '@/features/preferencias/preferencias';

const evento = 'finguia:preferencias';
let memoria: string | undefined;

function snapshot() {
    if (memoria !== undefined) return memoria;
    try {
        return window.localStorage.getItem(CHAVE_PREFERENCIAS);
    } catch {
        return null;
    }
}

function assinar(atualizar: () => void) {
    window.addEventListener(evento, atualizar);
    window.addEventListener('storage', atualizar);
    return () => {
        window.removeEventListener(evento, atualizar);
        window.removeEventListener('storage', atualizar);
    };
}

export function usePreferencias() {
    const valor = useSyncExternalStore(assinar, snapshot, () => undefined);
    return { carregadas: valor !== undefined, preferencias: lerPreferencias(valor) };
}

export function salvarPreferencias(preferencias: Preferencias) {
    const valor = JSON.stringify(preferencias);
    let gravado = true;
    try {
        window.localStorage.setItem(CHAVE_PREFERENCIAS, valor);
        memoria = undefined;
    } catch {
        memoria = valor;
        gravado = false;
    }
    window.dispatchEvent(new Event(evento));
    return gravado;
}
