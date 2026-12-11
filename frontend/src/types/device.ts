export interface NetworkDevice {
  id: number;
  hostname: string;
  management_ip: string;
  vendor: string;
  model: string;
  device_type: string;
  device_role: string | null;
  site_id: number | null;
  site: string | null;
  region: string | null;
  building: string | null;
  room: string | null;
  rack: string | null;
  rack_position: string | null;
  serial_number: string | null;
  software_version: string | null;
  hardware_version: string | null;
  management_protocol: string;
  management_port: number;
  automation_platform: string | null;
  collection_method?: string;
  credential_id: number | null;
  status: string;
  online_status: string;
  cpu_usage: number | null;
  memory_usage: number | null;
  last_collection_at: string | null;
  last_seen_at: string | null;
  collection_status: 'success' | 'failed' | 'partial' | 'never';
  collection_error: string | null;
  field_sources?: Record<string, string>;
  purchase_date: string | null;
  warranty_expiry_date: string | null;
  responsible_person: string | null;
  department_id: number | null;
  department: string | null;
  description: string | null;
  extra_data: Record<string, unknown>;
  version: number;
  created_at: string;
  updated_at: string;
}

export interface NetworkDeviceCreate {
  hostname: string;
  management_ip: string;
  vendor: string;
  model: string;
  device_type: string;
  device_role?: string | null;
  site_id?: number | null;
  site?: string | null;
  region?: string | null;
  building?: string | null;
  room?: string | null;
  rack?: string | null;
  rack_position?: string | null;
  serial_number?: string | null;
  software_version?: string | null;
  hardware_version?: string | null;
  management_protocol?: string;
  management_port?: number;
  automation_platform?: string | null;
  collection_method?: string;
  credential_id?: number | null;
  status?: string;
  online_status?: string;
  purchase_date?: string | null;
  warranty_expiry_date?: string | null;
  responsible_person?: string | null;
  department_id?: number | null;
  department?: string | null;
  description?: string | null;
  change_reason?: string | null;
}

export interface NetworkDeviceUpdate extends Partial<NetworkDeviceCreate> {
  version: number;
}

export interface DeviceListParams {
  keyword?: string;
  hostname?: string;
  management_ip?: string;
  vendor?: string;
  model?: string;
  device_type?: string;
  device_role?: string;
  site?: string;
  site_id?: number;
  region?: string;
  department?: string;
  department_id?: number;
  status?: string;
  online_status?: string;
  responsible_person?: string;
  created_from?: string;
  created_to?: string;
  sort_by?: string;
  sort_order?: 'asc' | 'desc';
  page?: number;
  page_size?: number;
}

export interface BatchDeleteRequest {
  device_ids: number[];
  reason?: string;
}

export interface BatchDeleteResponse {
  deleted_count: number;
  deleted_ids: number[];
  not_found_ids: number[];
}

export interface ImportRowError {
  row: number;
  hostname: string | null;
  management_ip: string | null;
  field: string;
  error_type: 'validation' | 'file_duplicate' | 'db_duplicate';
  message: string;
}

export interface ImportPreviewResponse {
  task_no: string;
  file_name: string;
  total_rows: number;
  valid_rows: number;
  duplicate_rows: number;
  invalid_rows: number;
  can_confirm: boolean;
  errors: ImportRowError[];
  preview_items: Record<string, unknown>[];
}

export interface ImportConfirmRequest {
  task_no: string;
  duplicate_strategy: 'skip' | 'update' | 'reject';
  change_reason?: string;
}

export interface ImportConfirmResponse {
  task_no: string;
  status: string;
  import_mode: string;
  total_rows: number;
  created_rows: number;
  updated_rows: number;
  skipped_rows: number;
  failed_rows: number;
  has_error_report: boolean;
  errors: ImportRowError[];
}

export interface ImportTaskItem {
  id: number;
  task_no: string;
  file_name: string;
  file_size: number;
  import_mode: string;
  status: 'pending' | 'previewed' | 'processing' | 'completed' | 'failed' | 'expired';
  total_rows: number;
  success_rows: number;
  failed_rows: number;
  error_details: ImportRowError[] | null;
  operator_id: number | null;
  operator_name: string;
  started_at: string | null;
  finished_at: string | null;
  created_at: string;
}

export interface DictionaryItem {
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
}

export interface SiteItem {
  id: number;
  code: string;
  name: string;
  region: string | null;
  address: string | null;
  is_active: boolean;
}

export interface DepartmentItem {
  id: number;
  parent_id: number | null;
  code: string;
  name: string;
  leader: string | null;
  is_active: boolean;
}

export interface CredentialItem {
  id: number;
  name: string;
  auth_type: string;
  username: string | null;
  has_password: boolean;
  has_enable_secret: boolean;
  has_ssh_private_key: boolean;
  has_snmp_community: boolean;
  has_snmp_v3_auth: boolean;
}
