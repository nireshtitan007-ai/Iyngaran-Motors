import React, { useCallback, useEffect, useState } from "react";
import { FileDown, Plus } from "lucide-react";
import { ApiClientError, apiDownload, apiRequest } from "../../api/client";
import { AppShell } from "../../components/layout/AppShell";
import { Button, Input } from "../../components/ui/FormControls";
import { useAuth } from "../../stores/authStore";

interface SaleItem {
  id: string;
  sale_number: string;
  customer_id?: string;
  customer_name?: string | null;
  vehicle_id?: string;
  vehicle_code?: string | null;
  negotiated_selling_price_paise: number;
  verified_paid_paise: number;
  pending_amount_paise: number;
  payment_status: string;
  sale_status: string;
  gross_profit_paise?: number | null;
}

interface CustomerOption {
  id: string;
  name: string;
  mobile_number: string;
}

interface VehicleOption {
  id: string;
  vehicle_code: string;
  brand: string;
  model: string;
  selling_price_paise: number;
  availability_status: string;
}

const formatInr = (paise: number) =>
  new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 0 }).format(
    paise / 100
  );

export const SalesPage: React.FC = () => {
  const { activeBusiness } = useAuth();
  const [sales, setSales] = useState<SaleItem[]>([]);
  const [customers, setCustomers] = useState<CustomerOption[]>([]);
  const [vehicles, setVehicles] = useState<VehicleOption[]>([]);
  const [customerId, setCustomerId] = useState("");
  const [vehicleId, setVehicleId] = useState("");
  const [priceInr, setPriceInr] = useState("");
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    if (!activeBusiness) return;
    const [saleList, custList, vehList] = await Promise.all([
      apiRequest<SaleItem[]>("/sales", { requireTenant: true }).catch(() => []),
      apiRequest<CustomerOption[]>("/crm/customers", { requireTenant: true }).catch(() => []),
      apiRequest<VehicleOption[]>("/vehicles?availability_status=available", { requireTenant: true }).catch(() => []),
    ]);
    setSales(saleList);
    setCustomers(custList);
    setVehicles(vehList);
    if (custList[0] && !customerId) setCustomerId(custList[0].id);
    if (vehList[0] && !vehicleId) {
      setVehicleId(vehList[0].id);
      setPriceInr(String(Math.round(vehList[0].selling_price_paise / 100)));
    }
  }, [activeBusiness, customerId, vehicleId]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const handleCreateSale = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      await apiRequest("/sales", {
        method: "POST",
        requireTenant: true,
        headers: { "Idempotency-Key": `web-sale-${vehicleId}-${Date.now()}` },
        body: JSON.stringify({
          customer_id: customerId,
          vehicle_id: vehicleId,
          negotiated_selling_price_paise: Math.round(Number(priceInr || 0) * 100),
          sale_status: "confirmed",
        }),
      });
      await loadData();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to create sale");
    }
  };

  return (
    <AppShell>
      <div className="space-y-6">
        <div>
          <h1 className="text-xl font-bold text-slate-900">Sales & Commercial Bills</h1>
          <p className="text-sm text-slate-500">
            Atomic vehicle locking prevents double-selling; balances reconcile strictly from verified payments.
          </p>
        </div>

        <form onSubmit={handleCreateSale} className="rounded-2xl border border-slate-200 bg-white p-5 space-y-4 shadow-xs">
          <h2 className="text-sm font-semibold text-slate-900">New Vehicle Sale</h2>
          {error && (
            <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
              {error}
            </div>
          )}
          <div className="grid gap-3 sm:grid-cols-4">
            <div className="space-y-1.5">
              <label className="block text-sm font-medium text-slate-700">Customer</label>
              <select
                value={customerId}
                onChange={(e) => setCustomerId(e.target.value)}
                required
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-sm"
              >
                {customers.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name} ({c.mobile_number})
                  </option>
                ))}
              </select>
            </div>
            <div className="space-y-1.5 sm:col-span-2">
              <label className="block text-sm font-medium text-slate-700">Available Vehicle</label>
              <select
                value={vehicleId}
                onChange={(e) => {
                  setVehicleId(e.target.value);
                  const found = vehicles.find((v) => v.id === e.target.value);
                  if (found) setPriceInr(String(Math.round(found.selling_price_paise / 100)));
                }}
                required
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-sm"
              >
                {vehicles.map((v) => (
                  <option key={v.id} value={v.id}>
                    {v.vehicle_code} — {v.brand} {v.model} ({formatInr(v.selling_price_paise)})
                  </option>
                ))}
              </select>
            </div>
            <Input
              label="Negotiated Price (INR)"
              type="number"
              required
              value={priceInr}
              onChange={(e) => setPriceInr(e.target.value)}
            />
          </div>
          <div className="flex justify-end">
            <Button type="submit" disabled={!customerId || !vehicleId}>
              <Plus className="h-4 w-4" />
              Confirm Sale
            </Button>
          </div>
        </form>

        <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-xs">
          <table className="min-w-full divide-y divide-slate-200 text-sm">
            <thead className="bg-slate-50 text-left text-xs font-semibold uppercase text-slate-600">
              <tr>
                <th className="px-4 py-3">Sale #</th>
                <th className="px-4 py-3">Customer / Vehicle</th>
                <th className="px-4 py-3">Selling Price</th>
                <th className="px-4 py-3">Verified Paid</th>
                <th className="px-4 py-3">Pending</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3 text-right">Document</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {sales.map((s) => (
                <tr key={s.id}>
                  <td className="px-4 py-3 font-semibold text-slate-900">{s.sale_number}</td>
                  <td className="px-4 py-3">
                    <div className="font-medium text-slate-800">{s.customer_name || s.customer_id}</div>
                    <div className="text-xs text-slate-500">{s.vehicle_code || s.vehicle_id}</div>
                  </td>
                  <td className="px-4 py-3 font-medium">{formatInr(s.negotiated_selling_price_paise)}</td>
                  <td className="px-4 py-3 text-emerald-700">{formatInr(s.verified_paid_paise)}</td>
                  <td className="px-4 py-3 text-amber-700">{formatInr(s.pending_amount_paise)}</td>
                  <td className="px-4 py-3 text-xs uppercase">
                    {s.sale_status} · {s.payment_status}
                  </td>
                  <td className="px-4 py-3 text-right">
                    <Button
                      variant="secondary"
                      className="px-2.5 py-1 text-xs"
                      onClick={() =>
                        void apiDownload(`/sales/${s.id}/invoice.pdf`, `sale-${s.sale_number}.pdf`)
                      }
                    >
                      <FileDown className="h-3.5 w-3.5" />
                      Bill PDF
                    </Button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </AppShell>
  );
};
