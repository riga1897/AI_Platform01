/**
 * Флаги совместимости с React Router v7 без обновления пакета до v7.
 * Используйте в BrowserRouter / MemoryRouter в тестах для единого поведения.
 */
export const ROUTER_FUTURE_FLAGS = {
  v7_startTransition: true,
  v7_relativeSplatPath: true,
} as const;
