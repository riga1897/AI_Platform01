import type { NavGroup } from './types';

export const SHARED_ACCOUNT_NAVIGATION: NavGroup = {
  title: 'Аккаунт',
  items: [{ to: '/profile', label: 'Профиль', icon: 'П' }],
};

export const SHARED_AI_NAVIGATION: NavGroup = {
  title: 'AI-инструменты',
  items: [
    { to: '/agent-studio', label: 'AI Studio', icon: 'AS' },
    { to: '/agent-history', label: 'История запусков', icon: 'И' },
  ],
};
