import React from "react";
import { Pressable, StyleSheet, Text, View } from "react-native";

import type { Device, DeviceStatus } from "../types";

interface DeviceItemProps {
  device: Device;
  status: DeviceStatus;
  onToggle: () => void;
}

export function DeviceItem({ device, status, onToggle }: DeviceItemProps) {
  const isPending = status === "PENDING";
  const isOn = status === "ON";

  return (
    <View style={styles.card}>
      <View style={styles.info}>
        <Text style={styles.title}>{device.name}</Text>
        <Text style={styles.subtitle}>{device.ip}</Text>
        <Text style={[styles.badge, isOn ? styles.on : styles.off]}>{status}</Text>
      </View>

      <Pressable style={[styles.button, isOn ? styles.buttonOff : styles.buttonOn]} disabled={isPending} onPress={onToggle}>
        <Text style={styles.buttonText}>{isPending ? "..." : isOn ? "Turn OFF" : "Turn ON"}</Text>
      </Pressable>
    </View>
  );
}

const styles = StyleSheet.create({
  card: {
    backgroundColor: "white",
    borderRadius: 12,
    padding: 14,
    marginBottom: 10,
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
  },
  info: {
    flex: 1,
  },
  title: {
    fontSize: 16,
    fontWeight: "600",
    color: "#0f172a",
  },
  subtitle: {
    marginTop: 2,
    fontSize: 12,
    color: "#64748b",
  },
  badge: {
    marginTop: 8,
    alignSelf: "flex-start",
    fontSize: 12,
    fontWeight: "700",
    paddingVertical: 4,
    paddingHorizontal: 8,
    borderRadius: 8,
  },
  on: {
    backgroundColor: "#dcfce7",
    color: "#166534",
  },
  off: {
    backgroundColor: "#fee2e2",
    color: "#991b1b",
  },
  button: {
    paddingVertical: 10,
    paddingHorizontal: 12,
    borderRadius: 10,
    minWidth: 92,
    alignItems: "center",
  },
  buttonOn: {
    backgroundColor: "#16a34a",
  },
  buttonOff: {
    backgroundColor: "#dc2626",
  },
  buttonText: {
    color: "white",
    fontWeight: "700",
    fontSize: 13,
  },
});
