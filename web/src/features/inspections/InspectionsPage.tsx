import React, { useCallback, useEffect, useState } from "react";
import { CheckCircle2, ClipboardCheck, FileDown, Plus } from "lucide-react";
import { apiDownload, apiRequest } from "../../api/client";
import { AppShell } from "../../components/layout/AppShell";
import { Button } from "../../components/ui/FormControls";
import { useAuth } from "../../stores/authStore";

interface CategoryFinding {
  category_key: string;
  label: string;
  rating: "good" | "fair" | "poor" | "not_applicable";
  source_type: "declared" | "observed" | "independently_verified";
  comments?: string | null;
  image_ids: string[];
}

interface InspectionItem {
  id: string;
  vehicle_id: string;
  inspector_name: string;
  inspection_date: string;
  odometer_at_inspection_km: number;
  overall_rating?: string | null;
  summary_notes?: string | null;
  approval_status: string;
  discrepancy_count: number;
  categories: CategoryFinding[];
}

interface VehicleBrief {
  id: string;
  vehicle_code: string;
  brand: string;
  model: string;
  registration_number?: string | null;
}

interface TemplateItem {
  id: string;
  name: string;
  condition_type: string;
  is_default: boolean;
  categories: { category_key: string; label: string }[];
}

export const InspectionsPage: React.FC = () => {
  const { activeBusiness } = useAuth();
  const [tab, setTab] = useState<"queue" | "templates">("queue");
  const [inspections, setInspections] = useState<InspectionItem[]>([]);
  const [vehicles, setVehicles] = useState<VehicleBrief[]>([]);
  const [templates, setTemplates] = useState<TemplateItem[]>([]);
  const [selected, setSelected] = useState<InspectionItem | null>(null);
  const [newVehicleId, setNewVehicleId] = useState("");
  const [statusMsg, setStatusMsg] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    if (!activeBusiness) return;
    const [inspList, vehList, tplList] = await Promise.all([
      apiRequest<InspectionItem[]>("/inspections", { requireTenant: true }),
      apiRequest<VehicleBrief[]>("/vehicles", { requireTenant: true }),
      apiRequest<TemplateItem[]>("/inspections/templates", { requireTenant: true }),
    ]);
    setInspections(inspList);
    setVehicles(vehList);
    setTemplates(tplList);
    if (vehList.length > 0 && !newVehicleId) setNewVehicleId(vehList[0].id);
  }, [activeBusiness, newVehicleId]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const vehicleMap = Object.fromEntries(vehicles.map((v) => [v.id, v]));

  const handleStartInspection = async () => {
    if (!newVehicleId) return;
    const created = await apiRequest<InspectionItem>("/inspections", {
      method: "POST",
      requireTenant: true,
      body: JSON.stringify({ vehicle_id: newVehicleId }),
    });
    setSelected(created);
    await loadData();
  };

  const handleSaveChecklist = async () => {
    if (!selected) return;
    const updated = await apiRequest<InspectionItem>(`/inspections/${selected.id}`, {
      method: "PATCH",
      requireTenant: true,
      body: JSON.stringify({
        overall_rating: selected.overall_rating || "good",
        summary_notes: selected.summary_notes || null,
        categories: selected.categories,
      }),
    });
    setSelected(updated);
    setStatusMsg("Inspection draft saved.");
    await loadData();
  };

  const handleSubmitInspection = async () => {
    if (!selected) return;
    await handleSaveChecklist();
    const submitted = await apiRequest<InspectionItem>(`/inspections/${selected.id}/submit`, {
      method: "POST",
      requireTenant: true,
    });
    setSelected(submitted);
    setStatusMsg("Inspection submitted for approval.");
    await loadData();
  };

  const handleApprove = async (decision: "approved" | "rejected") => {
    if (!selected) return;
    const reviewed = await apiRequest<InspectionItem>(`/inspections/${selected.id}/review`, {
      method: "POST",
      requireTenant: true,
      body: JSON.stringify({ decision, approval_notes: `Reviewed via Web (${decision})` }),
    });
    setSelected(reviewed);
    setStatusMsg(`Inspection marked ${decision}.`);
    await loadData();
  };

  return (
    <AppShell>
      <div className="space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-xl font-bold text-slate-900">Digital Vehicle Inspections</h1>
            <p className="text-sm text-slate-500">
              12-category checklists with provenance tracking (Declared, Observed, Independently Verified) and PDF reports.
            </p>
          </div>
          <div className="inline-flex rounded-lg border border-slate-200 bg-white p-1">
            <button
              onClick={() => setTab("queue")}
              className={`rounded-md px-3 py-1.5 text-sm font-medium cursor-pointer ${
                tab === "queue" ? "bg-indigo-600 text-white" : "text-slate-600"
              }`}
            >
              Inspections ({inspections.length})
            </button>
            <button
              onClick={() => setTab("templates")}
              className={`rounded-md px-3 py-1.5 text-sm font-medium cursor-pointer ${
                tab === "templates" ? "bg-indigo-600 text-white" : "text-slate-600"
              }`}
            >
              Templates ({templates.length})
            </button>
          </div>
        </div>

        {statusMsg && (
          <div className="flex items-center gap-2 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-sm text-emerald-800">
            <CheckCircle2 className="h-4 w-4" />
            {statusMsg}
          </div>
        )}

        {tab === "templates" ? (
          <div className="grid gap-4 md:grid-cols-2">
            {templates.map((tpl) => (
              <div key={tpl.id} className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
                <div className="flex items-center justify-between">
                  <h3 className="font-semibold text-slate-900">{tpl.name}</h3>
                  <span className="rounded-full bg-indigo-50 px-2.5 py-0.5 text-xs font-medium uppercase text-indigo-700">
                    {tpl.condition_type} {tpl.is_default ? "· Default" : ""}
                  </span>
                </div>
                <div className="mt-3 flex flex-wrap gap-1.5">
                  {tpl.categories.map((c) => (
                    <span
                      key={c.category_key}
                      className="rounded-md bg-slate-100 px-2 py-1 text-xs text-slate-700"
                    >
                      {c.label}
                    </span>
                  ))}
                </div>
              </div>
            ))}
          </div>
        ) : (
          <div className="grid gap-6 lg:grid-cols-3">
            <div className="space-y-4">
              <div className="rounded-xl border border-slate-200 bg-white p-4 space-y-3">
                <h2 className="text-sm font-semibold text-slate-900">Start New Inspection</h2>
                <select
                  value={newVehicleId}
                  onChange={(e) => setNewVehicleId(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                >
                  {vehicles.map((v) => (
                    <option key={v.id} value={v.id}>
                      {v.vehicle_code} — {v.brand} {v.model} ({v.registration_number || "New"})
                    </option>
                  ))}
                </select>
                <Button onClick={() => void handleStartInspection()} className="w-full">
                  <Plus className="h-4 w-4" />
                  Create Inspection
                </Button>
              </div>

              <div className="space-y-2">
                {inspections.map((insp) => {
                  const v = vehicleMap[insp.vehicle_id];
                  return (
                    <button
                      key={insp.id}
                      onClick={() => {
                        setSelected(insp);
                        setStatusMsg(null);
                      }}
                      className={`w-full rounded-xl border p-3.5 text-left transition cursor-pointer ${
                        selected?.id === insp.id
                          ? "border-indigo-500 bg-indigo-50/40"
                          : "border-slate-200 bg-white hover:border-slate-300"
                      }`}
                    >
                      <div className="flex items-center justify-between">
                        <span className="text-sm font-semibold text-slate-900">
                          {v ? `${v.brand} ${v.model}` : insp.vehicle_id}
                        </span>
                        <span className="rounded-full bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-700">
                          {insp.approval_status}
                        </span>
                      </div>
                      <div className="mt-1 text-xs text-slate-500">
                        {insp.inspection_date} · Inspector: {insp.inspector_name} · Discrepancies: {insp.discrepancy_count}
                      </div>
                    </button>
                  );
                })}
              </div>
            </div>

            <div className="lg:col-span-2">
              {!selected ? (
                <div className="rounded-2xl border border-slate-200 bg-white p-10 text-center text-slate-500">
                  <ClipboardCheck className="mx-auto mb-2 h-8 w-8 text-slate-400" />
                  Select an inspection or create a new one to complete the checklist.
                </div>
              ) : (
                <div className="rounded-2xl border border-slate-200 bg-white p-6 space-y-5">
                  <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 pb-4">
                    <div>
                      <h2 className="text-lg font-bold text-slate-900">
                        Checklist ({selected.approval_status.toUpperCase()})
                      </h2>
                      <p className="text-xs text-slate-500">
                        Date: {selected.inspection_date} · Odometer: {selected.odometer_at_inspection_km} km
                      </p>
                    </div>
                    <Button
                      variant="secondary"
                      onClick={() =>
                        void apiDownload(
                          `/inspections/${selected.id}/report.pdf`,
                          `inspection-${selected.id}.pdf`
                        )
                      }
                    >
                      <FileDown className="h-4 w-4" />
                      Download PDF
                    </Button>
                  </div>

                  <div className="space-y-3">
                    {selected.categories.map((cat, idx) => (
                      <div key={cat.category_key} className="rounded-xl border border-slate-200 p-3.5 space-y-2">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="font-semibold text-sm text-slate-900">{cat.label}</span>
                          <div className="flex flex-wrap items-center gap-1.5">
                            {(["good", "fair", "poor", "not_applicable"] as const).map((r) => (
                              <button
                                key={r}
                                type="button"
                                onClick={() => {
                                  const next = [...selected.categories];
                                  next[idx] = { ...cat, rating: r };
                                  setSelected({ ...selected, categories: next });
                                }}
                                className={`rounded-md px-2.5 py-1 text-xs font-medium cursor-pointer ${
                                  cat.rating === r
                                    ? r === "poor"
                                      ? "bg-red-600 text-white"
                                      : r === "good"
                                        ? "bg-emerald-600 text-white"
                                        : "bg-indigo-600 text-white"
                                    : "bg-slate-100 text-slate-700"
                                }`}
                              >
                                {r.replace("_", " ").toUpperCase()}
                              </button>
                            ))}
                            <select
                              value={cat.source_type}
                              onChange={(e) => {
                                const next = [...selected.categories];
                                next[idx] = {
                                  ...cat,
                                  source_type: e.target.value as CategoryFinding["source_type"],
                                };
                                setSelected({ ...selected, categories: next });
                              }}
                              className="rounded-md border border-slate-300 bg-white px-2 py-1 text-xs"
                            >
                              <option value="observed">Observed</option>
                              <option value="declared">Declared</option>
                              <option value="independently_verified">Independently Verified</option>
                            </select>
                          </div>
                        </div>
                        <input
                          type="text"
                          value={cat.comments || ""}
                          onChange={(e) => {
                            const next = [...selected.categories];
                            next[idx] = { ...cat, comments: e.target.value };
                            setSelected({ ...selected, categories: next });
                          }}
                          placeholder="Inspector comments..."
                          className="w-full rounded-lg border border-slate-200 px-3 py-1.5 text-xs focus:border-indigo-500 focus:outline-none"
                        />
                      </div>
                    ))}
                  </div>

                  <div className="flex flex-wrap justify-end gap-2 pt-2">
                    <Button variant="secondary" onClick={() => void handleSaveChecklist()}>
                      Save Draft
                    </Button>
                    <Button onClick={() => void handleSubmitInspection()}>Submit</Button>
                    {selected.approval_status === "submitted" && (
                      <>
                        <Button onClick={() => void handleApprove("approved")}>Approve</Button>
                        <Button variant="secondary" onClick={() => void handleApprove("rejected")}>
                          Reject
                        </Button>
                      </>
                    )}
                  </div>
                </div>
              )}
            </div>
          </div>
        )}
      </div>
    </AppShell>
  );
};
