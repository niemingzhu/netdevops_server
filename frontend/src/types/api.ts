export interface ApiResponse<T = unknown> {
  code: number;
  message: string;
  data: T;
  request_id: string;
  timestamp: string;
}

export interface PageResult<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}
