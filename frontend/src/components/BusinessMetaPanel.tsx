export interface BusinessMeta {
  detected_vertical: string;
  scenario_name: string;
  confidence_level: 'high' | 'medium' | 'low';
  coverage_score: number;
  available_domains: string[];
  missing_domains: string[];
  strict_vertical: boolean;
  critic_status: string;
  revision_attempted: boolean;
  procurement_ready: boolean;
  rfq_recommended: boolean;
  honesty_notice: string;
}

const CONFIDENCE_COLOR: Record<string, string> = {
  high: '#16a34a',
  medium: '#d97706',
  low: '#dc2626',
};

const CONFIDENCE_LABEL: Record<string, string> = {
  high: 'Высокая',
  medium: 'Средняя',
  low: 'Низкая',
};

function CoverageBar({ score }: { score: number }) {
  const pct = Math.round(score * 100);
  const color = pct >= 70 ? '#16a34a' : pct >= 40 ? '#d97706' : '#dc2626';
  return (
    <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
      <div
        style={{ flex: 1, height: 5, borderRadius: 3, background: '#e2e8f0', overflow: 'hidden' }}
        aria-label={`Покрытие инвентаря: ${pct}%`}
      >
        <div
          style={{ height: '100%', borderRadius: 3, background: color, width: `${pct}%`, transition: 'width 0.4s' }}
          data-testid="coverage-bar-fill"
        />
      </div>
      <span style={{ fontSize: 11, fontWeight: 700, color, minWidth: 30, textAlign: 'right' }}>
        {pct}%
      </span>
    </div>
  );
}

interface Props {
  meta: BusinessMeta;
}

export default function BusinessMetaPanel({ meta }: Props) {
  const confColor = CONFIDENCE_COLOR[meta.confidence_level] ?? '#94a3b8';
  const confLabel = CONFIDENCE_LABEL[meta.confidence_level] ?? meta.confidence_level;

  return (
    <div
      style={{
        marginTop: 8,
        borderTop: '1px solid #e2e8f0',
        paddingTop: 8,
        display: 'flex',
        flexDirection: 'column',
        gap: 6,
      }}
      data-testid="business-meta-panel"
    >
      {/* Row 1: vertical + confidence */}
      <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', alignItems: 'center' }}>
        <span
          style={{
            fontSize: 10,
            background: '#1e293b',
            color: '#e2e8f0',
            borderRadius: 4,
            padding: '2px 7px',
            fontWeight: 700,
            letterSpacing: '0.04em',
          }}
          data-testid="meta-vertical"
        >
          {meta.scenario_name}
        </span>
        <span
          style={{
            fontSize: 10,
            background: '#f1f5f9',
            color: confColor,
            borderRadius: 4,
            padding: '2px 7px',
            fontWeight: 700,
            border: `1px solid ${confColor}`,
          }}
          data-testid="meta-confidence"
        >
          Confidence: {confLabel}
        </span>
        {meta.critic_status === 'approve' && (
          <span style={{ fontSize: 10, color: '#16a34a', fontWeight: 600 }}>✓ Critic: OK</span>
        )}
        {meta.revision_attempted && (
          <span style={{ fontSize: 10, color: '#d97706', fontWeight: 600 }}>⟳ Пересобрано</span>
        )}
      </div>

      {/* Row 2: coverage bar */}
      <div>
        <div style={{ fontSize: 10, color: '#64748b', marginBottom: 3, fontWeight: 600 }}>
          Покрытие инвентаря
        </div>
        <CoverageBar score={meta.coverage_score} />
      </div>

      {/* Row 3: available domains */}
      {meta.available_domains.length > 0 && (
        <div style={{ display: 'flex', gap: 4, flexWrap: 'wrap' }}>
          {meta.available_domains.map((d) => (
            <span
              key={d}
              style={{
                fontSize: 9,
                background: '#dcfce7',
                color: '#166534',
                borderRadius: 3,
                padding: '1px 5px',
                fontWeight: 600,
              }}
              data-testid={`meta-available-${d}`}
            >
              ✓ {d}
            </span>
          ))}
        </div>
      )}

      {/* Row 4: missing domains — honesty-first */}
      {meta.missing_domains.length > 0 && (
        <div>
          <div style={{ fontSize: 10, color: '#dc2626', fontWeight: 600, marginBottom: 3 }}>
            ✗ Отсутствует в инвентаре
          </div>
          <div style={{ display: 'flex', gap: 4, flexWrap: 'wrap' }}>
            {meta.missing_domains.map((d) => (
              <span
                key={d}
                style={{
                  fontSize: 9,
                  background: '#fee2e2',
                  color: '#991b1b',
                  borderRadius: 3,
                  padding: '1px 5px',
                  fontWeight: 600,
                }}
                data-testid={`meta-missing-${d}`}
              >
                ✗ {d}
              </span>
            ))}
          </div>
        </div>
      )}

      {/* Row 5: procurement + RFQ badges */}
      <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
        <span
          style={{
            fontSize: 10,
            padding: '2px 7px',
            borderRadius: 4,
            fontWeight: 600,
            background: meta.procurement_ready ? '#dcfce7' : '#fee2e2',
            color: meta.procurement_ready ? '#166534' : '#991b1b',
          }}
          data-testid="meta-procurement-ready"
        >
          {meta.procurement_ready ? '✓ Закупка готова' : '✗ Закупка не готова'}
        </span>
        {meta.rfq_recommended && (
          <span
            style={{
              fontSize: 10,
              padding: '2px 7px',
              borderRadius: 4,
              fontWeight: 600,
              background: '#eff6ff',
              color: '#1d4ed8',
            }}
            data-testid="meta-rfq-recommended"
          >
            ☑ RFQ рекомендован
          </span>
        )}
      </div>

      {/* Row 6: honesty notice (only when coverage is low) */}
      {meta.coverage_score < 0.7 && meta.honesty_notice && (
        <div
          style={{
            fontSize: 10,
            color: '#92400e',
            background: '#fffbeb',
            borderRadius: 4,
            padding: '5px 8px',
            lineHeight: 1.4,
            borderLeft: '2px solid #d97706',
          }}
          data-testid="meta-honesty-notice"
        >
          {meta.honesty_notice}
        </div>
      )}
    </div>
  );
}
