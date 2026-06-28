import { describe, expect, it, vi } from 'vitest';
import { MemoryRouter } from 'react-router-dom';
import { fireEvent, render, screen } from '@testing-library/react';
import PlatformModulesPage from '../pages/platform/PlatformModulesPage';

const { mockFeatureFlags, toastMock, successMock } = vi.hoisted(() => ({
  mockFeatureFlags: {
    platformAdmin: true,
    saasModules: true,
    demoMode: true,
  },
  toastMock: vi.fn(),
  successMock: vi.fn(),
}));

vi.mock('../config/featureFlags', () => ({
  featureFlags: mockFeatureFlags,
}));

vi.mock('react-hot-toast', () => ({
  default: Object.assign(toastMock, { success: successMock }),
}));

describe('PlatformModulesPage demo CTAs', () => {
  it('keeps module CTA interactive in demo/admin mode', () => {
    render(
      <MemoryRouter>
        <PlatformModulesPage />
      </MemoryRouter>,
    );

    const disabledByPlan = screen.getByTestId('platform-module-cta-marketplace_sync');
    expect(disabledByPlan).not.toBeDisabled();
    fireEvent.click(disabledByPlan);
    expect(toastMock).toHaveBeenCalled();

    const enabledModule = screen.getByTestId('platform-module-cta-b2c_shop');
    expect(enabledModule).not.toBeDisabled();
    fireEvent.click(enabledModule);
    expect(successMock).toHaveBeenCalled();
  });
});
