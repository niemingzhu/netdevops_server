import { create } from 'zustand';
import type { CurrentUser, TokenResponse } from '@/types/auth';

// 清理历史版本遗留在 localStorage 中的明文 Token，降低 XSS 窃取风险
if (typeof window !== 'undefined') {
  try {
    window.localStorage.removeItem('netops-auth-storage');
  } catch {
    // 忽略受限环境下的存储访问异常
  }
}

interface AuthState {
  /** 短期 Access Token 仅保存在内存中，不写入 localStorage */
  accessToken: string | null;
  user: CurrentUser | null;
  /** 是否已完成首次页面加载时的 HttpOnly Cookie 静默会话恢复 */
  sessionChecked: boolean;
  setAccessToken: (token: string | null) => void;
  setTokens: (tokens: Pick<TokenResponse, 'access_token'>) => void;
  setUser: (user: CurrentUser | null) => void;
  setSessionChecked: (checked: boolean) => void;
  clearAuth: () => void;
  hasPermission: (code?: string | string[], requireAll?: boolean) => boolean;
}

export const useAuthStore = create<AuthState>()((set, get) => ({
  accessToken: null,
  user: null,
  sessionChecked: false,

  setAccessToken: (token) =>
    set({
      accessToken: token,
      sessionChecked: true,
    }),

  setTokens: (tokens) =>
    set({
      accessToken: tokens.access_token,
      sessionChecked: true,
    }),

  setUser: (user) => set({ user }),

  setSessionChecked: (checked) => set({ sessionChecked: checked }),

  clearAuth: () =>
    set({
      accessToken: null,
      user: null,
      sessionChecked: true,
    }),

  hasPermission: (code, requireAll = true) => {
    if (!code || (Array.isArray(code) && code.length === 0)) {
      return true;
    }
    const user = get().user;
    if (!user) return false;
    if (user.is_superuser) return true;

    const perms = new Set(user.permissions || []);
    const required = Array.isArray(code) ? code : [code];
    return requireAll
      ? required.every((c) => perms.has(c))
      : required.some((c) => perms.has(c));
  },
}));
