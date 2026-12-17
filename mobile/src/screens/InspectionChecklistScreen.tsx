import React, { useState } from "react";
import { ScrollView, StyleSheet, Text, TouchableOpacity, View } from "react-native";

const CATEGORIES = [
  "Engine",
  "Brakes",
  "Tyres",
  "Battery",
  "Suspension",
  "Electrical systems",
  "Body condition",
  "Paint and exterior",
  "Accident damage",
  "Documents",
  "Insurance",
  "General condition",
];

type Rating = "good" | "fair" | "poor" | "not_applicable";

export const InspectionChecklistScreen: React.FC = () => {
  const [ratings, setRatings] = useState<Record<string, Rating>>({});

  return (
    <ScrollView contentContainerStyle={styles.container}>
      <Text style={styles.title}>12-Category Inspection Checklist</Text>
      {CATEGORIES.map((cat) => (
        <View key={cat} style={styles.card}>
          <Text style={styles.cat}>{cat}</Text>
          <View style={styles.row}>
            {(["good", "fair", "poor", "not_applicable"] as Rating[]).map((r) => (
              <TouchableOpacity
                key={r}
                style={[styles.pill, ratings[cat] === r && styles.pillActive]}
                onPress={() => setRatings((prev) => ({ ...prev, [cat]: r }))}
              >
                <Text style={ratings[cat] === r ? styles.pillActiveTxt : styles.pillTxt}>
                  {r === "not_applicable" ? "N/A" : r.toUpperCase()}
                </Text>
              </TouchableOpacity>
            ))}
          </View>
        </View>
      ))}
    </ScrollView>
  );
};

const styles = StyleSheet.create({
  container: { padding: 16, gap: 10 },
  title: { fontSize: 18, fontWeight: "700", color: "#0F172A" },
  card: { backgroundColor: "#FFFFFF", padding: 12, borderRadius: 10, borderWidth: 1, borderColor: "#E2E8F0", gap: 8 },
  cat: { fontWeight: "600", color: "#1E293B" },
  row: { flexDirection: "row", gap: 6 },
  pill: { flex: 1, paddingVertical: 6, borderRadius: 6, backgroundColor: "#F1F5F9", alignItems: "center" },
  pillActive: { backgroundColor: "#4F46E5" },
  pillTxt: { fontSize: 11, fontWeight: "600", color: "#475569" },
  pillActiveTxt: { fontSize: 11, fontWeight: "700", color: "#FFFFFF" },
});
