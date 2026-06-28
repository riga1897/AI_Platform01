import type { CSSProperties } from 'react';
import { NavLink, Outlet } from 'react-router-dom';

const tab: CSSProperties = {
  padding: '8px 14px',
  borderRadius: 8,
  textDecoration: 'none',
  color: '#475569',
  fontSize: 13,
  fontWeight: 600,
};
const tabActive: CSSProperties = {
  ...tab,
  background: '#ede9fe',
  color: '#5b21b6',
};

export default function PlatformShell() {
  return (
    <div>
      <div
        style={{
          display: 'flex',
          flexWrap: 'wrap',
          gap: 8,
          padding: '12px 14px 16px',
          borderBottom: '1px solid #e9d5ff',
          marginBottom: 20,
          background: 'linear-gradient(180deg, #faf5ff 0%, #ffffff 100%)',
          borderRadius: '12px 12px 0 0',
          border: '1px solid #ede9fe',
          borderBottomWidth: 1,
        }}
      >
        <NavLink to="/platform" end style={({ isActive }) => (isActive ? tabActive : tab)}>
          Обзор
        </NavLink>
        <NavLink to="/platform/tenants" style={({ isActive }) => (isActive ? tabActive : tab)}>
          Клиенты платформы
        </NavLink>
        <NavLink to="/platform/modules" style={({ isActive }) => (isActive ? tabActive : tab)}>
          Модули
        </NavLink>
        <NavLink to="/platform/billing" style={({ isActive }) => (isActive ? tabActive : tab)}>
          Оплата и тарифы
        </NavLink>
        <NavLink to="/platform/branding" style={({ isActive }) => (isActive ? tabActive : tab)}>
          Брендирование
        </NavLink>
        <NavLink to="/platform/usage" style={({ isActive }) => (isActive ? tabActive : tab)}>
          Использование
        </NavLink>
      </div>
      <Outlet />
    </div>
  );
}
