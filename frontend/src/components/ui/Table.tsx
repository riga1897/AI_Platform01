import { ReactNode } from 'react';

export interface Column<T> {
  key: string;
  header: string;
  render?: (row: T) => ReactNode;
  width?: string | number;
}

interface TableProps<T extends object> {
  columns: Column<T>[];
  data: T[];
  keyField?: keyof T;
  loading?: boolean;
  emptyText?: string;
}

export function Table<T extends object>({
  columns,
  data,
  keyField = 'id' as keyof T,
  loading = false,
  emptyText = 'Нет данных',
}: TableProps<T>) {
  return (
    <div style={{ overflowX: 'auto', borderRadius: 10, border: '1px solid #e2e8f0' }}>
      <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 13 }}>
        <thead>
          <tr style={{ background: '#f8fafc' }}>
            {columns.map((col) => (
              <th
                key={col.key}
                style={{
                  padding: '10px 16px',
                  textAlign: 'left',
                  fontWeight: 600,
                  color: '#64748b',
                  borderBottom: '1px solid #e2e8f0',
                  width: col.width,
                  whiteSpace: 'nowrap',
                  fontSize: 12,
                  textTransform: 'uppercase',
                  letterSpacing: '0.04em',
                }}
              >
                {col.header}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {loading ? (
            <tr>
              <td
                colSpan={columns.length}
                style={{ padding: 32, textAlign: 'center', color: '#94a3b8' }}
              >
                Загрузка…
              </td>
            </tr>
          ) : data.length === 0 ? (
            <tr>
              <td
                colSpan={columns.length}
                style={{ padding: 32, textAlign: 'center', color: '#94a3b8' }}
              >
                {emptyText}
              </td>
            </tr>
          ) : (
            data.map((row, i) => {
              const key = row[keyField] !== undefined ? String(row[keyField]) : String(i);
              return (
                <tr
                  key={key}
                  style={{ borderBottom: '1px solid #f1f5f9', transition: 'background 0.1s' }}
                  onMouseEnter={(e) => (e.currentTarget.style.background = '#f8fafc')}
                  onMouseLeave={(e) => (e.currentTarget.style.background = '')}
                >
                  {columns.map((col) => (
                    <td key={col.key} style={{ padding: '10px 16px', color: '#334155', verticalAlign: 'middle' }}>
                      {col.render
                        ? col.render(row)
                        : String((row as Record<string, unknown>)[col.key] ?? '')}
                    </td>
                  ))}
                </tr>
              );
            })
          )}
        </tbody>
      </table>
    </div>
  );
}
