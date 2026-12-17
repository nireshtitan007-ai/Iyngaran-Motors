import React, { useCallback, useEffect, useState } from "react";
import { Phone, Plus, UserPlus } from "lucide-react";
import { ApiClientError, apiRequest } from "../../api/client";
import { AppShell } from "../../components/layout/AppShell";
import { Button, Input } from "../../components/ui/FormControls";
import { useAuth } from "../../stores/authStore";

interface CustomerItem {
  id: string;
  name: string;
  mobile_number: string;
  email?: string | null;
  location: { city?: string | null };
}

interface LeadItem {
  id: string;
  customer_id: string;
  customer_name?: string | null;
  customer_mobile?: string | null;
  interested_brand?: string | null;
  interested_model?: string | null;
  lead_source: string;
  lead_status: string;
  follow_up_date?: string | null;
  interactions: { channel: string; summary: string; actor_name: string; created_at: string }[];
}

interface BranchItem {
  id: string;
  name: string;
}

const PIPELINE_STAGES = ["new", "contacted", "interested", "negotiation", "booking", "converted", "lost"];

export const CRMPage: React.FC = () => {
  const { activeBusiness } = useAuth();
  const [customers, setCustomers] = useState<CustomerItem[]>([]);
  const [leads, setLeads] = useState<LeadItem[]>([]);
  const [branches, setBranches] = useState<BranchItem[]>([]);
  const [name, setName] = useState("");
  const [mobile, setMobile] = useState("");
  const [city, setCity] = useState("");
  const [brand, setBrand] = useState("");
  const [model, setModel] = useState("");
  const [error, setError] = useState<string | null>(null);

  const loadAll = useCallback(async () => {
    if (!activeBusiness) return;
    const [custs, leadList, brList] = await Promise.all([
      apiRequest<CustomerItem[]>("/crm/customers", { requireTenant: true }).catch(() => []),
      apiRequest<LeadItem[]>("/crm/leads", { requireTenant: true }).catch(() => []),
      apiRequest<BranchItem[]>("/branches", { requireTenant: true }).catch(() => []),
    ]);
    setCustomers(custs);
    setLeads(leadList);
    setBranches(brList);
  }, [activeBusiness]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const handleCreateCustomerAndLead = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!branches[0]) return;
    setError(null);
    try {
      const cust = await apiRequest<CustomerItem>("/crm/customers", {
        method: "POST",
        requireTenant: true,
        body: JSON.stringify({
          branch_id: branches[0].id,
          name,
          mobile_number: mobile,
          location: { city: city || null },
        }),
      });
      await apiRequest("/crm/leads", {
        method: "POST",
        requireTenant: true,
        body: JSON.stringify({
          branch_id: branches[0].id,
          customer_id: cust.id,
          interested_brand: brand || null,
          interested_model: model || null,
          lead_source: "walk_in",
        }),
      });
      setName("");
      setMobile("");
      setCity("");
      setBrand("");
      setModel("");
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to save customer/lead");
    }
  };

  const handleStageChange = async (leadId: string, leadStatus: string) => {
    await apiRequest(`/crm/leads/${leadId}`, {
      method: "PATCH",
      requireTenant: true,
      body: JSON.stringify({ lead_status: leadStatus }),
    });
    await loadAll();
  };

  return (
    <AppShell>
      <div className="space-y-6">
        <div>
          <h1 className="text-xl font-bold text-slate-900">Customer CRM & Lead Pipeline</h1>
          <p className="text-sm text-slate-500">
            Track showroom enquiries, prevent duplicate mobile entries, and manage lead stages.
          </p>
        </div>

        <form
          onSubmit={handleCreateCustomerAndLead}
          className="rounded-2xl border border-slate-200 bg-white p-5 space-y-4 shadow-xs"
        >
          <div className="flex items-center gap-2 font-semibold text-slate-900 text-sm">
            <UserPlus className="h-4 w-4 text-indigo-600" />
            Quick Customer & Enquiry Entry
          </div>
          {error && (
            <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
              {error}
            </div>
          )}
          <div className="grid gap-3 sm:grid-cols-5">
            <Input label="Customer Name" required value={name} onChange={(e) => setName(e.target.value)} />
            <Input label="Mobile Number" required value={mobile} onChange={(e) => setMobile(e.target.value)} placeholder="9876543210" />
            <Input label="City" value={city} onChange={(e) => setCity(e.target.value)} />
            <Input label="Interested Brand" value={brand} onChange={(e) => setBrand(e.target.value)} placeholder="Honda" />
            <Input label="Interested Model" value={model} onChange={(e) => setModel(e.target.value)} placeholder="Activa 6G" />
          </div>
          <div className="flex justify-end">
            <Button type="submit">
              <Plus className="h-4 w-4" />
              Add Customer & Lead
            </Button>
          </div>
        </form>

        <div className="grid gap-6 lg:grid-cols-3">
          <section className="lg:col-span-2 rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
            <h2 className="mb-3 text-base font-semibold text-slate-900">
              Active Leads ({leads.length})
            </h2>
            <div className="space-y-3">
              {leads.map((l) => (
                <div
                  key={l.id}
                  className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 p-3.5"
                >
                  <div>
                    <div className="text-sm font-semibold text-slate-900">
                      {l.customer_name || "Customer"}{" "}
                      <span className="ml-1 inline-flex items-center gap-1 text-xs font-normal text-slate-500">
                        <Phone className="h-3 w-3" />
                        {l.customer_mobile}
                      </span>
                    </div>
                    <div className="text-xs text-slate-500">
                      Interest: {l.interested_brand || "-"} {l.interested_model || ""} · Source: {l.lead_source}
                    </div>
                  </div>
                  <select
                    value={l.lead_status}
                    onChange={(e) => void handleStageChange(l.id, e.target.value)}
                    className="rounded-lg border border-slate-300 bg-slate-50 px-2.5 py-1.5 text-xs font-medium uppercase text-slate-800"
                  >
                    {PIPELINE_STAGES.map((st) => (
                      <option key={st} value={st}>
                        {st}
                      </option>
                    ))}
                  </select>
                </div>
              ))}
            </div>
          </section>

          <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
            <h2 className="mb-3 text-base font-semibold text-slate-900">
              Customers ({customers.length})
            </h2>
            <div className="space-y-2">
              {customers.map((c) => (
                <div key={c.id} className="rounded-lg border border-slate-100 bg-slate-50/70 px-3 py-2 text-xs">
                  <div className="font-semibold text-slate-900">{c.name}</div>
                  <div className="text-slate-500">
                    {c.mobile_number} {c.location?.city ? `· ${c.location.city}` : ""}
                  </div>
                </div>
              ))}
            </div>
          </section>
        </div>
      </div>
    </AppShell>
  );
};
