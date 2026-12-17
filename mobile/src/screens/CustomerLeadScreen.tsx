import React, { useEffect, useState } from "react";
import { ScrollView, StyleSheet, Text, TextInput, TouchableOpacity, View } from "react-native";
import { mobileApi } from "../api/client";
import { enqueueMutation } from "../db/offlineQueue";

export const CustomerLeadScreen: React.FC = () => {
  const [branchId, setBranchId] = useState("");
  const [name, setName] = useState("");
  const [mobile, setMobile] = useState("");
  const [leads, setLeads] = useState<{ id: string; customer_name?: string; lead_status: string; follow_up_date?: string }[]>([]);
  const [status, setStatus] = useState<string | null>(null);

  const load = () => {
    mobileApi<{ id: string }[]>("/branches", { requireTenant: true })
      .then((b) => { if (b[0]) setBranchId(b[0].id); })
      .catch(() => undefined);
    mobileApi<{ id: string; customer_name?: string; lead_status: string; follow_up_date?: string }[]>("/crm/leads", { requireTenant: true })
      .then(setLeads)
      .catch(() => undefined);
  };

  useEffect(() => { load(); }, []);

  const handleAdd = async () => {
    const payload = { branch_id: branchId, name, mobile_number: mobile };
    try {
      await mobileApi("/crm/customers", { method: "POST", requireTenant: true, body: JSON.stringify(payload) });
      setStatus("Customer saved!");
      setName("");
      setMobile("");
      load();
    } catch {
      await enqueueMutation({ operation: "customer.create", payload });
      setStatus("Offline: Customer queued for sync.");
    }
  };

  return (
    <ScrollView contentContainerStyle={styles.container}>
      <Text style={styles.title}>Customer Entry & Follow-Up Reminders</Text>
      <TextInput style={styles.input} placeholder="Customer Name" value={name} onChangeText={setName} />
      <TextInput style={styles.input} placeholder="Mobile Number" keyboardType="phone-pad" value={mobile} onChangeText={setMobile} />
      {status ? <Text style={styles.status}>{status}</Text> : null}
      <TouchableOpacity style={styles.btn} onPress={() => void handleAdd()}>
        <Text style={styles.btnTxt}>Save Customer</Text>
      </TouchableOpacity>
      <Text style={styles.sub}>Active Leads ({leads.length})</Text>
      {leads.map((l) => (
        <View key={l.id} style={styles.card}>
          <Text style={styles.cardTitle}>{l.customer_name || "Lead"}</Text>
          <Text style={styles.cardSub}>{l.lead_status.toUpperCase()} · Follow-up: {l.follow_up_date || "-"}</Text>
        </View>
      ))}
    </ScrollView>
  );
};

const styles = StyleSheet.create({
  container: { padding: 16, gap: 10 },
  title: { fontSize: 18, fontWeight: "700", color: "#0F172A" },
  sub: { fontSize: 15, fontWeight: "700", marginTop: 10, color: "#1E293B" },
  input: { backgroundColor: "#FFF", borderWidth: 1, borderColor: "#CBD5E1", borderRadius: 8, padding: 11 },
  btn: { backgroundColor: "#4F46E5", padding: 13, borderRadius: 10, alignItems: "center" },
  btnTxt: { color: "#FFF", fontWeight: "700" },
  status: { color: "#047857", backgroundColor: "#ECFDF5", padding: 8, borderRadius: 6 },
  card: { backgroundColor: "#FFF", padding: 12, borderRadius: 10, borderWidth: 1, borderColor: "#E2E8F0" },
  cardTitle: { fontWeight: "700", color: "#0F172A" },
  cardSub: { fontSize: 12, color: "#64748B", marginTop: 2 },
});
