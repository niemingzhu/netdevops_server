import { apiClient, unwrapResponse } from '@/api/client';
import type { ApiResponse, PageResult } from '@/types/api';
import type { AssetChangeLog } from '@/types/dashboard';

export interface AssetChangeLogParams {
  device_id?: number;
  hostname?: string;
  change_type?: string;
  operator_name?: string;
  start_time?: string;
  end_time?: string;
  page?: number;
  page_size?: number;
}

export interface OperationLog {
  id: number;
  request_id: string;
  user_id: number | null;
  username: string | null;
  module: string;
  action: string;
  http_method: string;
  request_path: string;
  client_ip: string | null;
  request_params: Record<string, unknown> | null;
  status_code: number;
  is_success: boolean;
  error_message: string | null;
  duration_ms: number;
  created_at: string;
}

export interface OperationLogParams {
  username?: string;
  module?: string;
  action?: string;
  is_success?: boolean;
  start_time?: string;
  end_time?: string;
  page?: number;
  page_size?: number;
}

export const logsApi = {
  listAssetChanges: (params: AssetChangeLogParams) =>
    unwrapResponse(
      apiClient.get<ApiResponse<PageResult<AssetChangeLog>>>('/logs/asset-changes', { params }),
    ),

  listOperations: (params: OperationLogParams) =>
    unwrapResponse(
      apiClient.get<ApiResponse<PageResult<OperationLog>>>('/logs/operations', { params }),
    ),
};
