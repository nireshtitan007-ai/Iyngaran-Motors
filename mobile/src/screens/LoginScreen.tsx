import React, { useState } from "react";
import { StyleSheet, Text, TextInput, TouchableOpacity, View } from "react-native";
import { mobileApi, mobileAuthStorage } from "../api/client";

interface Props {
  onLoggedIn: () => void;
}

export const LoginScreen: React.FC<Props> = ({ onLoggedIn }) => {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const handleLogin = async () => {
    setError(null);
    setLoading(true);
    try {
      const res = await mobileApi<{ access_token: string; refresh_token: string }>("/auth/login", {
        method: "POST",
        skipAuth: true,
        body: JSON.stringify({ email, password, device_info: "android-expo" }),
      });
      await mobileAuthStorage.setSession(res.access_token, res.refresh_token);
      const me = await mobileApi<{ memberships: { business_id: string }[] }>("/auth/me");
      if (me.memberships.length > 0) {
        await mobileAuthStorage.setBusinessId(me.memberships[0].business_id);
      }
      onLoggedIn();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Login failed");
    } finally {
      setLoading(false);
    }
  };

  return (
    <View style={styles.container}>
      <Text style={styles.brand}>IYNGARAN MOTORS</Text>
      <Text style={styles.subtitle}>Two-Wheeler Field Operations (Android)</Text>
      {error ? <Text style={styles.error}>{error}</Text> : null}
      <TextInput
        style={styles.input}
        placeholder="Work Email"
        autoCapitalize="none"
        keyboardType="email-address"
        value={email}
        onChangeText={setEmail}
      />
      <TextInput
        style={styles.input}
        placeholder="Password"
        secureTextEntry
        value={password}
        onChangeText={setPassword}
      />
      <TouchableOpacity style={styles.button} onPress={() => void handleLogin()} disabled={loading}>
        <Text style={styles.buttonText}>{loading ? "Signing In..." : "Sign In"}</Text>
      </TouchableOpacity>
    </View>
  );
};

const styles = StyleSheet.create({
  container: { flex: 1, justifyContent: "center", padding: 24, backgroundColor: "#F8FAFC" },
  brand: { fontSize: 24, fontWeight: "800", color: "#1E293B" },
  subtitle: { fontSize: 13, color: "#64748B", marginBottom: 24, marginTop: 4 },
  error: { color: "#B91C1C", backgroundColor: "#FEF2F2", padding: 10, borderRadius: 8, marginBottom: 12 },
  input: {
    backgroundColor: "#FFFFFF",
    borderWidth: 1,
    borderColor: "#CBD5E1",
    borderRadius: 10,
    paddingHorizontal: 14,
    paddingVertical: 12,
    marginBottom: 12,
    fontSize: 15,
  },
  button: { backgroundColor: "#4F46E5", paddingVertical: 14, borderRadius: 10, alignItems: "center" },
  buttonText: { color: "#FFFFFF", fontWeight: "700", fontSize: 15 },
});
