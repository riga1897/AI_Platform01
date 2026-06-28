/// <reference types="vite/client" />

interface ImportMetaEnv {
  readonly VITE_API_BASE_URL?: string;
  readonly VITE_ENABLE_PLATFORM_ADMIN?: string;
  readonly VITE_ENABLE_SAAS_MODULES?: string;
  readonly VITE_ENABLE_DEMO_MODE?: string;
  readonly VITE_ENABLE_PAYMENTS?: string;
  readonly VITE_ENABLE_SBP?: string;
  readonly VITE_ENABLE_YOOKASSA?: string;
  readonly VITE_ENABLE_TBANK?: string;
  readonly VITE_ENABLE_CLOUDPAYMENTS?: string;
  readonly VITE_DEFAULT_COUNTRY?: string;
  readonly VITE_DEFAULT_CURRENCY?: string;
  readonly VITE_DEFAULT_LANGUAGE?: string;
  readonly VITE_SHOP_THEME?: string;
  readonly VITE_B2B_THEME?: string;
  readonly VITE_OPS_THEME?: string;
  readonly VITE_PLATFORM_THEME?: string;
  readonly VITE_SENTRY_DSN?: string;
  readonly VITE_SENTRY_ENVIRONMENT?: string;
  readonly VITE_SENTRY_TRACES_SAMPLE_RATE?: string;
  readonly VITE_SENTRY_RELEASE?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
