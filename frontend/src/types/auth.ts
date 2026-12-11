export interface CaptchaResponse {
  captcha_id: string;
  image_data: string;
  expires_in: number;
}

export interface LoginPayload {
  username: string;
  password: string;
  captcha_id: string;
  captcha_code: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
}

export interface CurrentUser {
  id: number;
  username: string;
  real_name: string;
  email: string | null;
  phone: string | null;
  department_id: number | null;
  is_active: boolean;
  is_superuser: boolean;
  must_change_password?: boolean;
  last_login_at: string | null;
  roles: string[];
  permissions: string[];
}

export interface ChangePasswordPayload {
  old_password: string;
  new_password: string;
}
