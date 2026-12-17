import React, { useEffect, useState } from "react";
import { ScrollView, StyleSheet, Text, TouchableOpacity, View } from "react-native";
import {
  deleteMutation,
  listQueuedMutations,
  QueuedMutation,
  rebaseConflictToServerVersion,
} from "../db/offlineQueue";

export const SyncConflictsScreen: React.FC = () => {
  const [conflicts, setConflicts] = useState<QueuedMutation[]>([]);

  const load = () => {
    void listQueuedMutations("conflict").then(setConflicts);
  };

  useEffect(() => {
    load();
  }, []);

  const handleKeepServer = async (id: string) => {
    await deleteMutation(id);
    load();
  };

  const handleReapply = async (item: QueuedMutation) => {
    if (item.server_version !== null) {
      await rebaseConflictToServerVersion(item.mutation_id, item.server_version);
      load();
    }
  };

  return (
    <ScrollView contentContainerStyle={styles.container}>
      <Text style={styles.title}>Sync Conflict Resolution ({conflicts.length})</Text>
      <Text style={styles.desc}>
        Newer server records are never silently overwritten. Choose how to resolve each conflict:
      </Text>
      {conflicts.map((c) => (
        <View key={c.mutation_id} style={styles.card}>
          <Text style={styles.bold}>
            {c.operation} (Server v{c.server_version})
          </Text>
          <Text style={styles.json}>Local: {c.payload_json}</Text>
          <Text style={styles.json}>Server: {c.server_snapshot_json || "-"}</Text>
          <View style={styles.row}>
            <TouchableOpacity style={styles.keepBtn} onPress={() => void handleKeepServer(c.mutation_id)}>
              <Text style={styles.keepTxt}>Keep Server</Text>
            </TouchableOpacity>
            <TouchableOpacity style={styles.applyBtn} onPress={() => void handleReapply(c)}>
              <Text style={styles.applyTxt}>Re-apply Local</Text>
            </TouchableOpacity>
          </View>
        </View>
      ))}
    </ScrollView>
  );
};

const styles = StyleSheet.create({
  container: { padding: 16, gap: 10 },
  title: { fontSize: 18, fontWeight: "700", color: "#0F172A" },
  desc: { fontSize: 13, color: "#64748B" },
  card: { backgroundColor: "#FFFBEB", padding: 12, borderRadius: 10, borderWidth: 1, borderColor: "#FCD34D", gap: 6 },
  bold: { fontWeight: "700", color: "#92400E" },
  json: { fontSize: 11, color: "#334155" },
  row: { flexDirection: "row", gap: 8, marginTop: 4 },
  keepBtn: { flex: 1, backgroundColor: "#FFFFFF", borderWidth: 1, borderColor: "#CBD5E1", padding: 8, borderRadius: 6, alignItems: "center" },
  keepTxt: { fontWeight: "600", color: "#334155", fontSize: 12 },
  applyBtn: { flex: 1, backgroundColor: "#D97706", padding: 8, borderRadius: 6, alignItems: "center" },
  applyTxt: { fontWeight: "700", color: "#FFFFFF", fontSize: 12 },
});
