import React, { useEffect, useState } from "react";
import { SafeAreaView, StyleSheet, Text, TouchableOpacity, View } from "react-native";
import { StatusBar } from "expo-status-bar";
import { mobileAuthStorage } from "./src/api/client";
import { CustomerLeadScreen } from "./src/screens/CustomerLeadScreen";
import { DashboardScreen, MobileTab } from "./src/screens/DashboardScreen";
import { FastVehicleEntryScreen } from "./src/screens/FastVehicleEntryScreen";
import { InspectionChecklistScreen } from "./src/screens/InspectionChecklistScreen";
import { LoginScreen } from "./src/screens/LoginScreen";
import { SalesSummaryScreen } from "./src/screens/SalesSummaryScreen";
import { SyncConflictsScreen } from "./src/screens/SyncConflictsScreen";

export default function App() {
  const [authenticated, setAuthenticated] = useState<boolean | null>(null);
  const [tab, setTab] = useState<MobileTab>("dashboard");

  useEffect(() => {
    mobileAuthStorage.getAccessToken().then((t) => setAuthenticated(Boolean(t)));
  }, []);

  if (authenticated === null) {
    return null;
  }

  if (!authenticated) {
    return (
      <SafeAreaView style={styles.safe}>
        <StatusBar style="dark" />
        <LoginScreen onLoggedIn={() => setAuthenticated(true)} />
      </SafeAreaView>
    );
  }

  const handleLogout = async () => {
    await mobileAuthStorage.clear();
    setAuthenticated(false);
  };

  return (
    <SafeAreaView style={styles.safe}>
      <StatusBar style="dark" />
      {tab !== "dashboard" && (
        <View style={styles.backBar}>
          <TouchableOpacity onPress={() => setTab("dashboard")}>
            <Text style={styles.backTxt}>← Back to Dashboard</Text>
          </TouchableOpacity>
        </View>
      )}
      <View style={styles.body}>
        {tab === "dashboard" && (
          <DashboardScreen onNavigate={setTab} onLogout={() => void handleLogout()} />
        )}
        {tab === "add_vehicle" && <FastVehicleEntryScreen />}
        {tab === "inspection" && <InspectionChecklistScreen />}
        {tab === "crm" && <CustomerLeadScreen />}
        {tab === "sales" && <SalesSummaryScreen />}
        {tab === "conflicts" && <SyncConflictsScreen />}
      </View>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: "#F8FAFC" },
  backBar: { paddingHorizontal: 16, paddingVertical: 10, backgroundColor: "#FFFFFF", borderBottomWidth: 1, borderColor: "#E2E8F0" },
  backTxt: { color: "#4F46E5", fontWeight: "700" },
  body: { flex: 1 },
});
