import { useCallback, useEffect, useMemo, useState } from "react";

import { createDevice, fetchDevices, turnDeviceOff, turnDeviceOn } from "../api/devices";
import type { Device, DeviceStatus } from "../types";

type DeviceStatusMap = Record<number, DeviceStatus>;

export function useDevices() {
  const [devices, setDevices] = useState<Device[]>([]);
  const [statusMap, setStatusMap] = useState<DeviceStatusMap>({});
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadDevices = useCallback(async () => {
    try {
      setError(null);
      setLoading(true);
      const data = await fetchDevices();
      setDevices(data);
      setStatusMap((current) => {
        const next: DeviceStatusMap = {};
        for (const device of data) {
          next[device.id] = current[device.id] ?? "UNKNOWN";
        }
        return next;
      });
    } catch (err: any) {
      setError(err?.response?.data?.detail ?? "Failed to fetch devices");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadDevices();
  }, [loadDevices]);

  const setDeviceStatus = useCallback((deviceId: number, status: DeviceStatus) => {
    setStatusMap((current) => ({ ...current, [deviceId]: status }));
  }, []);

  const addDevice = useCallback(async (name: string, ip: string) => {
    await createDevice({ name, ip });
    await loadDevices();
  }, [loadDevices]);

  const toggleDevice = useCallback(
    async (deviceId: number) => {
      const previous = statusMap[deviceId] ?? "UNKNOWN";
      const target = previous === "ON" ? "OFF" : "ON";

      setDeviceStatus(deviceId, "PENDING");
      setError(null);

      try {
        if (target === "ON") {
          await turnDeviceOn(deviceId);
        } else {
          await turnDeviceOff(deviceId);
        }
        setDeviceStatus(deviceId, target);
      } catch (err: any) {
        setDeviceStatus(deviceId, previous);
        setError(err?.response?.data?.detail ?? "Failed to control device");
      }
    },
    [setDeviceStatus, statusMap],
  );

  return useMemo(
    () => ({
      devices,
      statusMap,
      loading,
      error,
      loadDevices,
      addDevice,
      toggleDevice,
    }),
    [devices, statusMap, loading, error, loadDevices, addDevice, toggleDevice],
  );
}
