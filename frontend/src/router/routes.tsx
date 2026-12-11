import type { ReactNode } from 'react';
import {
  ApartmentOutlined,
  AuditOutlined,
  BookOutlined,
  CloudServerOutlined,
  DashboardOutlined,
  EnvironmentOutlined,
  HistoryOutlined,
  KeyOutlined,
  RadarChartOutlined,
  SafetyCertificateOutlined,
  TeamOutlined,
} from '@ant-design/icons';

export interface AppMenuItem {
  key: string;
  label: string;
  icon?: ReactNode;
  permission?: string | string[];
  isGroup?: boolean;
  children?: AppMenuItem[];
}

export const APP_MENU_ITEMS: AppMenuItem[] = [
  {
    key: 'group-overview',
    label: '全局总览',
    isGroup: true,
    children: [
      {
        key: '/dashboard',
        label: '资产统计仪表盘',
        icon: <DashboardOutlined />,
        permission: 'dashboard:view',
      },
    ],
  },
  {
    key: 'group-assets',
    label: '网络资产',
    isGroup: true,
    children: [
      {
        key: '/assets/devices',
        label: '网络设备台账',
        icon: <CloudServerOutlined />,
        permission: 'device:read',
      },
      {
        key: '/assets/credentials',
        label: '加密凭据模板',
        icon: <KeyOutlined />,
        permission: 'credential:manage',
      },
      {
        key: '/assets/change-history',
        label: '资产变更记录',
        icon: <HistoryOutlined />,
        permission: 'log:read',
      },
      {
        key: '/operations/device-collection',
        label: '自动采集与巡检',
        icon: <RadarChartOutlined />,
        permission: 'device_collection:read',
      },
    ],
  },
  {
    key: 'group-system',
    label: '系统配置',
    isGroup: true,
    children: [
      {
        key: '/system/users',
        label: '用户管理',
        icon: <TeamOutlined />,
        permission: 'user:manage',
      },
      {
        key: '/system/roles',
        label: '角色权限管理',
        icon: <SafetyCertificateOutlined />,
        permission: 'role:manage',
      },
      {
        key: '/system/dictionaries',
        label: '数据字典管理',
        icon: <BookOutlined />,
        permission: 'dict:manage',
      },
      {
        key: '/system/sites',
        label: '物理站点管理',
        icon: <EnvironmentOutlined />,
        permission: 'org:manage',
      },
      {
        key: '/system/departments',
        label: '部门组织管理',
        icon: <ApartmentOutlined />,
        permission: 'org:manage',
      },
    ],
  },
  {
    key: 'group-audit',
    label: '安全审计',
    isGroup: true,
    children: [
      {
        key: '/system/audit-logs',
        label: '操作审计日志',
        icon: <AuditOutlined />,
        permission: 'log:read',
      },
    ],
  },
];

export function findBreadcrumbTitles(pathname: string): string[] {
  const trail: string[] = [];

  function walk(items: AppMenuItem[], parents: string[]): boolean {
    for (const item of items) {
      const next = [...parents, item.label];
      if (item.key === pathname) {
        trail.push(...next);
        return true;
      }
      if (item.children && walk(item.children, next)) {
        return true;
      }
    }
    return false;
  }

  walk(APP_MENU_ITEMS, []);
  return trail.length > 0 ? trail : ['工作台'];
}
