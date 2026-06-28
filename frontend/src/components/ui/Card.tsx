import { ReactNode, CSSProperties } from 'react';

interface CardProps {
  title?: string;
  subtitle?: string;
  children: ReactNode;
  style?: CSSProperties;
  actions?: ReactNode;
}

export function Card({ title, subtitle, children, style, actions }: CardProps) {
  return (
    <div
      style={{
        background: '#fff',
        border: '1px solid #e2e8f0',
        borderRadius: 10,
        boxShadow: '0 1px 3px rgba(0,0,0,0.06)',
        overflow: 'hidden',
        ...style,
      }}
    >
      {(title || actions) && (
        <div
          style={{
            padding: '16px 20px',
            borderBottom: '1px solid #f1f5f9',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            gap: 12,
          }}
        >
          <div>
            {title && (
              <div style={{ fontSize: 15, fontWeight: 700, color: '#1e293b' }}>{title}</div>
            )}
            {subtitle && (
              <div style={{ fontSize: 12, color: '#64748b', marginTop: 2 }}>{subtitle}</div>
            )}
          </div>
          {actions && <div style={{ flexShrink: 0 }}>{actions}</div>}
        </div>
      )}
      <div style={{ padding: '16px 20px' }}>{children}</div>
    </div>
  );
}

interface StatCardProps {
  label: string;
  value: string | number;
  change?: string;
  positive?: boolean;
  icon?: string;
}

export function StatCard({ label, value, change, positive, icon }: StatCardProps) {
  return (
    <div
      style={{
        background: '#fff',
        border: '1px solid #e2e8f0',
        borderRadius: 10,
        padding: '20px',
        boxShadow: '0 1px 3px rgba(0,0,0,0.06)',
      }}
    >
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start' }}>
        <div>
          <div style={{ fontSize: 12, color: '#64748b', fontWeight: 500, marginBottom: 6 }}>
            {label}
          </div>
          <div style={{ fontSize: 24, fontWeight: 700, color: '#1e293b' }}>{value}</div>
          {change && (
            <div
              style={{
                fontSize: 12,
                marginTop: 4,
                color: positive ? '#22c55e' : '#ef4444',
                fontWeight: 500,
              }}
            >
              {positive ? '▲' : '▼'} {change}
            </div>
          )}
        </div>
        {icon && (
          <div
            style={{
              width: 40,
              height: 40,
              background: '#eff6ff',
              borderRadius: 8,
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              fontSize: 20,
            }}
          >
            {icon}
          </div>
        )}
      </div>
    </div>
  );
}
