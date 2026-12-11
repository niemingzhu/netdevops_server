import { useAuthStore } from '@/stores/useAuthStore';

export function usePermission() {
  const user = useAuthStore((s) => s.user);
  const hasPermission = useAuthStore((s) => s.hasPermission);

  return {
    user,
    isSuperuser: Boolean(user?.is_superuser),
    hasPermission,
  };
}
