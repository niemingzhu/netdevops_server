import { useEffect, useState, type ReactNode } from 'react';
import { Navigate, useLocation } from 'react-router-dom';
import { Spin } from 'antd';
import { authApi } from '@/api/auth';
import { refreshSessionAccessToken } from '@/api/client';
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
  const sessionChecked = useAuthStore((s) => s.sessionChecked);
  const setUser = useAuthStore((s) => s.setUser);
  const setSessionChecked = useAuthStore((s) => s.setSessionChecked);
  const clearAuth = useAuthStore((s) => s.clearAuth);
  const hasPermission = useAuthStore((s) => s.hasPermission);

  const [bootstrapping, setBootstrapping] = useState(false);

  useEffect(() => {
    let active = true;

    async function bootstrapSession() {
      // 页面刷新后内存中的 accessToken 为空，尝试通过 HttpOnly Refresh Cookie 静默恢复会话
      if (!accessToken && !sessionChecked) {
        setBootstrapping(true);
        try {
          await refreshSessionAccessToken();
          const profile = await authApi.getMe();
          if (active) {
            setUser(profile);
          }
        } catch {
          if (active) {
            clearAuth();
          }
        } finally {
          if (active) {
            setSessionChecked(true);
            setBootstrapping(false);
          }
        }
        return;
      }

      if (accessToken && !user) {
        setBootstrapping(true);
        try {
          const profile = await authApi.getMe();
          if (active) setUser(profile);
        } catch {
          if (active) clearAuth();
        } finally {
          if (active) setBootstrapping(false);
        }
      }
    }

    void bootstrapSession();

    return () => {
      active = false;
    };
  }, [accessToken, user, sessionChecked, setUser, setSessionChecked, clearAuth]);

  if (!sessionChecked || bootstrapping) {
    return (
      <div
        style={{
          height: '100vh',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
        }}
      >
        <Spin size="large" tip="正在恢复安全会话与权限..." />
      </div>
    );
  }

  if (!accessToken) {
    const redirect = encodeURIComponent(location.pathname + location.search);
    return <Navigate to={`/login?redirect=${redirect}`} replace />;
  }

  if (!user) {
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
