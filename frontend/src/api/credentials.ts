import { apiClient, unwrapResponse } from '@/api/client';
import type { ApiResponse, PageResult } from '@/types/api';
import type {
  CredentialListParams,
  DeviceCredential,
  DeviceCredentialCreate,
  DeviceCredentialUpdate,
} from '@/types/credential';

export const credentialsApi = {
  list: (params: CredentialListParams) =>
    unwrapResponse(
      apiClient.get<ApiResponse<PageResult<DeviceCredential>>>('/credentials', { params }),
    ),

  get: (credId: number) =>
    unwrapResponse(apiClient.get<ApiResponse<DeviceCredential>>(`/credentials/${credId}`)),

  create: (payload: DeviceCredentialCreate) =>
    unwrapResponse(apiClient.post<ApiResponse<DeviceCredential>>('/credentials', payload)),

  update: (credId: number, payload: DeviceCredentialUpdate) =>
    unwrapResponse(apiClient.put<ApiResponse<DeviceCredential>>(`/credentials/${credId}`, payload)),

  remove: (credId: number) =>
    unwrapResponse(apiClient.delete<ApiResponse<null>>(`/credentials/${credId}`)),
};
