import React, { useCallback, useEffect, useState } from "react";
import { apiRequest } from "../../api/client";
import { AppShell } from "../../components/layout/AppShell";
import { useAuth } from "../../stores/authStore";

interface AnalyticsData {
  total_vehicles: number;
  available_vehicles: number;
  reserved_vehicles: number;
  sold_vehicles: number;
  new_inventory_count: number;
  used_inventory_count: number;
  total_customers: number;
  new_enquiries: number;
  converted_leads: number;
  monthly_sales_count: number;
  revenue_paise: number;
  gross_profit_paise?: number | null;
  pending_payments_paise: number;
  ageing_buckets: Record<string, number>;
  salesperson_performance: {
    salesperson_id: string;
    salesperson_name: string;
    sales_count: number;
    revenue_paise: number;
    leads_assigned: number;
    leads_converted: number;
  }[];
}

interface BranchOption {
  id: string;
  name: string;
}

const formatInr = (paise: number) =>
  new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 0 }).format(
    paise / 100
  );

export const AnalyticsPage: React.FC = () => {
  const { activeBusiness } = useAuth();
  const [data, setData] = useState<AnalyticsData | null>(null);
  const [branches, setBranches] = useState<BranchOption[]>([]);
  const [branchId, setBranchId] = useState("");
  const [category, setCategory] = useState("");

  const loadData = useCallback(async () => {
    if (!activeBusiness) return;
    const params = new URLSearchParams();
    if (branchId) params.set("branch_id", branchId);
    if (category) params.set("category", category);
    const qs = params.toString() ? `?${params.toString()}` : "";

    const [dash, brs] = await Promise.all([
      apiRequest<AnalyticsData>(`/analytics/dashboard${qs}`, { requireTenant: true }).catch(() => null),
      apiRequest<BranchOption[]>("/branches", { requireTenant: true }).catch(() => []),
    ]);
    setData(dash);
    setBranches(brs);
  }, [activeBusiness, branchId, category]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  return (
    <AppShell>
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-xl font-bold text-slate-900">Business Analytics Dashboard</h1>
            <p className="text-sm text-slate-500">
              Real-time dealership KPIs scoped strictly to your authorized business and branches.
            </p>
          </div>
          <div className="flex gap-2">
            <select
              value={branchId}
              onChange={(e) => setBranchId(e.target.value)}
              className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
            >
              <option value="">All Branches</option>
              {branches.map((b) => (
                <option key={b.id} value={b.id}>
                  {b.name}
                </option>
              ))}
            </select>
            <select
              value={category}
              onChange={(e) => setCategory(e.target.value)}
              className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
            >
              <option value="">All Categories</option>
              <option value="motorcycle">Motorcycles</option>
              <option value="scooter">Scooters</option>
              <option value="electric_two_wheeler">Electric Two-Wheelers</option>
            </select>
          </div>
        </div>

        {!data ? (
          <div className="rounded-2xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-500">
            Analytics unavailable for your current role or still loading.
          </div>
        ) : (
          <>
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <div className="rounded-xl border border-slate-200 bg-white p-4">
                <div className="text-xs text-slate-500">Inventory (Avail / Res / Sold)</div>
                <div className="mt-1 text-xl font-bold text-slate-900">
                  {data.total_vehicles}{" "}
                  <span className="text-xs font-normal text-slate-500">
                    ({data.available_vehicles} / {data.reserved_vehicles} / {data.sold_vehicles})
                  </span>
                </div>
                <div className="mt-1 text-xs text-slate-500">
                  New: {data.new_inventory_count} · Used: {data.used_inventory_count}
                </div>
              </div>

              <div className="rounded-xl border border-slate-200 bg-white p-4">
                <div className="text-xs text-slate-500">Revenue ({data.monthly_sales_count} Sales)</div>
                <div className="mt-1 text-xl font-bold text-indigo-700">{formatInr(data.revenue_paise)}</div>
                <div className="mt-1 text-xs text-amber-700">
                  Pending: {formatInr(data.pending_payments_paise)}
                </div>
              </div>

              <div className="rounded-xl border border-slate-200 bg-white p-4">
                <div className="text-xs text-slate-500">Gross Profit</div>
                <div className="mt-1 text-xl font-bold text-emerald-700">
                  {data.gross_profit_paise !== null && data.gross_profit_paise !== undefined
                    ? formatInr(data.gross_profit_paise)
                    : "Restricted"}
                </div>
              </div>

              <div className="rounded-xl border border-slate-200 bg-white p-4">
                <div className="text-xs text-slate-500">CRM & Conversions</div>
                <div className="mt-1 text-xl font-bold text-slate-900">{data.total_customers} Customers</div>
                <div className="mt-1 text-xs text-slate-500">
                  New Leads: {data.new_enquiries} · Converted: {data.converted_leads}
                </div>
              </div>
            </div>

            <div className="grid gap-6 lg:grid-cols-2">
              <section className="rounded-2xl border border-slate-200 bg-white p-5">
                <h2 className="mb-3 text-base font-semibold text-slate-900">Unsold Inventory Ageing</h2>
                <div className="grid grid-cols-4 gap-3 text-center">
                  {[
                    ["0–15 Days", data.ageing_buckets["0_15"] ?? 0],
                    ["16–30 Days", data.ageing_buckets["16_30"] ?? 0],
                    ["31–60 Days", data.ageing_buckets["31_60"] ?? 0],
                    ["60+ Days", data.ageing_buckets["60_plus"] ?? 0],
                  ].map(([lbl, cnt]) => (
                    <div key={String(lbl)} className="rounded-xl border border-slate-100 bg-slate-50 p-3">
                      <div className="text-xs text-slate-500">{lbl}</div>
                      <div className="mt-1 text-lg font-bold text-slate-900">{cnt}</div>
                    </div>
                  ))}
                </div>
              </section>

              <section className="rounded-2xl border border-slate-200 bg-white p-5">
                <h2 className="mb-3 text-base font-semibold text-slate-900">Salesperson Performance</h2>
                <div className="space-y-2 text-sm">
                  {data.salesperson_performance.map((sp) => (
                    <div key={sp.salesperson_id} className="flex items-center justify-between rounded-lg border border-slate-100 px-3 py-2">
                      <div>
                        <div className="font-semibold text-slate-900">{sp.salesperson_name}</div>
                        <div className="text-xs text-slate-500">
                          Leads: {sp.leads_assigned} (Converted: {sp.leads_converted})
                        </div>
                      </div>
                      <div className="text-right">
                        <div className="font-semibold text-indigo-700">{formatInr(sp.revenue_paise)}</div>
                        <div className="text-xs text-slate-500">{sp.sales_count} sales</div>
                      </div>
                    </div>
                  ))}
                </div>
              </section>
            </div>
          </>
        )}
      </div>
    </AppShell>
  );
};
