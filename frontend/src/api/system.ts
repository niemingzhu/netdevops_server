import { apiClient, unwrapResponse } from '@/api/client';
import type { ApiResponse, PageResult } from '@/types/api';
import type {
  DepartmentCreate,
  DepartmentRecord,
  DepartmentUpdate,
  DictionaryCreate,
  DictionaryRecord,
  DictionaryUpdate,
  PermissionItem,
  RoleCreate,
  RoleItem,
  RoleUpdate,
  SiteCreate,
  SiteRecord,
  SiteUpdate,
  UserCreate,
  UserItem,
  UserUpdate,
} from '@/types/system';

export const usersApi = {
  list: (params: {
    keyword?: string;
    is_active?: boolean;
    role_code?: string;
    page?: number;
    page_size?: number;
  }) =>
    unwrapResponse(apiClient.get<ApiResponse<PageResult<UserItem>>>('/users', { params })),

  create: (payload: UserCreate) =>
    unwrapResponse(apiClient.post<ApiResponse<UserItem>>('/users', payload)),

  update: (userId: number, payload: UserUpdate) =>
    unwrapResponse(apiClient.put<ApiResponse<UserItem>>(`/users/${userId}`, payload)),

  updateStatus: (userId: number, isActive: boolean) =>
    unwrapResponse(
      apiClient.patch<ApiResponse<UserItem>>(`/users/${userId}/status`, { is_active: isActive }),
    ),

  resetPassword: (userId: number, newPassword: string) =>
    unwrapResponse(
      apiClient.put<ApiResponse<null>>(`/users/${userId}/reset-password`, {
        new_password: newPassword,
      }),
    ),
};

export const rolesApi = {
  listPermissions: () =>
    unwrapResponse(apiClient.get<ApiResponse<PermissionItem[]>>('/roles/permissions')),

  list: (params: {
    keyword?: string;
    is_active?: boolean;
    page?: number;
    page_size?: number;
  }) =>
    unwrapResponse(apiClient.get<ApiResponse<PageResult<RoleItem>>>('/roles', { params })),

  create: (payload: RoleCreate) =>
    unwrapResponse(apiClient.post<ApiResponse<RoleItem>>('/roles', payload)),

  update: (roleId: number, payload: RoleUpdate) =>
    unwrapResponse(apiClient.put<ApiResponse<RoleItem>>(`/roles/${roleId}`, payload)),

  assignPermissions: (roleId: number, permissionIds: number[]) =>
    unwrapResponse(
      apiClient.put<ApiResponse<RoleItem>>(`/roles/${roleId}/permissions`, {
        permission_ids: permissionIds,
      }),
    ),

  remove: (roleId: number) =>
    unwrapResponse(apiClient.delete<ApiResponse<null>>(`/roles/${roleId}`)),
};

export const dictionariesApi = {
  list: (params: {
    dict_type?: string;
    keyword?: string;
    is_active?: boolean;
    page?: number;
    page_size?: number;
  }) =>
    unwrapResponse(
      apiClient.get<ApiResponse<PageResult<DictionaryRecord>>>('/dictionaries', { params }),
    ),

  create: (payload: DictionaryCreate) =>
    unwrapResponse(apiClient.post<ApiResponse<DictionaryRecord>>('/dictionaries', payload)),

  update: (dictId: number, payload: DictionaryUpdate) =>
    unwrapResponse(
      apiClient.put<ApiResponse<DictionaryRecord>>(`/dictionaries/${dictId}`, payload),
    ),

  remove: (dictId: number) =>
    unwrapResponse(apiClient.delete<ApiResponse<null>>(`/dictionaries/${dictId}`)),
};

export const sitesApi = {
  list: (params: {
    keyword?: string;
    region?: string;
    is_active?: boolean;
    page?: number;
    page_size?: number;
  }) =>
    unwrapResponse(apiClient.get<ApiResponse<PageResult<SiteRecord>>>('/sites', { params })),

  create: (payload: SiteCreate) =>
    unwrapResponse(apiClient.post<ApiResponse<SiteRecord>>('/sites', payload)),

  update: (siteId: number, payload: SiteUpdate) =>
    unwrapResponse(apiClient.put<ApiResponse<SiteRecord>>(`/sites/${siteId}`, payload)),

  remove: (siteId: number) =>
    unwrapResponse(apiClient.delete<ApiResponse<null>>(`/sites/${siteId}`)),
};

export const departmentsApi = {
  list: (params: {
    keyword?: string;
    is_active?: boolean;
    page?: number;
    page_size?: number;
  }) =>
    unwrapResponse(
      apiClient.get<ApiResponse<PageResult<DepartmentRecord>>>('/departments', { params }),
    ),

  create: (payload: DepartmentCreate) =>
    unwrapResponse(apiClient.post<ApiResponse<DepartmentRecord>>('/departments', payload)),

  update: (deptId: number, payload: DepartmentUpdate) =>
    unwrapResponse(
      apiClient.put<ApiResponse<DepartmentRecord>>(`/departments/${deptId}`, payload),
    ),

  remove: (deptId: number) =>
    unwrapResponse(apiClient.delete<ApiResponse<null>>(`/departments/${deptId}`)),
};
