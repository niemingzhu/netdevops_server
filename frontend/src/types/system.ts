export interface PermissionItem {
  id: number;
  parent_id: number | null;
  code: string;
  name: string;
  perm_type: string;
  route_path: string | null;
  api_method: string | null;
  api_path: string | null;
  sort_order: number;
}

export interface RoleBrief {
  id: number;
  code: string;
  name: string;
  is_active: boolean;
}

export interface RoleItem {
  id: number;
  code: string;
  name: string;
  description: string | null;
  is_builtin: boolean;
  is_active: boolean;
  permissions: PermissionItem[];
  created_at: string;
  updated_at: string;
}

export interface RoleCreate {
  code: string;
  name: string;
  description?: string | null;
  is_active?: boolean;
  permission_ids: number[];
}

export interface RoleUpdate {
  name?: string;
  description?: string | null;
  is_active?: boolean;
  permission_ids?: number[];
}

export interface UserItem {
  id: number;
  username: string;
  real_name: string;
  email: string | null;
  phone: string | null;
  department_id: number | null;
  is_active: boolean;
  is_superuser: boolean;
  last_login_at: string | null;
  roles: RoleBrief[];
  created_at: string;
  updated_at: string;
}

export interface UserCreate {
  username: string;
  password: string;
  real_name: string;
  email?: string | null;
  phone?: string | null;
  department_id?: number | null;
  is_active?: boolean;
  role_ids: number[];
}

export interface UserUpdate {
  real_name?: string;
  email?: string | null;
  phone?: string | null;
  department_id?: number | null;
  is_active?: boolean;
  role_ids?: number[];
}

export interface DictionaryRecord {
  id: number;
  dict_type: string;
  dict_code: string;
  dict_label: string;
  tag_color: string | null;
  extra_meta: Record<string, unknown> | null;
  sort_order: number;
  is_default: boolean;
  is_active: boolean;
  description: string | null;
  created_at: string;
  updated_at: string;
}

export interface DictionaryCreate {
  dict_type: string;
  dict_code: string;
  dict_label: string;
  tag_color?: string | null;
  extra_meta?: Record<string, unknown> | null;
  sort_order?: number;
  is_default?: boolean;
  is_active?: boolean;
  description?: string | null;
}

export interface DictionaryUpdate {
  dict_label?: string;
  tag_color?: string | null;
  extra_meta?: Record<string, unknown> | null;
  sort_order?: number;
  is_default?: boolean;
  is_active?: boolean;
  description?: string | null;
}

export interface SiteRecord {
  id: number;
  code: string;
  name: string;
  region: string | null;
  address: string | null;
  contact_person: string | null;
  contact_phone: string | null;
  is_active: boolean;
  description: string | null;
  created_at: string;
  updated_at: string;
}

export interface SiteCreate {
  code: string;
  name: string;
  region?: string | null;
  address?: string | null;
  contact_person?: string | null;
  contact_phone?: string | null;
  is_active?: boolean;
  description?: string | null;
}

export interface SiteUpdate {
  name?: string;
  region?: string | null;
  address?: string | null;
  contact_person?: string | null;
  contact_phone?: string | null;
  is_active?: boolean;
  description?: string | null;
}

export interface DepartmentRecord {
  id: number;
  parent_id: number | null;
  code: string;
  name: string;
  leader: string | null;
  sort_order: number;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface DepartmentCreate {
  parent_id?: number | null;
  code: string;
  name: string;
  leader?: string | null;
  sort_order?: number;
  is_active?: boolean;
}

export interface DepartmentUpdate {
  parent_id?: number | null;
  name?: string;
  leader?: string | null;
  sort_order?: number;
  is_active?: boolean;
}
