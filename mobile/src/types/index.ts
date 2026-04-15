export interface User {
  id: number;
  email: string;
}

export interface AuthResponse {
  user: User;
  access_token: string;
  refresh_token: string;
  token_type: string;
}

export interface Device {
  id: number;
  name: string;
  ip: string;
  user_id: number;
}

export type DeviceStatus = "ON" | "OFF" | "UNKNOWN" | "PENDING";
