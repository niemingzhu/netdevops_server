export interface StatBucket {
  name: string;
  count: number;
}

export interface TrendPoint {
  date: string;
  count: number;
}

export interface DashboardOverview {
  total_devices: number;
  online_devices: number;
  offline_devices: number;
  unknown_devices: number;
  online_rate: number;
  in_use_devices: number;
  maintenance_devices: number;
  warranty_expiring_30d: number;
  recent_changes_7d: number;
}

export interface DashboardCharts {
  by_vendor: StatBucket[];
  by_device_type: StatBucket[];
  by_status: StatBucket[];
  by_online_status: StatBucket[];
  by_site: StatBucket[];
  by_region: StatBucket[];
  change_trend_7d: TrendPoint[];
}

export interface AssetChangeLog {
  id: number;
  device_id: number;
  device_hostname: string;
  device_ip: string;
  change_type: string;
  changed_fields: string[] | null;
  before_data: Record<string, unknown> | null;
  after_data: Record<string, unknown> | null;
  change_reason: string | null;
  operator_id: number | null;
  operator_name: string;
  created_at: string;
}
