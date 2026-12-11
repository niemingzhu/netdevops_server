import { apiClient, unwrapResponse } from '@/api/client';
import type { ApiResponse, PageResult } from '@/types/api';
import type {
  CollectionJob,
  CollectionJobItem,
  CollectionMethod,
  CollectionOverview,
  CollectionSchedule,
  DeviceMetricPoint,
  SchedulePayload,
} from '@/types/deviceCollection';

export const deviceCollectionApi = {
  getOverview: () =>
    unwrapResponse(
      apiClient.get<ApiResponse<CollectionOverview>>('/device-collection/overview'),
    ),

  runSingle: (
    deviceId: number,
    payload?: {
      collection_method?: CollectionMethod;
      timeout_seconds?: number;
      retry_times?: number;
    },
  ) =>
    unwrapResponse(
      apiClient.post<ApiResponse<CollectionJob>>(
        `/device-collection/devices/${deviceId}/run`,
        payload || {},
      ),
    ),

  runBatch: (payload: {
    device_ids: number[];
    collection_method?: CollectionMethod;
    max_concurrency?: number;
    timeout_seconds?: number;
    retry_times?: number;
    task_name?: string;
  }) =>
    unwrapResponse(
      apiClient.post<ApiResponse<CollectionJob>>('/device-collection/batch', payload),
    ),

  runAll: (payload?: {
    collection_method?: CollectionMethod;
    vendor?: string;
    device_type?: string;
    site_id?: number;
    max_concurrency?: number;
    timeout_seconds?: number;
    retry_times?: number;
    task_name?: string;
  }) =>
    unwrapResponse(
      apiClient.post<ApiResponse<CollectionJob>>('/device-collection/all/run', payload || {}),
    ),

  listJobs: (params?: { status?: string; task_type?: string; page?: number; page_size?: number }) =>
    unwrapResponse(
      apiClient.get<ApiResponse<PageResult<CollectionJob>>>('/device-collection/jobs', {
        params,
      }),
    ),

  getJob: (jobId: number) =>
    unwrapResponse(
      apiClient.get<ApiResponse<CollectionJob>>(`/device-collection/jobs/${jobId}`),
    ),

  listJobItems: (
    jobId: number,
    params?: { status?: string; page?: number; page_size?: number },
  ) =>
    unwrapResponse(
      apiClient.get<ApiResponse<PageResult<CollectionJobItem>>>(
        `/device-collection/jobs/${jobId}/items`,
        { params },
      ),
    ),

  cancelJob: (jobId: number) =>
    unwrapResponse(
      apiClient.post<ApiResponse<CollectionJob>>(`/device-collection/jobs/${jobId}/cancel`),
    ),

  getDeviceHistory: (
    deviceId: number,
    params?: {
      start_time?: string;
      end_time?: string;
      collection_status?: string;
      page?: number;
      page_size?: number;
    },
  ) =>
    unwrapResponse(
      apiClient.get<ApiResponse<PageResult<DeviceMetricPoint>>>(
        `/device-collection/devices/${deviceId}/history`,
        { params },
      ),
    ),

  listSchedules: (params?: { enabled?: boolean; page?: number; page_size?: number }) =>
    unwrapResponse(
      apiClient.get<ApiResponse<PageResult<CollectionSchedule>>>('/device-collection/schedules', {
        params,
      }),
    ),

  createSchedule: (payload: SchedulePayload) =>
    unwrapResponse(
      apiClient.post<ApiResponse<CollectionSchedule>>('/device-collection/schedules', payload),
    ),

  updateSchedule: (scheduleId: number, payload: Partial<SchedulePayload>) =>
    unwrapResponse(
      apiClient.put<ApiResponse<CollectionSchedule>>(
        `/device-collection/schedules/${scheduleId}`,
        payload,
      ),
    ),

  deleteSchedule: (scheduleId: number) =>
    unwrapResponse(
      apiClient.delete<ApiResponse<null>>(`/device-collection/schedules/${scheduleId}`),
    ),

  enableSchedule: (scheduleId: number) =>
    unwrapResponse(
      apiClient.post<ApiResponse<CollectionSchedule>>(
        `/device-collection/schedules/${scheduleId}/enable`,
      ),
    ),

  disableSchedule: (scheduleId: number) =>
    unwrapResponse(
      apiClient.post<ApiResponse<CollectionSchedule>>(
        `/device-collection/schedules/${scheduleId}/disable`,
      ),
    ),

  runScheduleNow: (scheduleId: number) =>
    unwrapResponse(
      apiClient.post<ApiResponse<CollectionJob>>(
        `/device-collection/schedules/${scheduleId}/run`,
      ),
    ),
};
