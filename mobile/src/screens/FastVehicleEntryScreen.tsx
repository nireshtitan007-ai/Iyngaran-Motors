import React, { useEffect, useState } from "react";
import { ScrollView, StyleSheet, Text, TextInput, TouchableOpacity, View } from "react-native";
import * as DocumentPicker from "expo-document-picker";
import * as ImagePicker from "expo-image-picker";
import { mobileApi } from "../api/client";
import { enqueueMutation } from "../db/offlineQueue";

export const FastVehicleEntryScreen: React.FC = () => {
  const [branchId, setBranchId] = useState("");
  const [conditionType, setConditionType] = useState<"new" | "used">("used");
  const [brand, setBrand] = useState("");
  const [model, setModel] = useState("");
  const [year, setYear] = useState("2025");
  const [regNo, setRegNo] = useState("");
  const [colour, setColour] = useState("");
  const [sellingInr, setSellingInr] = useState("");
  const [photoCount, setPhotoCount] = useState(0);
  const [docCount, setDocCount] = useState(0);
  const [status, setStatus] = useState<string | null>(null);

  useEffect(() => {
    mobileApi<{ id: string }[]>("/branches", { requireTenant: true })
      .then((list) => {
        if (list[0]) setBranchId(list[0].id);
      })
      .catch(() => undefined);
  }, []);

  const pickPhoto = async () => {
    const res = await ImagePicker.launchCameraAsync({ quality: 0.7 });
    if (!res.canceled) setPhotoCount((c) => c + res.assets.length);
  };

  const scanDocument = async () => {
    const res = await DocumentPicker.getDocumentAsync({ type: ["application/pdf", "image/*"] });
    if (!res.canceled) setDocCount((c) => c + res.assets.length);
  };

  const handleSave = async () => {
    const payload = {
      branch_id: branchId,
      category: "motorcycle",
      condition_type: conditionType,
      brand,
      model,
      manufacturing_year: Number(year),
      registration_number: regNo.trim() || null,
      colour,
      selling_price_paise: Math.round(Number(sellingInr || 0) * 100),
    };
    try {
      await mobileApi("/vehicles", {
        method: "POST",
        requireTenant: true,
        body: JSON.stringify(payload),
      });
      setStatus("Saved directly to server!");
    } catch {
      await enqueueMutation({ operation: "vehicle.create", payload });
      setStatus("Offline: Queued in local SQLite outbox for sync.");
    }
  };

  return (
    <ScrollView contentContainerStyle={styles.container}>
      <Text style={styles.title}>Fast Vehicle Entry</Text>
      <View style={styles.toggleRow}>
        {(["used", "new"] as const).map((t) => (
          <TouchableOpacity
            key={t}
            style={[styles.toggleBtn, conditionType === t && styles.toggleActive]}
            onPress={() => setConditionType(t)}
          >
            <Text style={conditionType === t ? styles.toggleActiveTxt : styles.toggleTxt}>
              {t.toUpperCase()}
            </Text>
          </TouchableOpacity>
        ))}
      </View>

      <TextInput style={styles.input} placeholder="Brand (e.g. Honda)" value={brand} onChangeText={setBrand} />
      <TextInput style={styles.input} placeholder="Model (e.g. Activa 6G)" value={model} onChangeText={setModel} />
      <TextInput style={styles.input} placeholder="Year" keyboardType="numeric" value={year} onChangeText={setYear} />
      <TextInput
        style={styles.input}
        placeholder={conditionType === "new" ? "Reg No (Optional)" : "Registration Number"}
        value={regNo}
        onChangeText={setRegNo}
      />
      <TextInput style={styles.input} placeholder="Colour" value={colour} onChangeText={setColour} />
      <TextInput
        style={styles.input}
        placeholder="Selling Price (INR)"
        keyboardType="numeric"
        value={sellingInr}
        onChangeText={setSellingInr}
      />

      <View style={styles.toggleRow}>
        <TouchableOpacity style={styles.secondaryBtn} onPress={() => void pickPhoto()}>
          <Text>Capture Photo ({photoCount})</Text>
        </TouchableOpacity>
        <TouchableOpacity style={styles.secondaryBtn} onPress={() => void scanDocument()}>
          <Text>Scan RC/Doc ({docCount})</Text>
        </TouchableOpacity>
      </View>

      {status ? <Text style={styles.status}>{status}</Text> : null}

      <TouchableOpacity style={styles.primaryBtn} onPress={() => void handleSave()}>
        <Text style={styles.primaryTxt}>Save Vehicle</Text>
      </TouchableOpacity>
    </ScrollView>
  );
};

const styles = StyleSheet.create({
  container: { padding: 16, gap: 10 },
  title: { fontSize: 18, fontWeight: "700", color: "#0F172A" },
  toggleRow: { flexDirection: "row", gap: 8 },
  toggleBtn: { flex: 1, padding: 10, borderRadius: 8, backgroundColor: "#E2E8F0", alignItems: "center" },
  toggleActive: { backgroundColor: "#4F46E5" },
  toggleTxt: { fontWeight: "600", color: "#334155" },
  toggleActiveTxt: { fontWeight: "700", color: "#FFFFFF" },
  input: {
    backgroundColor: "#FFFFFF",
    borderWidth: 1,
    borderColor: "#CBD5E1",
    borderRadius: 8,
    padding: 11,
  },
  secondaryBtn: {
    flex: 1,
    backgroundColor: "#FFFFFF",
    borderWidth: 1,
    borderColor: "#CBD5E1",
    padding: 11,
    borderRadius: 8,
    alignItems: "center",
  },
  primaryBtn: { backgroundColor: "#4F46E5", padding: 14, borderRadius: 10, alignItems: "center" },
  primaryTxt: { color: "#FFFFFF", fontWeight: "700" },
  status: { color: "#047857", backgroundColor: "#ECFDF5", padding: 10, borderRadius: 8, fontSize: 13 },
});
