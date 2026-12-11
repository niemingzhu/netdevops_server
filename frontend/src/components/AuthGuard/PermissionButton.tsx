import { Button, type ButtonProps } from 'antd';
import { usePermission } from '@/hooks/usePermission';

interface PermissionButtonProps extends ButtonProps {
  permission: string | string[];
  requireAll?: boolean;
  hideWhenDenied?: boolean;
}

export function PermissionButton({
  permission,
  requireAll = true,
  hideWhenDenied = true,
  disabled,
  ...rest
}: PermissionButtonProps) {
  const { hasPermission } = usePermission();
  const allowed = hasPermission(permission, requireAll);

  if (!allowed && hideWhenDenied) {
    return null;
  }

  return <Button {...rest} disabled={disabled || !allowed} />;
}
