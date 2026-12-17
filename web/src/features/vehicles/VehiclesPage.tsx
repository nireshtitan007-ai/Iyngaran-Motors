import React, { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Plus, Search } from "lucide-react";
import { apiRequest } from "../../api/client";
import { AppShell } from "../../components/layout/AppShell";
import { Button } from "../../components/ui/FormControls";
import { useAuth } from "../../stores/authStore";

interface VehicleItem {
  id: string;
  vehicle_code: string;
  category: string;
  condition_type: string;
  brand: string;
  model: string;
  variant?: string | null;
  manufacturing_year: number;
  registration_number?: string | null;
  colour: string;
  odometer_reading_km: number;
  selling_price_paise: number;
  availability_status: string;
  latest_inspection_status?: string | null;
}

const formatInr = (paise: number) =>
  new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 0 }).format(
    paise / 100
  );

export const VehiclesPage: React.FC = () => {
  const { activeBusiness } = useAuth();
  const [vehicles, setVehicles] = useState<VehicleItem[]>([]);
  const [search, setSearch] = useState("");
  const [condition, setCondition] = useState("");
  const [status, setStatus] = useState("");
  const [loading, setLoading] = useState(true);

  const loadVehicles = useCallback(async () => {
    if (!activeBusiness) return;
    setLoading(true);
    const params = new URLSearchParams();
    if (search.trim()) params.set("search", search.trim());
    if (condition) params.set("condition_type", condition);
    if (status) params.set("availability_status", status);
    const qs = params.toString() ? `?${params.toString()}` : "";
    try {
      const data = await apiRequest<VehicleItem[]>(`/vehicles${qs}`, { requireTenant: true });
      setVehicles(data);
    } finally {
      setLoading(false);
    }
  }, [activeBusiness, search, condition, status]);

  useEffect(() => {
    void loadVehicles();
  }, [loadVehicles]);

  const handleQuickTransition = async (vehicleId: string, toStatus: string) => {
    await apiRequest(`/inventory/${vehicleId}/transition`, {
      method: "POST",
      requireTenant: true,
      body: JSON.stringify({ to_status: toStatus, reason: "Updated from inventory table" }),
    });
    await loadVehicles();
  };

  return (
    <AppShell>
      <div className="space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-xl font-bold text-slate-900">Vehicles & Inventory</h1>
            <p className="text-sm text-slate-500">
              Manage new & used two-wheelers across branches and inventory states.
            </p>
          </div>
          <Link to="/vehicles/new">
            <Button>
              <Plus className="h-4 w-4" />
              Add Vehicle
            </Button>
          </Link>
        </div>

        <div className="grid gap-3 rounded-xl border border-slate-200 bg-white p-4 sm:grid-cols-4">
          <div className="relative sm:col-span-2">
            <Search className="absolute left-3 top-3 h-4 w-4 text-slate-400" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search code, reg no, chassis, brand or model..."
              className="w-full rounded-lg border border-slate-300 pl-9 pr-3 py-2 text-sm focus:border-indigo-500 focus:outline-none"
            />
          </div>
          <select
            value={condition}
            onChange={(e) => setCondition(e.target.value)}
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
          >
            <option value="">All Conditions (New & Used)</option>
            <option value="new">New Vehicles</option>
            <option value="used">Used Vehicles</option>
          </select>
          <select
            value={status}
            onChange={(e) => setStatus(e.target.value)}
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
          >
            <option value="">All Statuses</option>
            <option value="draft">Draft</option>
            <option value="pending_inspection">Pending Inspection</option>
            <option value="under_preparation">Under Preparation</option>
            <option value="available">Available</option>
            <option value="reserved">Reserved</option>
            <option value="sold">Sold</option>
            <option value="delivered">Delivered</option>
            <option value="returned">Returned</option>
            <option value="archived">Archived</option>
          </select>
        </div>

        <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-xs">
          <table className="min-w-full divide-y divide-slate-200 text-sm">
            <thead className="bg-slate-50 text-left text-xs font-semibold uppercase tracking-wide text-slate-600">
              <tr>
                <th className="px-4 py-3">Vehicle</th>
                <th className="px-4 py-3">Reg / Type</th>
                <th className="px-4 py-3">Odometer</th>
                <th className="px-4 py-3">Selling Price</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Inspection</th>
                <th className="px-4 py-3 text-right">Quick Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {loading ? (
                <tr>
                  <td colSpan={7} className="px-4 py-8 text-center text-slate-500">
                    Loading vehicles...
                  </td>
                </tr>
              ) : vehicles.length === 0 ? (
                <tr>
                  <td colSpan={7} className="px-4 py-8 text-center text-slate-500">
                    No vehicles found. Click &ldquo;Add Vehicle&rdquo; to create your first record.
                  </td>
                </tr>
              ) : (
                vehicles.map((v) => (
                  <tr key={v.id} className="hover:bg-slate-50/60">
                    <td className="px-4 py-3">
                      <div className="font-semibold text-slate-900">
                        {v.brand} {v.model} {v.variant ?? ""}
                      </div>
                      <div className="text-xs text-slate-500">
                        {v.vehicle_code} · {v.manufacturing_year} · {v.colour}
                      </div>
                    </td>
                    <td className="px-4 py-3">
                      <div className="font-medium text-slate-800">
                        {v.registration_number || "Unregistered (New)"}
                      </div>
                      <div className="text-xs uppercase text-slate-500">
                        {v.condition_type} · {v.category.replace(/_/g, " ")}
                      </div>
                    </td>
                    <td className="px-4 py-3 text-slate-700">
                      {v.odometer_reading_km.toLocaleString("en-IN")} km
                    </td>
                    <td className="px-4 py-3 font-semibold text-slate-900">
                      {formatInr(v.selling_price_paise)}
                    </td>
                    <td className="px-4 py-3">
                      <span className="inline-flex rounded-full bg-indigo-50 px-2.5 py-0.5 text-xs font-medium text-indigo-700">
                        {v.availability_status.replace(/_/g, " ")}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-600">
                      {v.latest_inspection_status || "None"}
                    </td>
                    <td className="px-4 py-3 text-right">
                      {v.availability_status === "pending_inspection" && (
                        <button
                          onClick={() => void handleQuickTransition(v.id, "available")}
                          className="text-xs font-semibold text-indigo-600 hover:text-indigo-800 cursor-pointer"
                        >
                          Mark Available
                        </button>
                      )}
                      {v.availability_status === "under_preparation" && (
                        <button
                          onClick={() => void handleQuickTransition(v.id, "available")}
                          className="text-xs font-semibold text-emerald-600 hover:text-emerald-800 cursor-pointer"
                        >
                          Make Available
                        </button>
                      )}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </AppShell>
  );
};
