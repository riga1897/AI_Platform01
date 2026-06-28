import { useEffect } from 'react';
import AppLayout from './AppLayout';
import type { UiZone } from './zoneTheme';
import { useZoneContext } from './ZoneContext';

function SolutionZoneLayout({ zone }: { zone: UiZone }) {
  const { setSolutionZone } = useZoneContext();
  useEffect(() => {
    setSolutionZone(zone);
  }, [zone, setSolutionZone]);
  return <AppLayout zone={zone} />;
}

function SharedZoneLayout() {
  const { zone } = useZoneContext();
  return <AppLayout zone={zone} />;
}

function StaticZoneLayout({ zone }: { zone: UiZone }) {
  return <AppLayout zone={zone} />;
}

export function PortalLayout() {
  return <StaticZoneLayout zone="default" />;
}

export function PayGuardLayout() {
  return <SolutionZoneLayout zone="payguard" />;
}

export function CrossReferenceLayout() {
  return <SolutionZoneLayout zone="xref" />;
}

export function ProfitGuardLayout() {
  return <SolutionZoneLayout zone="profitguard" />;
}

export function ShopLayout() {
  return <SolutionZoneLayout zone="shop" />;
}

export function B2BLayout() {
  return <SolutionZoneLayout zone="b2b" />;
}

export function OpsLayout() {
  return <SolutionZoneLayout zone="ops" />;
}

export function PlatformLayout() {
  return <SolutionZoneLayout zone="platform" />;
}

export function SharedAiLayout() {
  return <SharedZoneLayout />;
}

export function SharedLayout() {
  return <SharedZoneLayout />;
}
