import type { ReactNode } from 'react';
import type { UiZone } from '../layouts/zoneTheme';
import { zoneHeroShellStyle, zoneHeroTokens } from '../layouts/zoneTheme';

type ZonePageHeroProps = {
  zone: UiZone;
  eyebrow?: string;
  title: string;
  subtitle?: string;
  children?: ReactNode;
};

export function ZonePageHero({ zone, eyebrow, title, subtitle, children }: ZonePageHeroProps) {
  const t = zoneHeroTokens(zone);
  return (
    <section style={zoneHeroShellStyle(zone)} aria-label={title}>
      {eyebrow && (
        <div
          style={{
            fontSize: 11,
            fontWeight: 700,
            letterSpacing: '0.08em',
            textTransform: 'uppercase',
            color: t.eyebrowColor,
            marginBottom: 8,
          }}
        >
          {eyebrow}
        </div>
      )}
      <h2
        style={{
          margin: '0 0 8px',
          fontSize: 22,
          fontWeight: 800,
          lineHeight: 1.25,
          color: t.titleColor,
        }}
      >
        {title}
      </h2>
      {subtitle && (
        <p style={{ margin: 0, maxWidth: 720, fontSize: 14, lineHeight: 1.55, color: t.subtitleColor }}>
          {subtitle}
        </p>
      )}
      {children ? (
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 10, alignItems: 'center', marginTop: 16 }}>
          {children}
        </div>
      ) : null}
    </section>
  );
}
