import { create } from 'zustand';
import { persist } from 'zustand/middleware';
import type { CurrentUser, TokenResponse } from '@/types/auth';

interface AuthState {
  accessToken: string | null;
  refreshToken: string | null;
  user: CurrentUser | null;
  setTokens: (tokens: Pick<TokenResponse, 'access_token' | 'refresh_token'>) => void;
  setUser: (user: CurrentUser | null) => void;
  clearAuth: () => void;
  hasPermission: (code?: string | string[], requireAll?: boolean) => boolean;
}

export const useAuthStore = create<AuthState>()(
  persist(
    (set, get) => ({
      accessToken: null,
      refreshToken: null,
      user: null,

      setTokens: (tokens) =>
        set({
          accessToken: tokens.access_token,
          refreshToken: tokens.refresh_token,
        }),

      setUser: (user) => set({ user }),

      clearAuth: () =>
        set({
          accessToken: null,
          refreshToken: null,
          user: null,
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
    }),
    {
      name: 'netops-auth-storage',
      partialize: (state) => ({
        accessToken: state.accessToken,
        refreshToken: state.refreshToken,
        user: state.user,
      }),
    },
  ),
);
