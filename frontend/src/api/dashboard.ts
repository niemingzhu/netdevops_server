import { apiClient, unwrapResponse } from '@/api/client';
import type { ApiResponse } from '@/types/api';
import type {
  AssetChangeLog,
  DashboardCharts,
  DashboardOverview,
} from '@/types/dashboard';

export const dashboardApi = {
  getOverview: () =>
    unwrapResponse(apiClient.get<ApiResponse<DashboardOverview>>('/dashboard/overview')),

  getCharts: () =>
    unwrapResponse(apiClient.get<ApiResponse<DashboardCharts>>('/dashboard/charts')),

  getRecentChanges: (limit = 10) =>
    unwrapResponse(
      apiClient.get<ApiResponse<AssetChangeLog[]>>('/dashboard/recent-changes', {
        params: { limit },
      }),
    ),
};
