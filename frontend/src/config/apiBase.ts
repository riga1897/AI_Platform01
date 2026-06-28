/**
 * Базовый URL API. Пусто — относительные пути (прокси Vite → Django).
 * В проде можно задать VITE_API_BASE_URL=https://api.example.com
 */
export const API_BASE_URL: string = (import.meta.env.VITE_API_BASE_URL ?? '').trim();
