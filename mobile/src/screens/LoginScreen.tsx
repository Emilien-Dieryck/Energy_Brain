import React, { useState } from "react";
import { Pressable, StyleSheet, Text, TextInput, View } from "react-native";

import { useAuth } from "../hooks/useAuth";
import { API_BASE_URL } from "../api/config";

export function LoginScreen() {
  const { login, register } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const onSubmit = async () => {
    if (!email || !password) {
      setError("Email and password are required");
      return;
    }

    try {
      setLoading(true);
      setError(null);
      await login(email.trim(), password);
    } catch (err: any) {
      const detail = err?.response?.data?.detail;
      const network = err?.message === "Network Error";
      setError(detail ?? (network ? `Network error. API unreachable at ${API_BASE_URL}` : "Login failed"));
    } finally {
      setLoading(false);
    }
  };

  const onRegister = async () => {
    if (!email || !password) {
      setError("Email and password are required");
      return;
    }

    try {
      setLoading(true);
      setError(null);
      await register(email.trim(), password);
    } catch (err: any) {
      const detail = err?.response?.data?.detail;
      const network = err?.message === "Network Error";
      setError(detail ?? (network ? `Network error. API unreachable at ${API_BASE_URL}` : "Registration failed"));
    } finally {
      setLoading(false);
    }
  };

  return (
    <View style={styles.container}>
      <Text style={styles.title}>Energy Brain</Text>
      <Text style={styles.subtitle}>Sign in to manage your devices</Text>

      <TextInput
        style={styles.input}
        autoCapitalize="none"
        keyboardType="email-address"
        placeholder="Email"
        value={email}
        onChangeText={setEmail}
      />

      <TextInput
        style={styles.input}
        secureTextEntry
        placeholder="Password"
        value={password}
        onChangeText={setPassword}
      />

      {error ? <Text style={styles.error}>{error}</Text> : null}

      <Pressable style={styles.button} disabled={loading} onPress={onSubmit}>
        <Text style={styles.buttonText}>{loading ? "Signing in..." : "Login"}</Text>
      </Pressable>

      <Pressable style={[styles.button, styles.secondaryButton]} disabled={loading} onPress={onRegister}>
        <Text style={[styles.buttonText, styles.secondaryButtonText]}>{loading ? "Please wait..." : "Create account"}</Text>
      </Pressable>
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    justifyContent: "center",
    padding: 20,
    backgroundColor: "#f8fafc",
  },
  title: {
    fontSize: 30,
    fontWeight: "700",
    color: "#0f172a",
  },
  subtitle: {
    marginTop: 8,
    marginBottom: 20,
    color: "#475569",
  },
  input: {
    backgroundColor: "white",
    borderRadius: 10,
    padding: 12,
    marginBottom: 12,
    borderWidth: 1,
    borderColor: "#e2e8f0",
  },
  button: {
    marginTop: 8,
    backgroundColor: "#0f172a",
    borderRadius: 10,
    paddingVertical: 12,
    alignItems: "center",
  },
  buttonText: {
    color: "white",
    fontWeight: "700",
  },
  secondaryButton: {
    marginTop: 10,
    backgroundColor: "#e2e8f0",
  },
  secondaryButtonText: {
    color: "#0f172a",
  },
  error: {
    color: "#b91c1c",
    marginBottom: 8,
  },
});
