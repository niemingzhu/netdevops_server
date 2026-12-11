export type CollectionMethod = 'auto' | 'netmiko_textfsm' | 'snmp_v2c' | 'snmp_v3';
export type CollectionJobStatus =
  | 'pending'
  | 'running'
  | 'success'
  | 'partial'
  | 'failed'
  | 'cancelled';

export const METRIC_THRESHOLDS = {
  warn: 60,
  critical: 80,
  colors: {
    normal: '#52c41a',
    warn: '#faad14',
    critical: '#ff4d4f',
  },
} as const;

export function getMetricColor(value: number | null | undefined): string {
  if (value === null || value === undefined) return '#d9d9d9';
  if (value >= METRIC_THRESHOLDS.critical) return METRIC_THRESHOLDS.colors.critical;
  if (value >= METRIC_THRESHOLDS.warn) return METRIC_THRESHOLDS.colors.warn;
  return METRIC_THRESHOLDS.colors.normal;
}

export interface CollectionOverview {
  total_devices: number;
  online_devices: number;
  offline_devices: number;
  unknown_devices: number;
  last_success_devices: number;
  last_failed_devices: number;
  never_collected_devices: number;
  high_cpu_devices: number;
  high_memory_devices: number;
  running_jobs: number;
  enabled_schedules: number;
  cpu_warn_threshold: number;
  cpu_critical_threshold: number;
  mem_warn_threshold: number;
  mem_critical_threshold: number;
}

export interface CollectionJob {
  id: number;
  task_id: string;
  task_name: string;
  task_type: 'single' | 'batch' | 'all' | 'scheduled';
  collection_method: CollectionMethod;
  scope_summary: string | null;
  status: CollectionJobStatus;
  total_count: number;
  pending_count: number;
  running_count: number;
  success_count: number;
  failed_count: number;
  progress: number;
  schedule_id: number | null;
  created_by: number | null;
  created_by_name: string;
  started_at: string | null;
  finished_at: string | null;
  error_message: string | null;
  created_at: string;
}

export interface CollectionJobItem {
  id: number;
  job_id: number;
  device_id: number;
  hostname: string;
  management_ip: string;
  collection_method: string;
  status: 'pending' | 'running' | 'success' | 'partial' | 'failed' | 'cancelled' | 'skipped';
  cpu_usage: number | null;
  memory_usage: number | null;
  online_status: string | null;
  duration_ms: number;
  error_type: string | null;
  error_message: string | null;
  collected_at: string | null;
}

export interface DeviceMetricPoint {
  id: number;
  device_id: number;
  cpu_usage: number | null;
  memory_usage: number | null;
  online_status: string;
  collected_at: string;
  collection_method: string;
  collection_status: string;
}

export interface DeviceScopeConfig {
  scope_type: 'all' | 'vendor' | 'device_type' | 'site' | 'device_ids';
  vendor?: string | null;
  device_type?: string | null;
  site_id?: number | null;
  device_ids?: number[] | null;
}

export interface CollectionSchedule {
  id: number;
  name: string;
  description: string | null;
  enabled: boolean;
  schedule_type: 'interval' | 'daily' | 'cron';
  cron_expression: string | null;
  interval_seconds: number | null;
  timezone: string;
  collection_method: CollectionMethod;
  device_scope: DeviceScopeConfig;
  max_concurrency: number;
  timeout_seconds: number;
  retry_times: number;
  last_run_at: string | null;
  next_run_at: string | null;
  last_job_id: number | null;
  created_by: number | null;
  created_by_name: string;
  created_at: string;
  updated_at: string;
}

export interface SchedulePayload {
  name: string;
  description?: string | null;
  enabled?: boolean;
  schedule_type: 'interval' | 'daily' | 'cron';
  cron_expression?: string | null;
  interval_seconds?: number | null;
  timezone?: string;
  collection_method?: CollectionMethod;
  device_scope: DeviceScopeConfig;
  max_concurrency?: number;
  timeout_seconds?: number;
  retry_times?: number;
}
