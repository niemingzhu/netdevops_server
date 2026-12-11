import { useEffect, useState, type ReactNode } from 'react';
import { Navigate, useLocation } from 'react-router-dom';
import { Spin } from 'antd';
import { authApi } from '@/api/auth';
import { useAuthStore } from '@/stores/useAuthStore';

interface RouteGuardProps {
  children: ReactNode;
  permission?: string | string[];
  requireAll?: boolean;
}

export function RouteGuard({ children, permission, requireAll = true }: RouteGuardProps) {
  const location = useLocation();
  const accessToken = useAuthStore((s) => s.accessToken);
  const user = useAuthStore((s) => s.user);
  const setUser = useAuthStore((s) => s.setUser);
  const clearAuth = useAuthStore((s) => s.clearAuth);
  const hasPermission = useAuthStore((s) => s.hasPermission);

  const [loadingProfile, setLoadingProfile] = useState(false);

  useEffect(() => {
    let active = true;
    if (accessToken && !user) {
      setLoadingProfile(true);
      authApi
        .getMe()
        .then((profile) => {
          if (active) setUser(profile);
        })
        .catch(() => {
          if (active) clearAuth();
        })
        .finally(() => {
          if (active) setLoadingProfile(false);
        });
    }
    return () => {
      active = false;
    };
  }, [accessToken, user, setUser, clearAuth]);

  if (!accessToken) {
    const redirect = encodeURIComponent(location.pathname + location.search);
    return <Navigate to={`/login?redirect=${redirect}`} replace />;
  }

  if (loadingProfile || !user) {
    return (
      <div
        style={{
          height: '100vh',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
        }}
      >
        <Spin size="large" tip="正在加载用户权限..." />
      </div>
    );
  }

  if (permission && !hasPermission(permission, requireAll)) {
    return <Navigate to="/403" replace />;
  }

  return <>{children}</>;
}
