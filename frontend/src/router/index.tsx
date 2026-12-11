import { lazy, Suspense, type ReactNode } from 'react';
import { createBrowserRouter, Navigate } from 'react-router-dom';
import { Spin } from 'antd';
import { RouteGuard } from '@/components/AuthGuard/RouteGuard';
import { BasicLayout } from '@/layouts/BasicLayout';

const LoginPage = lazy(() => import('@/pages/login'));
const DashboardPage = lazy(() => import('@/pages/dashboard'));
const DevicesPage = lazy(() => import('@/pages/assets/devices'));
const CredentialsPage = lazy(() => import('@/pages/assets/credentials'));
const AssetChangeHistoryPage = lazy(() => import('@/pages/assets/change-history'));
const DeviceCollectionPage = lazy(() => import('@/pages/operations/device-collection'));
const UsersPage = lazy(() => import('@/pages/system/users'));
const RolesPage = lazy(() => import('@/pages/system/roles'));
const DictionariesPage = lazy(() => import('@/pages/system/dictionaries'));
const SitesPage = lazy(() => import('@/pages/system/sites'));
const DepartmentsPage = lazy(() => import('@/pages/system/departments'));
const AuditLogsPage = lazy(() => import('@/pages/system/audit-logs'));
const ForbiddenPage = lazy(() => import('@/pages/exception/ForbiddenPage'));
const NotFoundPage = lazy(() => import('@/pages/exception/NotFoundPage'));

function withSuspense(node: ReactNode) {
  return (
    <Suspense
      fallback={
        <div style={{ display: 'flex', justifyContent: 'center', padding: 64 }}>
          <Spin size="large" />
        </div>
      }
    >
      {node}
    </Suspense>
  );
}

export const router = createBrowserRouter([
  {
    path: '/login',
    element: withSuspense(<LoginPage />),
  },
  {
    path: '/403',
    element: withSuspense(<ForbiddenPage />),
  },
  {
    path: '/',
    element: (
      <RouteGuard>
        <BasicLayout />
      </RouteGuard>
    ),
    children: [
      {
        index: true,
        element: <Navigate to="/dashboard" replace />,
      },
      {
        path: 'dashboard',
        element: (
          <RouteGuard permission="dashboard:view">
            {withSuspense(<DashboardPage />)}
          </RouteGuard>
        ),
      },
      {
        path: 'assets/devices',
        element: (
          <RouteGuard permission="device:read">
            {withSuspense(<DevicesPage />)}
          </RouteGuard>
        ),
      },
      {
        path: 'assets/credentials',
        element: (
          <RouteGuard permission="credential:manage">
            {withSuspense(<CredentialsPage />)}
          </RouteGuard>
        ),
      },
      {
        path: 'assets/change-history',
        element: (
          <RouteGuard permission="log:read">
            {withSuspense(<AssetChangeHistoryPage />)}
          </RouteGuard>
        ),
      },
      {
        path: 'operations/device-collection',
        element: (
          <RouteGuard permission="device_collection:read">
            {withSuspense(<DeviceCollectionPage />)}
          </RouteGuard>
        ),
      },
      {
        path: 'system/users',
        element: (
          <RouteGuard permission="user:manage">
            {withSuspense(<UsersPage />)}
          </RouteGuard>
        ),
      },
      {
        path: 'system/roles',
        element: (
          <RouteGuard permission="role:manage">
            {withSuspense(<RolesPage />)}
          </RouteGuard>
        ),
      },
      {
        path: 'system/dictionaries',
        element: (
          <RouteGuard permission="dict:manage">
            {withSuspense(<DictionariesPage />)}
          </RouteGuard>
        ),
      },
      {
        path: 'system/sites',
        element: (
          <RouteGuard permission="org:manage">
            {withSuspense(<SitesPage />)}
          </RouteGuard>
        ),
      },
      {
        path: 'system/departments',
        element: (
          <RouteGuard permission="org:manage">
            {withSuspense(<DepartmentsPage />)}
          </RouteGuard>
        ),
      },
      {
        path: 'system/audit-logs',
        element: (
          <RouteGuard permission="log:read">
            {withSuspense(<AuditLogsPage />)}
          </RouteGuard>
        ),
      },
    ],
  },
  {
    path: '*',
    element: withSuspense(<NotFoundPage />),
  },
]);
