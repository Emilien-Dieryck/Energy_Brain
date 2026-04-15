import * as SecureStore from "expo-secure-store";
import { Platform } from "react-native";

const ACCESS_TOKEN_KEY = "energy_brain_access_token";

function isWeb(): boolean {
  return Platform.OS === "web";
}

function hasLocalStorage(): boolean {
  return typeof globalThis !== "undefined" && typeof globalThis.localStorage !== "undefined";
}

export async function saveAccessToken(token: string): Promise<void> {
  if (isWeb()) {
    if (hasLocalStorage()) {
      globalThis.localStorage.setItem(ACCESS_TOKEN_KEY, token);
    }
    return;
  }

  await SecureStore.setItemAsync(ACCESS_TOKEN_KEY, token);
}

export async function getAccessToken(): Promise<string | null> {
  if (isWeb()) {
    if (!hasLocalStorage()) {
      return null;
    }
    return globalThis.localStorage.getItem(ACCESS_TOKEN_KEY);
  }

  try {
    return await SecureStore.getItemAsync(ACCESS_TOKEN_KEY);
  } catch {
    return null;
  }
}

export async function clearAccessToken(): Promise<void> {
  if (isWeb()) {
    if (hasLocalStorage()) {
      globalThis.localStorage.removeItem(ACCESS_TOKEN_KEY);
    }
    return;
  }

  await SecureStore.deleteItemAsync(ACCESS_TOKEN_KEY);
}
