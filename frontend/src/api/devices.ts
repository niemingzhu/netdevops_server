import { apiClient, unwrapResponse } from '@/api/client';
import type { ApiResponse, PageResult } from '@/types/api';
import type { AssetChangeLog } from '@/types/dashboard';
import type {
  BatchDeleteRequest,
  BatchDeleteResponse,
  CredentialItem,
  DepartmentItem,
  DeviceListParams,
  DictionaryItem,
  ImportConfirmRequest,
  ImportConfirmResponse,
  ImportPreviewResponse,
  ImportTaskItem,
  NetworkDevice,
  NetworkDeviceCreate,
  NetworkDeviceUpdate,
  SiteItem,
} from '@/types/device';
import { extractFilename, triggerBlobDownload } from '@/utils/download';

const XLSX_MIME = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet';

export const devicesApi = {
  list: (params: DeviceListParams) =>
    unwrapResponse(
      apiClient.get<ApiResponse<PageResult<NetworkDevice>>>('/devices', { params }),
    ),

  get: (deviceId: number) =>
    unwrapResponse(apiClient.get<ApiResponse<NetworkDevice>>(`/devices/${deviceId}`)),

  create: (payload: NetworkDeviceCreate) =>
    unwrapResponse(apiClient.post<ApiResponse<NetworkDevice>>('/devices', payload)),

  update: (deviceId: number, payload: NetworkDeviceUpdate) =>
    unwrapResponse(apiClient.put<ApiResponse<NetworkDevice>>(`/devices/${deviceId}`, payload)),

  remove: (deviceId: number, reason?: string) =>
    unwrapResponse(
      apiClient.delete<ApiResponse<null>>(`/devices/${deviceId}`, {
        params: reason ? { reason } : undefined,
      }),
    ),

  batchDelete: (payload: BatchDeleteRequest) =>
    unwrapResponse(
      apiClient.post<ApiResponse<BatchDeleteResponse>>('/devices/batch-delete', payload),
    ),

  listChangeLogs: (deviceId: number, page = 1, pageSize = 20) =>
    unwrapResponse(
      apiClient.get<ApiResponse<PageResult<AssetChangeLog>>>('/logs/asset-changes', {
        params: { device_id: deviceId, page, page_size: pageSize },
      }),
    ),
};

export const importExportApi = {
  downloadTemplate: async () => {
    const resp = await apiClient.get<Blob>('/import-export/template', {
      responseType: 'blob',
    });
    const filename = extractFilename(
      resp.headers['content-disposition'],
      '网络设备资产导入模板.xlsx',
    );
    triggerBlobDownload(resp.data, filename, XLSX_MIME);
  },

  previewImport: (file: File) => {
    const formData = new FormData();
    formData.append('file', file);
    return unwrapResponse(
      apiClient.post<ApiResponse<ImportPreviewResponse>>('/import-export/preview', formData, {
        headers: { 'Content-Type': 'multipart/form-data' },
        timeout: 60_000,
      }),
    );
  },

  confirmImport: (payload: ImportConfirmRequest) =>
    unwrapResponse(
      apiClient.post<ApiResponse<ImportConfirmResponse>>('/import-export/confirm', payload, {
        timeout: 120_000,
      }),
    ),

  getTask: (taskNo: string) =>
    unwrapResponse(apiClient.get<ApiResponse<ImportTaskItem>>(`/import-export/tasks/${taskNo}`)),

  downloadErrorReport: async (taskNo: string) => {
    const resp = await apiClient.get<Blob>(`/import-export/tasks/${taskNo}/error-report`, {
      responseType: 'blob',
    });
    const filename = extractFilename(
      resp.headers['content-disposition'],
      `${taskNo}_错误明细.xlsx`,
    );
    triggerBlobDownload(resp.data, filename, XLSX_MIME);
  },

  exportDevices: async (filters: Omit<DeviceListParams, 'page' | 'page_size' | 'sort_by' | 'sort_order'>) => {
    const resp = await apiClient.post<Blob>('/import-export/export', filters, {
      responseType: 'blob',
      timeout: 120_000,
    });
    const filename = extractFilename(
      resp.headers['content-disposition'],
      '网络设备资产清单.xlsx',
    );
    triggerBlobDownload(resp.data, filename, XLSX_MIME);
  },
};

export const lookupApi = {
  getDictByType: (dictType: string) =>
    unwrapResponse(
      apiClient.get<ApiResponse<DictionaryItem[]>>(`/dictionaries/type/${dictType}`),
    ),

  listSites: () =>
    unwrapResponse(
      apiClient.get<ApiResponse<PageResult<SiteItem>>>('/sites', {
        params: { is_active: true, page: 1, page_size: 200 },
      }),
    ),

  listDepartments: () =>
    unwrapResponse(
      apiClient.get<ApiResponse<PageResult<DepartmentItem>>>('/departments', {
        params: { is_active: true, page: 1, page_size: 200 },
      }),
    ),

  listCredentials: () =>
    unwrapResponse(
      apiClient.get<ApiResponse<PageResult<CredentialItem>>>('/credentials', {
        params: { page: 1, page_size: 200 },
      }),
    ),
};
