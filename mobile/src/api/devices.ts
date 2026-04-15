import { apiClient } from "./client";
import type { Device } from "../types";

export async function fetchDevices(): Promise<Device[]> {
  const response = await apiClient.get<Device[]>("/devices/");
  return response.data;
}

export async function createDevice(payload: { name: string; ip: string }): Promise<Device> {
  const response = await apiClient.post<Device>("/devices/", payload);
  return response.data;
}

export async function turnDeviceOn(deviceId: number): Promise<void> {
  await apiClient.post(`/devices/${deviceId}/on`);
}

export async function turnDeviceOff(deviceId: number): Promise<void> {
  await apiClient.post(`/devices/${deviceId}/off`);
}
