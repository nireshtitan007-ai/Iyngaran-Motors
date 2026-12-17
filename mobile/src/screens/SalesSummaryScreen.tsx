import React, { useEffect, useState } from "react";
import { ScrollView, StyleSheet, Text, View } from "react-native";
import { mobileApi } from "../api/client";

interface SaleRow {
  id: string;
  sale_number: string;
  customer_name?: string;
  vehicle_code?: string;
  negotiated_selling_price_paise: number;
  pending_amount_paise: number;
  payment_status: string;
}

export const SalesSummaryScreen: React.FC = () => {
  const [sales, setSales] = useState<SaleRow[]>([]);

  useEffect(() => {
    mobileApi<SaleRow[]>("/sales", { requireTenant: true }).then(setSales).catch(() => undefined);
  }, []);

  return (
    <ScrollView contentContainerStyle={styles.container}>
      <Text style={styles.title}>Sales & Payment Balances ({sales.length})</Text>
      {sales.map((s) => (
        <View key={s.id} style={styles.card}>
          <Text style={styles.bold}>{s.sale_number} · {s.customer_name || "-"}</Text>
          <Text style={styles.sub}>
            Vehicle: {s.vehicle_code} · Price: ₹{Math.round(s.negotiated_selling_price_paise / 100)}
          </Text>
          <Text style={styles.sub}>
            Pending: ₹{Math.round(s.pending_amount_paise / 100)} ({s.payment_status.toUpperCase()})
          </Text>
        </View>
      ))}
    </ScrollView>
  );
};

const styles = StyleSheet.create({
  container: { padding: 16, gap: 10 },
  title: { fontSize: 18, fontWeight: "700", color: "#0F172A" },
  card: { backgroundColor: "#FFF", padding: 12, borderRadius: 10, borderWidth: 1, borderColor: "#E2E8F0" },
  bold: { fontWeight: "700", color: "#0F172A" },
  sub: { fontSize: 12, color: "#475569", marginTop: 2 },
});
