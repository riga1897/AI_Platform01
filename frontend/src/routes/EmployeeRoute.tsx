import { ReactNode } from 'react';
import { Navigate } from 'react-router-dom';
import { useAuth } from '../auth/AuthContext';
import { isUserAdminOrEmployee } from '../layouts/navHelpers';

interface Props {
  children: ReactNode;
}

export default function EmployeeRoute({ children }: Props) {
  const { user, isLoading } = useAuth();
  if (isLoading) {
    return (
      <div style={{ padding: 32, fontSize: 14, color: '#64748b' }}>Загрузка…</div>
    );
  }
  if (!user) {
    return <Navigate to="/login" replace />;
  }
  if (!isUserAdminOrEmployee(user)) {
    return (
      <div
        role="alert"
        style={{
          padding: 32,
          textAlign: 'center',
          color: '#b91c1c',
          fontSize: 14,
          fontWeight: 600,
        }}
      >
        403 — доступ только для администраторов и сотрудников.
      </div>
    );
  }
  return <>{children}</>;
}
