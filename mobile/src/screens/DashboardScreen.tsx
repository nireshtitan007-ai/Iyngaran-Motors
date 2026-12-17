import React, { useEffect, useState } from "react";
import { ScrollView, StyleSheet, Text, TouchableOpacity, View } from "react-native";
import * as Notifications from "expo-notifications";
import { listQueuedMutations } from "../db/offlineQueue";
import { flushOfflineQueue } from "../sync/syncEngine";

export type MobileTab =
  | "dashboard"
  | "add_vehicle"
  | "inspection"
  | "crm"
  | "sales"
  | "conflicts";

interface Props {
  onNavigate: (tab: MobileTab) => void;
  onLogout: () => void;
}

export const DashboardScreen: React.FC<Props> = ({ onNavigate, onLogout }) => {
  const [pendingCount, setPendingCount] = useState(0);
  const [conflictCount, setConflictCount] = useState(0);
  const [syncMessage, setSyncMessage] = useState<string | null>(null);

  const refreshQueueCounts = async () => {
    const pending = await listQueuedMutations("pending");
    const conflicts = await listQueuedMutations("conflict");
    setPendingCount(pending.length);
    setConflictCount(conflicts.length);
  };

  useEffect(() => {
    void refreshQueueCounts();
    void Notifications.requestPermissionsAsync();
  }, []);

  const handleSync = async () => {
    try {
      const res = await flushOfflineQueue();
      setSyncMessage(`Synced: ${res.applied} applied, ${res.conflicts} conflicts, ${res.errors} errors`);
      await refreshQueueCounts();
    } catch (err) {
      setSyncMessage(err instanceof Error ? err.message : "Sync failed (offline)");
    }
  };

  return (
    <ScrollView contentContainerStyle={styles.container}>
      <View style={styles.header}>
        <Text style={styles.title}>Field Dashboard</Text>
        <TouchableOpacity onPress={onLogout}>
          <Text style={styles.logout}>Sign Out</Text>
        </TouchableOpacity>
      </View>

      <View style={styles.syncCard}>
        <Text style={styles.syncTitle}>
          Offline Queue: {pendingCount} pending · {conflictCount} conflicts
        </Text>
        {syncMessage ? <Text style={styles.syncMsg}>{syncMessage}</Text> : null}
        <View style={styles.row}>
          <TouchableOpacity style={styles.syncBtn} onPress={() => void handleSync()}>
            <Text style={styles.syncBtnText}>Sync Now</Text>
          </TouchableOpacity>
          {conflictCount > 0 && (
            <TouchableOpacity
              style={[styles.syncBtn, { backgroundColor: "#D97706" }]}
              onPress={() => onNavigate("conflicts")}
            >
              <Text style={styles.syncBtnText}>Resolve Conflicts</Text>
            </TouchableOpacity>
          )}
        </View>
      </View>

      {(
        [
          ["add_vehicle", "Fast Vehicle Entry & Photos/Docs", "Add New or Used two-wheelers (works offline)"],
          ["inspection", "Used Vehicle Inspection", "12-category checklist & photo evidence"],
          ["crm", "Customers, Enquiries & Reminders", "Capture leads and track follow-ups"],
          ["sales", "Sales Records & Balances", "View bookings and pending payments"],
        ] as [MobileTab, string, string][]
      ).map(([key, title, desc]) => (
        <TouchableOpacity key={key} style={styles.card} onPress={() => onNavigate(key)}>
          <Text style={styles.cardTitle}>{title}</Text>
          <Text style={styles.cardDesc}>{desc}</Text>
        </TouchableOpacity>
      ))}
    </ScrollView>
  );
};

const styles = StyleSheet.create({
  container: { padding: 16, gap: 12 },
  header: { flexDirection: "row", justifyContent: "space-between", alignItems: "center", marginBottom: 4 },
  title: { fontSize: 20, fontWeight: "800", color: "#0F172A" },
  logout: { color: "#4F46E5", fontWeight: "600" },
  syncCard: { backgroundColor: "#EEF2FF", padding: 14, borderRadius: 12, gap: 8 },
  syncTitle: { fontWeight: "700", color: "#312E81" },
  syncMsg: { fontSize: 12, color: "#3730A3" },
  row: { flexDirection: "row", gap: 8 },
  syncBtn: { backgroundColor: "#4F46E5", paddingHorizontal: 14, paddingVertical: 8, borderRadius: 8 },
  syncBtnText: { color: "#FFFFFF", fontWeight: "600", fontSize: 13 },
  card: {
    backgroundColor: "#FFFFFF",
    padding: 16,
    borderRadius: 12,
    borderWidth: 1,
    borderColor: "#E2E8F0",
  },
  cardTitle: { fontSize: 16, fontWeight: "700", color: "#0F172A" },
  cardDesc: { fontSize: 13, color: "#64748B", marginTop: 4 },
});
