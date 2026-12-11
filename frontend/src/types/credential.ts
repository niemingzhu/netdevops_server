export type CredentialAuthType = 'ssh_password' | 'ssh_key' | 'snmp_v2c' | 'snmp_v3' | 'netconf';

export interface DeviceCredential {
  id: number;
  name: string;
  auth_type: CredentialAuthType;
  username: string | null;
  has_password: boolean;
  has_enable_secret: boolean;
  has_ssh_private_key: boolean;
  has_snmp_community: boolean;
  has_snmp_v3_auth: boolean;
  key_version: string;
  description: string | null;
  created_at: string;
  updated_at: string;
}

export interface DeviceCredentialCreate {
  name: string;
  auth_type: CredentialAuthType;
  username?: string | null;
  password?: string | null;
  enable_secret?: string | null;
  ssh_private_key?: string | null;
  snmp_community?: string | null;
  snmp_v3_auth?: string | null;
  description?: string | null;
}

export interface DeviceCredentialUpdate {
  name?: string;
  auth_type?: CredentialAuthType;
  username?: string | null;
  password?: string | null;
  enable_secret?: string | null;
  ssh_private_key?: string | null;
  snmp_community?: string | null;
  snmp_v3_auth?: string | null;
  description?: string | null;
}

export interface CredentialListParams {
  keyword?: string;
  auth_type?: string;
  page?: number;
  page_size?: number;
}
