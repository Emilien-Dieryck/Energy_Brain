import React from "react";
import { FlatList, Pressable, RefreshControl, StyleSheet, Text, TextInput, View } from "react-native";

import { DeviceItem } from "../components/DeviceItem";
import { useAuth } from "../hooks/useAuth";
import { useDevices } from "../hooks/useDevices";

export function DevicesScreen() {
  const { logout, user } = useAuth();
  const { devices, statusMap, loading, error, loadDevices, addDevice, toggleDevice } = useDevices();
  const [newDeviceName, setNewDeviceName] = React.useState("Test Plug");
  const [newDeviceIp, setNewDeviceIp] = React.useState("192.168.1.50");
  const [adding, setAdding] = React.useState(false);

  const onAddDevice = async () => {
    try {
      setAdding(true);
      await addDevice(newDeviceName.trim(), newDeviceIp.trim());
    } finally {
      setAdding(false);
    }
  };

  return (
    <View style={styles.container}>
      <View style={styles.header}>
        <View>
          <Text style={styles.title}>My Devices</Text>
          <Text style={styles.subtitle}>{user?.email}</Text>
        </View>
        <Pressable onPress={logout}>
          <Text style={styles.logout}>Logout</Text>
        </Pressable>
      </View>

      {error ? <Text style={styles.error}>{error}</Text> : null}

      <View style={styles.addCard}>
        <Text style={styles.addTitle}>Add Device</Text>
        <TextInput style={styles.input} value={newDeviceName} onChangeText={setNewDeviceName} placeholder="Device name" />
        <TextInput style={styles.input} value={newDeviceIp} onChangeText={setNewDeviceIp} placeholder="IP address" autoCapitalize="none" />
        <Pressable style={styles.addButton} disabled={adding} onPress={onAddDevice}>
          <Text style={styles.addButtonText}>{adding ? "Adding..." : "Add device"}</Text>
        </Pressable>
      </View>

      <FlatList
        data={devices}
        keyExtractor={(item) => String(item.id)}
        contentContainerStyle={styles.list}
        refreshControl={<RefreshControl refreshing={loading} onRefresh={loadDevices} />}
        renderItem={({ item }) => (
          <DeviceItem device={item} status={statusMap[item.id] ?? "UNKNOWN"} onToggle={() => toggleDevice(item.id)} />
        )}
        ListEmptyComponent={!loading ? <Text style={styles.empty}>No devices found</Text> : null}
      />
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    padding: 16,
    backgroundColor: "#f8fafc",
  },
  header: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    marginBottom: 12,
  },
  title: {
    fontSize: 24,
    fontWeight: "700",
    color: "#0f172a",
  },
  subtitle: {
    marginTop: 2,
    color: "#64748b",
  },
  logout: {
    color: "#b91c1c",
    fontWeight: "600",
  },
  list: {
    paddingBottom: 24,
  },
  error: {
    color: "#b91c1c",
    marginBottom: 10,
  },
  addCard: {
    backgroundColor: "#ffffff",
    borderRadius: 12,
    borderWidth: 1,
    borderColor: "#e2e8f0",
    padding: 12,
    marginBottom: 12,
    gap: 8,
  },
  addTitle: {
    fontWeight: "700",
    color: "#0f172a",
  },
  input: {
    backgroundColor: "#f8fafc",
    borderRadius: 8,
    paddingHorizontal: 10,
    paddingVertical: 8,
    borderWidth: 1,
    borderColor: "#e2e8f0",
  },
  addButton: {
    backgroundColor: "#0f172a",
    borderRadius: 8,
    paddingVertical: 10,
    alignItems: "center",
  },
  addButtonText: {
    color: "#ffffff",
    fontWeight: "700",
  },
  empty: {
    textAlign: "center",
    marginTop: 20,
    color: "#64748b",
  },
});
