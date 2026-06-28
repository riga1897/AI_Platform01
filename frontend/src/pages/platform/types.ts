export type SaaSPlan = 'Пробный' | 'Старт' | 'Бизнес' | 'Корпоративный';

export type TenantStatus = 'Активен' | 'Пробный период' | 'Заблокирован';

export type PlatformModule = {
  key: string;
  titleRu: string;
  descriptionRu: string;
  enabled: boolean;
  planRequired: SaaSPlan;
};

export type PlatformTenant = {
  id: string;
  companyName: string;
  subdomain: string;
  plan: SaaSPlan;
  status: TenantStatus;
  enabledModules: string[];
  userLimit: number;
  productLimit: number;
  aiRequestsLimitMonthly: number;
  aiRequestsUsedMonthly: number;
  trialEndsAt?: string;
  brandColor?: string;
  logoUrl?: string;
};
