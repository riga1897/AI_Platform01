import { createContext, useContext, useState, type ReactNode } from 'react';
import type { UiZone } from './zoneTheme';

const SOLUTION_ZONES: UiZone[] = ['shop', 'b2b', 'ops', 'platform'];
const STORAGE_KEY = 'en_solution_zone';

function readStoredZone(): UiZone {
  try {
    const v = sessionStorage.getItem(STORAGE_KEY) as UiZone | null;
    if (v && SOLUTION_ZONES.includes(v)) return v;
  } catch {}
  return 'shop';
}

type ZoneCtx = { zone: UiZone; setSolutionZone: (z: UiZone) => void };

const ZoneContext = createContext<ZoneCtx>({ zone: 'shop', setSolutionZone: () => {} });

export function ZoneProvider({ children }: { children: ReactNode }) {
  const [zone, setZone] = useState<UiZone>(readStoredZone);
  const setSolutionZone = (z: UiZone) => {
    setZone(z);
    try { sessionStorage.setItem(STORAGE_KEY, z); } catch {}
  };
  return <ZoneContext.Provider value={{ zone, setSolutionZone }}>{children}</ZoneContext.Provider>;
}

export function useZoneContext() {
  return useContext(ZoneContext);
}
