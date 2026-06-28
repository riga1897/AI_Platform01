/**
 * Флаги витрины из Vite env (без секретов). Пустая строка = дефолт.
 */

function readBool(v: string | undefined, defaultValue: boolean): boolean {
  if (v == null || v.trim() === '') return defaultValue;
  const s = v.trim().toLowerCase();
  return s === '1' || s === 'true' || s === 'yes' || s === 'on';
}

export const featureFlags = {
  platformAdmin: readBool(import.meta.env.VITE_ENABLE_PLATFORM_ADMIN, false),
  saasModules: readBool(import.meta.env.VITE_ENABLE_SAAS_MODULES, false),
  demoMode: readBool(import.meta.env.VITE_ENABLE_DEMO_MODE, false),
  payments: readBool(import.meta.env.VITE_ENABLE_PAYMENTS, true),
  sbp: readBool(import.meta.env.VITE_ENABLE_SBP, true),
  yookassa: readBool(import.meta.env.VITE_ENABLE_YOOKASSA, false),
  tbank: readBool(import.meta.env.VITE_ENABLE_TBANK, false),
  cloudpayments: readBool(import.meta.env.VITE_ENABLE_CLOUDPAYMENTS, false),
};

export const storefrontDefaults = {
  country: (import.meta.env.VITE_DEFAULT_COUNTRY ?? 'RU').trim() || 'RU',
  currency: (import.meta.env.VITE_DEFAULT_CURRENCY ?? 'RUB').trim() || 'RUB',
  language: (import.meta.env.VITE_DEFAULT_LANGUAGE ?? 'ru').trim() || 'ru',
};

export const zoneThemes = {
  shop: (import.meta.env.VITE_SHOP_THEME ?? 'retail').trim() || 'retail',
  b2b: (import.meta.env.VITE_B2B_THEME ?? 'corporate').trim() || 'corporate',
  ops: (import.meta.env.VITE_OPS_THEME ?? 'dashboard').trim() || 'dashboard',
  platform: (import.meta.env.VITE_PLATFORM_THEME ?? 'saas').trim() || 'saas',
};
