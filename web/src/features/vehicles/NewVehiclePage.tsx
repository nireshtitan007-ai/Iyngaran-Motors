import React, { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { AlertTriangle, CheckCircle2 } from "lucide-react";
import { ApiClientError, apiRequest } from "../../api/client";
import { AppShell } from "../../components/layout/AppShell";
import { Button, Input } from "../../components/ui/FormControls";
import { useAuth } from "../../stores/authStore";

interface BranchItem {
  id: string;
  name: string;
  code: string;
}

export const NewVehiclePage: React.FC = () => {
  const navigate = useNavigate();
  const { activeBusiness } = useAuth();
  const [branches, setBranches] = useState<BranchItem[]>([]);
  const [conditionType, setConditionType] = useState<"new" | "used">("used");
  const [branchId, setBranchId] = useState("");
  const [category, setCategory] = useState("motorcycle");
  const [brand, setBrand] = useState("");
  const [model, setModel] = useState("");
  const [variant, setVariant] = useState("");
  const [year, setYear] = useState("2025");
  const [regNo, setRegNo] = useState("");
  const [chassisNo, setChassisNo] = useState("");
  const [engineNo, setEngineNo] = useState("");
  const [fuelType, setFuelType] = useState("petrol");
  const [colour, setColour] = useState("");
  const [odometer, setOdometer] = useState("0");
  const [purchaseInr, setPurchaseInr] = useState("0");
  const [sellingInr, setSellingInr] = useState("");
  const [description, setDescription] = useState("");
  const [dupMessage, setDupMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (!activeBusiness) return;
    apiRequest<BranchItem[]>("/branches", { requireTenant: true }).then((list) => {
      setBranches(list);
      if (list.length > 0) setBranchId(list[0].id);
    });
  }, [activeBusiness]);

  const checkDuplicates = async () => {
    setDupMessage(null);
    if (!regNo && !chassisNo && !engineNo) return;
    const res = await apiRequest<{ has_duplicates: boolean; conflicts: { field: string; vehicle_code: string }[] }>(
      "/vehicles/check-duplicate",
      {
        method: "POST",
        requireTenant: true,
        body: JSON.stringify({
          registration_number: regNo || null,
          chassis_number: chassisNo || null,
          engine_number: engineNo || null,
        }),
      }
    );
    if (res.has_duplicates) {
      setDupMessage(
        `Duplicate detected on ${res.conflicts.map((c) => `${c.field} (${c.vehicle_code})`).join(", ")}`
      );
    } else {
      setDupMessage("No duplicates found.");
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      await apiRequest("/vehicles", {
        method: "POST",
        requireTenant: true,
        body: JSON.stringify({
          branch_id: branchId,
          category,
          condition_type: conditionType,
          brand,
          model,
          variant: variant || null,
          manufacturing_year: Number(year),
          registration_number: regNo.trim() || null,
          chassis_number: chassisNo.trim() || null,
          engine_number: engineNo.trim() || null,
          fuel_type: fuelType,
          colour,
          odometer_reading_km: conditionType === "new" ? 0 : Number(odometer || 0),
          purchase_price_paise: Math.round(Number(purchaseInr || 0) * 100),
          selling_price_paise: Math.round(Number(sellingInr || 0) * 100),
          description: description || null,
        }),
      });
      navigate("/vehicles");
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to save vehicle");
    } finally {
      setLoading(false);
    }
  };

  return (
    <AppShell>
      <div className="mx-auto max-w-3xl rounded-2xl border border-slate-200 bg-white p-6 shadow-xs">
        <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-xl font-bold text-slate-900">Fast Vehicle Entry</h1>
            <p className="text-sm text-slate-500">
              Choose New or Used template. Registration number is optional for new vehicles.
            </p>
          </div>
          <div className="inline-flex rounded-lg border border-slate-200 bg-slate-100 p-1">
            {(["used", "new"] as const).map((t) => (
              <button
                key={t}
                type="button"
                onClick={() => setConditionType(t)}
                className={`rounded-md px-4 py-1.5 text-sm font-semibold capitalize cursor-pointer ${
                  conditionType === t ? "bg-white text-indigo-700 shadow-xs" : "text-slate-600"
                }`}
              >
                {t} Two-Wheeler
              </button>
            ))}
          </div>
        </div>

        {error && (
          <div className="mb-4 rounded-lg border border-red-200 bg-red-50 px-3.5 py-2.5 text-sm text-red-700">
            {error}
          </div>
        )}
        {dupMessage && (
          <div
            className={`mb-4 flex items-center gap-2 rounded-lg border px-3.5 py-2.5 text-sm ${
              dupMessage.startsWith("Duplicate")
                ? "border-amber-200 bg-amber-50 text-amber-800"
                : "border-emerald-200 bg-emerald-50 text-emerald-800"
            }`}
          >
            {dupMessage.startsWith("Duplicate") ? (
              <AlertTriangle className="h-4 w-4" />
            ) : (
              <CheckCircle2 className="h-4 w-4" />
            )}
            {dupMessage}
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="grid gap-4 sm:grid-cols-3">
            <div className="space-y-1.5">
              <label className="block text-sm font-medium text-slate-700">Branch</label>
              <select
                value={branchId}
                onChange={(e) => setBranchId(e.target.value)}
                required
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-sm"
              >
                {branches.map((b) => (
                  <option key={b.id} value={b.id}>
                    {b.name} ({b.code})
                  </option>
                ))}
              </select>
            </div>
            <div className="space-y-1.5">
              <label className="block text-sm font-medium text-slate-700">Category</label>
              <select
                value={category}
                onChange={(e) => setCategory(e.target.value)}
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-sm"
              >
                <option value="motorcycle">Motorcycle</option>
                <option value="scooter">Scooter</option>
                <option value="electric_two_wheeler">Electric Two-Wheeler</option>
                <option value="other">Other</option>
              </select>
            </div>
            <div className="space-y-1.5">
              <label className="block text-sm font-medium text-slate-700">Fuel Type</label>
              <select
                value={fuelType}
                onChange={(e) => setFuelType(e.target.value)}
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-sm"
              >
                <option value="petrol">Petrol</option>
                <option value="electric">Electric</option>
                <option value="cng">CNG</option>
                <option value="hybrid">Hybrid</option>
              </select>
            </div>
          </div>

          <div className="grid gap-4 sm:grid-cols-4">
            <Input label="Brand" required value={brand} onChange={(e) => setBrand(e.target.value)} placeholder="Honda" />
            <Input label="Model" required value={model} onChange={(e) => setModel(e.target.value)} placeholder="Activa 6G" />
            <Input label="Variant" value={variant} onChange={(e) => setVariant(e.target.value)} placeholder="DLX" />
            <Input label="Year" type="number" required value={year} onChange={(e) => setYear(e.target.value)} />
          </div>

          <div className="grid gap-4 sm:grid-cols-3">
            <Input
              label={conditionType === "new" ? "Registration No (Optional)" : "Registration Number"}
              value={regNo}
              onChange={(e) => setRegNo(e.target.value)}
              onBlur={() => void checkDuplicates()}
              placeholder="TN09AB1234"
            />
            <Input
              label="Chassis Number"
              value={chassisNo}
              onChange={(e) => setChassisNo(e.target.value)}
              onBlur={() => void checkDuplicates()}
            />
            <Input
              label="Engine Number"
              value={engineNo}
              onChange={(e) => setEngineNo(e.target.value)}
              onBlur={() => void checkDuplicates()}
            />
          </div>

          <div className="grid gap-4 sm:grid-cols-4">
            <Input label="Colour" required value={colour} onChange={(e) => setColour(e.target.value)} placeholder="Matte Grey" />
            {conditionType === "used" && (
              <Input
                label="Odometer (km)"
                type="number"
                required
                value={odometer}
                onChange={(e) => setOdometer(e.target.value)}
              />
            )}
            <Input
              label="Purchase Price (INR)"
              type="number"
              value={purchaseInr}
              onChange={(e) => setPurchaseInr(e.target.value)}
            />
            <Input
              label="Selling Price (INR)"
              type="number"
              required
              value={sellingInr}
              onChange={(e) => setSellingInr(e.target.value)}
            />
          </div>

          <div className="space-y-1.5">
            <label className="block text-sm font-medium text-slate-700">Notes / Description</label>
            <textarea
              rows={2}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              className="w-full rounded-lg border border-slate-300 px-3.5 py-2 text-sm focus:border-indigo-500 focus:outline-none"
            />
          </div>

          <div className="flex justify-end gap-3 pt-2">
            <Button type="button" variant="secondary" onClick={() => navigate("/vehicles")}>
              Cancel
            </Button>
            <Button type="submit" loading={loading}>
              Save Vehicle
            </Button>
          </div>
        </form>
      </div>
    </AppShell>
  );
};
