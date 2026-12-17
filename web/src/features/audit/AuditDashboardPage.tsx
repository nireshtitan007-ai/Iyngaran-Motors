import React, { useCallback, useEffect, useState } from "react";
import { Check, ShieldAlert, X } from "lucide-react";
import { apiRequest } from "../../api/client";
import { AppShell } from "../../components/layout/AppShell";
import { Button } from "../../components/ui/FormControls";
import { useAuth } from "../../stores/authStore";

interface DashboardMetrics {
  total_vehicles_audited: number;
  pending_inspections: number;
  completed_inspections: number;
  vehicles_with_discrepancies: number;
  failed_imports: number;
  pending_approvals: number;
  last_audit_date: string | null;
  branch_performance: {
    branch_id: string;
    branch_name: string;
    branch_code: string;
    total_vehicles: number;
    audited_vehicles: number;
    pending_inspections: number;
    completed_inspections: number;
    discrepancies: number;
  }[];
}

interface ApprovalRequestItem {
  id: string;
  request_type: string;
  status: string;
  requested_by_name: string;
  reason: string;
  changes: { vehicle_code: string; old_values: Record<string, unknown>; new_values: Record<string, unknown> }[];
  created_at: string;
}

interface ActivityLogItem {
  id: string;
  actor_name: string;
  action_type: string;
  previous_values: Record<string, unknown>;
  updated_values: Record<string, unknown>;
  approval_status: string;
  reason?: string | null;
  created_at: string;
}

export const AuditDashboardPage: React.FC = () => {
  const { activeBusiness } = useAuth();
  const [metrics, setMetrics] = useState<DashboardMetrics | null>(null);
  const [approvals, setApprovals] = useState<ApprovalRequestItem[]>([]);
  const [logs, setLogs] = useState<ActivityLogItem[]>([]);

  const loadAll = useCallback(async () => {
    if (!activeBusiness) return;
    const [dash, appList, actLogs] = await Promise.all([
      apiRequest<DashboardMetrics>("/inventory-audit/dashboard", { requireTenant: true }),
      apiRequest<ApprovalRequestItem[]>("/inventory-audit/approvals?status=pending", {
        requireTenant: true,
      }).catch(() => []),
      apiRequest<ActivityLogItem[]>("/inventory-audit/activity-logs?limit=25", {
        requireTenant: true,
      }).catch(() => []),
    ]);
    setMetrics(dash);
    setApprovals(appList);
    setLogs(actLogs);
  }, [activeBusiness]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const handleReview = async (id: string, decision: "approved" | "rejected") => {
    await apiRequest(`/inventory-audit/approvals/${id}/review`, {
      method: "POST",
      requireTenant: true,
      body: JSON.stringify({ decision, review_notes: `Reviewed via Audit Dashboard` }),
    });
    await loadAll();
  };

  const statCards = metrics
    ? [
        { label: "Total Vehicles Audited", value: metrics.total_vehicles_audited },
        { label: "Pending Inspections", value: metrics.pending_inspections },
        { label: "Completed Inspections", value: metrics.completed_inspections },
        { label: "Vehicles w/ Discrepancies", value: metrics.vehicles_with_discrepancies },
        { label: "Failed Imports", value: metrics.failed_imports },
        { label: "Pending Approvals", value: metrics.pending_approvals },
      ]
    : [];

  return (
    <AppShell>
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-xl font-bold text-slate-900">Audit Dashboard & Approvals</h1>
            <p className="text-sm text-slate-500">
              Live audit coverage, branch performance, sensitive-change approvals, and immutable history.
            </p>
          </div>
          {metrics?.last_audit_date && (
            <span className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs text-slate-600">
              Last audit: {new Date(metrics.last_audit_date).toLocaleString()}
            </span>
          )}
        </div>

        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-6">
          {statCards.map((c) => (
            <div key={c.label} className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
              <div className="text-xs font-medium text-slate-500">{c.label}</div>
              <div className="mt-1 text-2xl font-bold text-slate-900">{c.value}</div>
            </div>
          ))}
        </div>

        {approvals.length > 0 && (
          <section className="rounded-2xl border border-amber-200 bg-amber-50/40 p-5 space-y-3">
            <div className="flex items-center gap-2 font-semibold text-amber-900">
              <ShieldAlert className="h-5 w-5" />
              Pending Sensitive Change Approvals ({approvals.length})
            </div>
            <div className="space-y-3">
              {approvals.map((app) => (
                <div
                  key={app.id}
                  className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-amber-200 bg-white p-4"
                >
                  <div>
                    <div className="text-sm font-semibold text-slate-900">
                      Requested by {app.requested_by_name} · {app.changes.length} vehicle(s)
                    </div>
                    <div className="text-xs text-slate-500">{app.reason}</div>
                  </div>
                  <div className="flex gap-2">
                    <Button onClick={() => void handleReview(app.id, "approved")}>
                      <Check className="h-4 w-4" />
                      Approve
                    </Button>
                    <Button variant="secondary" onClick={() => void handleReview(app.id, "rejected")}>
                      <X className="h-4 w-4" />
                      Reject
                    </Button>
                  </div>
                </div>
              ))}
            </div>
          </section>
        )}

        {metrics && (
          <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
            <h2 className="mb-3 text-base font-semibold text-slate-900">
              Branch-Wise Audit Performance
            </h2>
            <div className="overflow-x-auto">
              <table className="min-w-full divide-y divide-slate-200 text-sm">
                <thead className="bg-slate-50 text-left text-xs font-semibold text-slate-600">
                  <tr>
                    <th className="px-3 py-2">Branch</th>
                    <th className="px-3 py-2">Vehicles</th>
                    <th className="px-3 py-2">Audited</th>
                    <th className="px-3 py-2">Pending Insp</th>
                    <th className="px-3 py-2">Completed Insp</th>
                    <th className="px-3 py-2">Discrepancies</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {metrics.branch_performance.map((b) => (
                    <tr key={b.branch_id}>
                      <td className="px-3 py-2 font-medium text-slate-900">
                        {b.branch_name} ({b.branch_code})
                      </td>
                      <td className="px-3 py-2">{b.total_vehicles}</td>
                      <td className="px-3 py-2">{b.audited_vehicles}</td>
                      <td className="px-3 py-2">{b.pending_inspections}</td>
                      <td className="px-3 py-2">{b.completed_inspections}</td>
                      <td className="px-3 py-2">{b.discrepancies}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        )}

        <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
          <h2 className="mb-3 text-base font-semibold text-slate-900">
            Immutable Audit Activity History
          </h2>
          {logs.length === 0 ? (
            <p className="text-sm text-slate-500">No audit activity recorded yet.</p>
          ) : (
            <div className="space-y-2">
              {logs.map((l) => (
                <div
                  key={l.id}
                  className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-100 bg-slate-50/60 px-3.5 py-2.5 text-xs"
                >
                  <div>
                    <span className="font-semibold text-slate-900">{l.actor_name}</span> ·{" "}
                    <span className="font-mono text-indigo-700">{l.action_type}</span> ·{" "}
                    <span className="text-slate-600">{l.reason || "-"}</span>
                  </div>
                  <div className="text-slate-500">
                    {l.approval_status} · {new Date(l.created_at).toLocaleString()}
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>
      </div>
    </AppShell>
  );
};
