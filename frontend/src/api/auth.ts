import { apiClient, unwrapResponse } from '@/api/client';
import type { ApiResponse } from '@/types/api';
import type {
  CaptchaResponse,
  ChangePasswordPayload,
  CurrentUser,
  LoginPayload,
  TokenResponse,
} from '@/types/auth';

export const authApi = {
  getCaptcha: () =>
    unwrapResponse(apiClient.get<ApiResponse<CaptchaResponse>>('/auth/captcha')),

  login: (payload: LoginPayload) =>
    unwrapResponse(apiClient.post<ApiResponse<TokenResponse>>('/auth/login', payload)),

  logout: () =>
    unwrapResponse(apiClient.post<ApiResponse<null>>('/auth/logout', {})),

  getMe: () =>
    unwrapResponse(apiClient.get<ApiResponse<CurrentUser>>('/auth/me')),

  changePassword: (payload: ChangePasswordPayload) =>
    unwrapResponse(apiClient.put<ApiResponse<null>>('/auth/password', payload)),
};
