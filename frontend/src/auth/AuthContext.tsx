import { createContext, useContext, useState, useEffect, ReactNode } from 'react';
import api, { tokenStorage } from '../api/client';

interface User {
  pk: number;
  email: string;
  first_name: string;
  last_name: string;
  is_staff?: boolean;
  is_superuser?: boolean;
  account_type?: 'CUSTOMER' | 'B2B' | 'EMPLOYEE' | 'ADMIN' | null;
  is_admin?: boolean;
}

interface AuthContextValue {
  user: User | null;
  isLoading: boolean;
  login: (email: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [isLoading, setIsLoading] = useState(true);

  useEffect(() => {
    const token = tokenStorage.getAccess();
    if (!token) {
      setIsLoading(false);
      return;
    }
    api.get<User>('/auth/user/')
      .then((res) => setUser(res.data))
      .catch(() => tokenStorage.clear())
      .finally(() => setIsLoading(false));
  }, []);

  const login = async (email: string, password: string) => {
    const { data } = await api.post('/auth/login/', { email, password });
    const access: string = data.access_token ?? data.access;
    const refresh: string = data.refresh_token ?? data.refresh;
    tokenStorage.set(access, refresh);
    const me = await api.get<User>('/auth/user/');
    setUser(me.data);
  };

  const logout = async () => {
    try {
      const refresh = tokenStorage.getRefresh();
      if (refresh) {
        await api.post('/auth/logout/', { refresh });
      }
    } catch {
    } finally {
      tokenStorage.clear();
      setUser(null);
    }
  };

  return (
    <AuthContext.Provider value={{ user, isLoading, login, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used within AuthProvider');
  return ctx;
}
