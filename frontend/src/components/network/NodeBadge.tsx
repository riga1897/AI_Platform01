import type { CSSProperties } from 'react';

export type NodeType = 'FACTORY' | 'RETAIL_NETWORK' | 'INDIVIDUAL_ENTREPRENEUR' | string;

export const NODE_TYPE_LABELS: Record<string, string> = {
  FACTORY: 'Завод',
  RETAIL_NETWORK: 'Розничная сеть',
  INDIVIDUAL_ENTREPRENEUR: 'ИП',
};

export const NODE_TYPE_SHORT: Record<string, string> = {
  FACTORY: 'Завод',
  RETAIL_NETWORK: 'Сеть',
  INDIVIDUAL_ENTREPRENEUR: 'ИП',
};

const TYPE_COLORS: Record<string, { bg: string; fg: string; border: string }> = {
  FACTORY: { bg: '#eef2ff', fg: '#4338ca', border: '#c7d2fe' },
  RETAIL_NETWORK: { bg: '#ecfeff', fg: '#0e7490', border: '#a5f3fc' },
  INDIVIDUAL_ENTREPRENEUR: { bg: '#fef3c7', fg: '#92400e', border: '#fde68a' },
};

const LEVEL_COLORS: Record<number, { bg: string; fg: string }> = {
  0: { bg: '#eef2ff', fg: '#4338ca' },
  1: { bg: '#ecfeff', fg: '#0e7490' },
  2: { bg: '#fef3c7', fg: '#92400e' },
};

interface NodeTypeBadgeProps {
  nodeType: NodeType;
  short?: boolean;
  style?: CSSProperties;
}

export function NodeTypeBadge({ nodeType, short, style }: NodeTypeBadgeProps) {
  const c = TYPE_COLORS[nodeType] ?? { bg: '#f1f5f9', fg: '#475569', border: '#e2e8f0' };
  const label = (short ? NODE_TYPE_SHORT[nodeType] : NODE_TYPE_LABELS[nodeType]) ?? nodeType;
  return (
    <span
      style={{
        display: 'inline-block',
        fontSize: 11,
        fontWeight: 600,
        background: c.bg,
        color: c.fg,
        border: `1px solid ${c.border}`,
        borderRadius: 4,
        padding: '1px 7px',
        whiteSpace: 'nowrap',
        ...style,
      }}
    >
      {label}
    </span>
  );
}

interface LevelBadgeProps {
  level: number;
  style?: CSSProperties;
}

export function LevelBadge({ level, style }: LevelBadgeProps) {
  const c = LEVEL_COLORS[level] ?? { bg: '#f1f5f9', fg: '#475569' };
  return (
    <span
      style={{
        display: 'inline-block',
        fontSize: 10,
        fontWeight: 700,
        background: c.bg,
        color: c.fg,
        borderRadius: 4,
        padding: '1px 6px',
        letterSpacing: '0.04em',
        ...style,
      }}
      title={`Уровень иерархии: ${level}`}
    >
      L{level}
    </span>
  );
}

export interface SupplierChainNode {
  id: number;
  name: string;
  node_type: string;
  hierarchy_level: number;
}

interface SupplierChainProps {
  chain: SupplierChainNode[];
  current?: { name: string; node_type?: string } | null;
  onNodeClick?: (id: number) => void;
  compact?: boolean;
}

export function SupplierChain({ chain, current, onNodeClick, compact }: SupplierChainProps) {
  if (!chain || chain.length === 0) {
    if (!current) return null;
    return (
      <div style={{ fontSize: 11, color: '#94a3b8', fontStyle: 'italic' }}>
        Нет поставщиков (корневой узел)
      </div>
    );
  }
  return (
    <div
      style={{
        display: 'flex',
        flexWrap: 'wrap',
        gap: 4,
        alignItems: 'center',
        fontSize: compact ? 11 : 12,
        color: '#475569',
        lineHeight: 1.6,
      }}
    >
      {chain.map((n, i) => (
        <span key={n.id} style={{ display: 'inline-flex', alignItems: 'center', gap: 4 }}>
          {onNodeClick ? (
            <button
              type="button"
              onClick={() => onNodeClick(n.id)}
              style={{
                background: 'transparent',
                border: 'none',
                padding: 0,
                color: '#2563eb',
                cursor: 'pointer',
                fontWeight: 600,
                fontSize: 'inherit',
                textDecoration: 'underline',
                textUnderlineOffset: 2,
              }}
              title={NODE_TYPE_LABELS[n.node_type] ?? n.node_type}
            >
              {n.name}
            </button>
          ) : (
            <span style={{ fontWeight: 600 }}>{n.name}</span>
          )}
          <span style={{ color: '#cbd5e1' }}>›</span>
        </span>
      ))}
      {current && (
        <span style={{ fontWeight: 700, color: '#1e293b' }}>{current.name}</span>
      )}
    </div>
  );
}
