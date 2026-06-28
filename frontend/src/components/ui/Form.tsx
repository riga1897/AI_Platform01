import { ReactNode, InputHTMLAttributes, SelectHTMLAttributes, TextareaHTMLAttributes } from 'react';

interface FieldProps {
  label: string;
  error?: string;
  required?: boolean;
  children: ReactNode;
}

export function FormField({ label, error, required, children }: FieldProps) {
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 5 }}>
      <label style={{ fontSize: 13, fontWeight: 600, color: '#475569' }}>
        {label}
        {required && <span style={{ color: '#ef4444', marginLeft: 3 }}>*</span>}
      </label>
      {children}
      {error && <span style={{ fontSize: 12, color: '#ef4444' }}>{error}</span>}
    </div>
  );
}

const inputBase: React.CSSProperties = {
  padding: '9px 12px',
  border: '1.5px solid #e2e8f0',
  borderRadius: 7,
  fontSize: 13,
  color: '#1e293b',
  outline: 'none',
  background: '#fff',
  width: '100%',
  transition: 'border-color 0.15s',
};

export function Input({ style, ...props }: InputHTMLAttributes<HTMLInputElement>) {
  return <input style={{ ...inputBase, ...style }} {...props} />;
}

export function Select({ style, children, ...props }: SelectHTMLAttributes<HTMLSelectElement>) {
  return (
    <select style={{ ...inputBase, ...style }} {...props}>
      {children}
    </select>
  );
}

export function Textarea({ style, ...props }: TextareaHTMLAttributes<HTMLTextAreaElement>) {
  return (
    <textarea
      style={{ ...inputBase, resize: 'vertical', minHeight: 80, ...style }}
      {...props}
    />
  );
}
