import { describe, expect, it, vi } from 'vitest';
import { MemoryRouter, Navigate, Route, Routes, useLocation } from 'react-router-dom';
import { cleanup, render, screen, waitFor } from '@testing-library/react';
import PlatformAccess from '../pages/platform/PlatformAccess';

const { mockFeatureFlags } = vi.hoisted(() => ({
  mockFeatureFlags: {
    platformAdmin: false,
    saasModules: false,
    demoMode: false,
  },
}));

vi.mock('../config/featureFlags', () => ({
  featureFlags: mockFeatureFlags,
}));

vi.mock('../pages/platform/PlatformShell', () => ({
  default: () => <div data-testid="platform-shell">platform-shell</div>,
}));

function LocationProbe() {
  const location = useLocation();
  return <div data-testid="location">{location.pathname}</div>;
}

describe('PlatformAccess redirect chain', () => {
  it('does not redirect /platform to /dashboard or /ops/dashboard when platform flags are off', async () => {
    cleanup();
    mockFeatureFlags.platformAdmin = false;
    mockFeatureFlags.saasModules = false;
    mockFeatureFlags.demoMode = false;
    render(
      <MemoryRouter initialEntries={['/platform']}>
        <Routes>
          <Route path="/platform" element={<PlatformAccess />} />
          <Route path="/dashboard" element={<Navigate to="/ops/dashboard" replace />} />
          <Route path="/ops/dashboard" element={<div>ops-dashboard</div>} />
        </Routes>
        <LocationProbe />
      </MemoryRouter>,
    );

    expect(screen.getByTestId('platform-unavailable')).toBeInTheDocument();
    await waitFor(() => expect(screen.getByTestId('location')).toHaveTextContent('/platform'));
    expect(screen.queryByText('ops-dashboard')).not.toBeInTheDocument();
  });

  it('renders platform shell when any platform feature flag is enabled', async () => {
    cleanup();
    mockFeatureFlags.platformAdmin = true;
    mockFeatureFlags.saasModules = false;
    mockFeatureFlags.demoMode = false;
    render(
      <MemoryRouter initialEntries={['/platform']}>
        <Routes>
          <Route path="/platform" element={<PlatformAccess />} />
        </Routes>
      </MemoryRouter>,
    );

    expect(await screen.findByTestId('platform-shell')).toBeInTheDocument();
    expect(screen.queryByTestId('platform-unavailable')).not.toBeInTheDocument();
  });
});
