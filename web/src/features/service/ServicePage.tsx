import React, { useCallback, useEffect, useState } from "react";
import { Bell, CheckCircle2, Plus, Wrench } from "lucide-react";
import { ApiClientError, apiRequest } from "../../api/client";
import { AppShell } from "../../components/layout/AppShell";
import { Button, Input } from "../../components/ui/FormControls";
import { useAuth } from "../../stores/authStore";

interface ServiceRecordItem {
  id: string;
  service_number: string;
  customer_name?: string | null;
  vehicle_snapshot: { registration_number?: string | null; brand_model?: string };
  service_type: string;
  appointment_date: string;
  status: string;
  total_cost_paise: number;
}

interface ReminderItem {
  service_record_id: string;
  reminder_type: string;
  due_date: string;
  customer_name?: string | null;
  customer_mobile?: string | null;
  vehicle_label: string;
}

interface CustomerOption {
  id: string;
  name: string;
  mobile_number: string;
}

interface BranchOption {
  id: string;
  name: string;
}

const formatInr = (paise: number) =>
  new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 0 }).format(
    paise / 100
  );

export const ServicePage: React.FC = () => {
  const { activeBusiness } = useAuth();
  const [records, setRecords] = useState<ServiceRecordItem[]>([]);
  const [reminders, setReminders] = useState<ReminderItem[]>([]);
  const [customers, setCustomers] = useState<CustomerOption[]>([]);
  const [branches, setBranches] = useState<BranchOption[]>([]);
  const [customerId, setCustomerId] = useState("");
  const [vehicleModel, setVehicleModel] = useState("");
  const [regNo, setRegNo] = useState("");
  const [apptDate, setApptDate] = useState(new Date().toISOString().slice(0, 10));
  const [nextDue, setNextDue] = useState("");
  const [error, setError] = useState<string | null>(null);

  const loadAll = useCallback(async () => {
    if (!activeBusiness) return;
    const [recs, rems, custs, brs] = await Promise.all([
      apiRequest<ServiceRecordItem[]>("/service/records", { requireTenant: true }).catch(() => []),
      apiRequest<ReminderItem[]>("/service/reminders", { requireTenant: true }).catch(() => []),
      apiRequest<CustomerOption[]>("/crm/customers", { requireTenant: true }).catch(() => []),
      apiRequest<BranchOption[]>("/branches", { requireTenant: true }).catch(() => []),
    ]);
    setRecords(recs);
    setReminders(rems);
    setCustomers(custs);
    setBranches(brs);
    if (custs[0] && !customerId) setCustomerId(custs[0].id);
  }, [activeBusiness, customerId]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!branches[0]) return;
    setError(null);
    try {
      await apiRequest("/service/records", {
        method: "POST",
        requireTenant: true,
        body: JSON.stringify({
          branch_id: branches[0].id,
          customer_id: customerId,
          vehicle_brand_model: vehicleModel,
          vehicle_registration: regNo || null,
          appointment_date: apptDate,
          next_service_due_date: nextDue || null,
        }),
      });
      setVehicleModel("");
      setRegNo("");
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to create service record");
    }
  };

  const handleComplete = async (id: string) => {
    await apiRequest(`/service/records/${id}`, {
      method: "PATCH",
      requireTenant: true,
      body: JSON.stringify({ status: "completed" }),
    });
    await loadAll();
  };

  return (
    <AppShell>
      <div className="space-y-6">
        <div>
          <h1 className="text-xl font-bold text-slate-900">Service & Maintenance</h1>
          <p className="text-sm text-slate-500">
            Schedule service appointments, log job cards, and monitor service/insurance reminders.
          </p>
        </div>

        <form onSubmit={handleCreate} className="rounded-2xl border border-slate-200 bg-white p-5 space-y-4 shadow-xs">
          <div className="flex items-center gap-2 text-sm font-semibold text-slate-900">
            <Wrench className="h-4 w-4 text-indigo-600" />
            New Service Appointment
          </div>
          {error && (
            <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
              {error}
            </div>
          )}
          <div className="grid gap-3 sm:grid-cols-5">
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
            <Input label="Vehicle Make/Model" required value={vehicleModel} onChange={(e) => setVehicleModel(e.target.value)} placeholder="Honda Activa 6G" />
            <Input label="Reg Number" value={regNo} onChange={(e) => setRegNo(e.target.value)} placeholder="TN09AB1234" />
            <Input label="Appointment Date" type="date" required value={apptDate} onChange={(e) => setApptDate(e.target.value)} />
            <Input label="Next Service Due" type="date" value={nextDue} onChange={(e) => setNextDue(e.target.value)} />
          </div>
          <div className="flex justify-end">
            <Button type="submit" disabled={!customerId}>
              <Plus className="h-4 w-4" />
              Book Service
            </Button>
          </div>
        </form>

        <div className="grid gap-6 lg:grid-cols-3">
          <section className="lg:col-span-2 rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
            <h2 className="mb-3 text-base font-semibold text-slate-900">Job Cards ({records.length})</h2>
            <div className="space-y-2.5">
              {records.map((r) => (
                <div key={r.id} className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 p-3.5 text-sm">
                  <div>
                    <div className="font-semibold text-slate-900">
                      {r.service_number} · {r.vehicle_snapshot.brand_model}{" "}
                      <span className="text-xs font-normal text-slate-500">
                        ({r.vehicle_snapshot.registration_number || "Unregistered"})
                      </span>
                    </div>
                    <div className="text-xs text-slate-500">
                      {r.customer_name} · {r.appointment_date} · Cost: {formatInr(r.total_cost_paise)}
                    </div>
                  </div>
                  <div className="flex items-center gap-2">
                    <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-medium uppercase text-slate-700">
                      {r.status}
                    </span>
                    {r.status !== "completed" && (
                      <Button variant="secondary" className="px-2.5 py-1 text-xs" onClick={() => void handleComplete(r.id)}>
                        <CheckCircle2 className="h-3.5 w-3.5" />
                        Complete
                      </Button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          </section>

          <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
            <div className="mb-3 flex items-center gap-2">
              <Bell className="h-4 w-4 text-amber-600" />
              <h2 className="text-base font-semibold text-slate-900">Upcoming Reminders ({reminders.length})</h2>
            </div>
            <div className="space-y-2">
              {reminders.map((rem, idx) => (
                <div key={`${rem.service_record_id}-${idx}`} className="rounded-lg border border-amber-200 bg-amber-50/40 p-3 text-xs">
                  <div className="font-semibold text-amber-900 uppercase">{rem.reminder_type.replace("_", " ")} · {rem.due_date}</div>
                  <div className="text-slate-700">{rem.vehicle_label}</div>
                  <div className="text-slate-500">{rem.customer_name} ({rem.customer_mobile})</div>
                </div>
              ))}
            </div>
          </section>
        </div>
      </div>
    </AppShell>
  );
};
