import React, { useState } from "react";
import { AlertCircle, CheckCircle2, FileDown, FileSpreadsheet, Upload } from "lucide-react";
import { ApiClientError, apiDownload, apiRequest, apiUpload } from "../../api/client";
import { AppShell } from "../../components/layout/AppShell";
import { Button } from "../../components/ui/FormControls";

interface PreviewRow {
  row_number: number;
  vehicle_id: string;
  vehicle_code: string;
  old_values: Record<string, unknown>;
  new_values: Record<string, unknown>;
  changed_fields: string[];
  sensitive_fields: string[];
}

interface ImportErrorRow {
  id: string;
  row_number: number;
  vehicle_identifier?: string | null;
  error_code: string;
  error_message: string;
}

interface ImportBatch {
  id: string;
  file_name: string;
  status: string;
  total_rows: number;
  valid_rows_count: number;
  error_rows_count: number;
  sensitive_rows_count: number;
  applied_rows_count: number;
  preview_rows: PreviewRow[];
  errors: ImportErrorRow[];
  approval_request_id?: string | null;
}

export const BulkAuditPage: React.FC = () => {
  const [file, setFile] = useState<File | null>(null);
  const [batch, setBatch] = useState<ImportBatch | null>(null);
  const [allowPartial, setAllowPartial] = useState(true);
  const [reason, setReason] = useState("Bulk inventory audit update");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const handlePreview = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!file) return;
    setError(null);
    setLoading(true);
    try {
      const fd = new FormData();
      fd.append("file", file);
      const res = await apiUpload<ImportBatch>("/inventory-audit/imports/preview", fd);
      setBatch(res);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to preview file");
    } finally {
      setLoading(false);
    }
  };

  const handleConfirm = async () => {
    if (!batch) return;
    setError(null);
    setLoading(true);
    try {
      const res = await apiRequest<ImportBatch>(`/inventory-audit/imports/${batch.id}/confirm`, {
        method: "POST",
        requireTenant: true,
        headers: { "Idempotency-Key": `web-import-${batch.id}` },
        body: JSON.stringify({ allow_partial: allowPartial, reason }),
      });
      setBatch(res);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Import confirmation failed");
    } finally {
      setLoading(false);
    }
  };

  return (
    <AppShell>
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-xl font-bold text-slate-900">Excel / CSV Bulk Inventory Audit</h1>
            <p className="text-sm text-slate-500">
              Export inventory, preview side-by-side diffs, catch duplicates, and route sensitive changes for approval.
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <Button
              variant="secondary"
              onClick={() =>
                void apiDownload("/inventory-audit/export?file_format=xlsx", "iyngaran-inventory.xlsx")
              }
            >
              <FileDown className="h-4 w-4" />
              Export XLSX
            </Button>
            <Button
              variant="secondary"
              onClick={() =>
                void apiDownload("/inventory-audit/export?file_format=csv", "iyngaran-inventory.csv")
              }
            >
              <FileDown className="h-4 w-4" />
              Export CSV
            </Button>
            <Button
              variant="secondary"
              onClick={() =>
                void apiDownload("/inventory-audit/template?file_format=xlsx", "iyngaran-audit-template.xlsx")
              }
            >
              <FileSpreadsheet className="h-4 w-4" />
              Download Template
            </Button>
          </div>
        </div>

        <form
          onSubmit={handlePreview}
          className="rounded-2xl border border-slate-200 bg-white p-6 space-y-4 shadow-xs"
        >
          <h2 className="text-base font-semibold text-slate-900">1. Upload Spreadsheet for Preview</h2>
          {error && (
            <div className="rounded-lg border border-red-200 bg-red-50 px-3.5 py-2.5 text-sm text-red-700">
              {error}
            </div>
          )}
          <div className="flex flex-wrap items-center gap-4">
            <input
              type="file"
              accept=".csv,.xlsx"
              onChange={(e) => setFile(e.target.files?.[0] ?? null)}
              className="text-sm text-slate-600 file:mr-3 file:rounded-lg file:border-0 file:bg-indigo-50 file:px-4 file:py-2 file:text-sm file:font-semibold file:text-indigo-700"
            />
            <Button type="submit" disabled={!file} loading={loading}>
              <Upload className="h-4 w-4" />
              Preview Changes
            </Button>
          </div>
        </form>

        {batch && (
          <div className="space-y-5 rounded-2xl border border-slate-200 bg-white p-6 shadow-xs">
            <div className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-100 pb-4">
              <div>
                <h2 className="text-base font-bold text-slate-900">
                  Preview Summary — {batch.file_name}
                </h2>
                <p className="text-xs text-slate-500">
                  Status: <span className="font-semibold uppercase">{batch.status}</span> · Total:{" "}
                  {batch.total_rows} · Valid: {batch.valid_rows_count} · Errors:{" "}
                  {batch.error_rows_count} · Sensitive: {batch.sensitive_rows_count} · Applied:{" "}
                  {batch.applied_rows_count}
                </p>
              </div>
              {batch.error_rows_count > 0 && (
                <Button
                  variant="secondary"
                  onClick={() =>
                    void apiDownload(
                      `/inventory-audit/imports/${batch.id}/errors?file_format=csv`,
                      `import-errors-${batch.id}.csv`
                    )
                  }
                >
                  <FileDown className="h-4 w-4" />
                  Download Error Report
                </Button>
              )}
            </div>

            {batch.errors.length > 0 && (
              <div className="space-y-2">
                <div className="flex items-center gap-2 text-sm font-semibold text-red-700">
                  <AlertCircle className="h-4 w-4" />
                  Row Validation & Safety Errors ({batch.errors.length})
                </div>
                <div className="max-h-56 overflow-y-auto rounded-xl border border-red-200 bg-red-50/40">
                  <table className="min-w-full text-xs">
                    <thead className="bg-red-100/60 text-left text-red-900">
                      <tr>
                        <th className="px-3 py-2">Row</th>
                        <th className="px-3 py-2">Vehicle</th>
                        <th className="px-3 py-2">Code</th>
                        <th className="px-3 py-2">Message</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-red-100">
                      {batch.errors.map((err) => (
                        <tr key={err.id}>
                          <td className="px-3 py-2 font-medium">{err.row_number}</td>
                          <td className="px-3 py-2">{err.vehicle_identifier || "-"}</td>
                          <td className="px-3 py-2 font-mono">{err.error_code}</td>
                          <td className="px-3 py-2">{err.error_message}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}

            {batch.preview_rows.length > 0 && (
              <div className="space-y-2">
                <div className="flex items-center gap-2 text-sm font-semibold text-slate-900">
                  <CheckCircle2 className="h-4 w-4 text-emerald-600" />
                  Side-by-Side Old vs New Values ({batch.preview_rows.length})
                </div>
                <div className="overflow-x-auto rounded-xl border border-slate-200">
                  <table className="min-w-full divide-y divide-slate-200 text-xs">
                    <thead className="bg-slate-50 text-left font-semibold text-slate-700">
                      <tr>
                        <th className="px-3 py-2">Row / Vehicle</th>
                        <th className="px-3 py-2">Previous Values</th>
                        <th className="px-3 py-2">Updated Values</th>
                        <th className="px-3 py-2">Approval</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {batch.preview_rows.map((r) => (
                        <tr key={r.row_number}>
                          <td className="px-3 py-2 font-medium">
                            #{r.row_number} · {r.vehicle_code}
                          </td>
                          <td className="px-3 py-2 font-mono text-slate-600">
                            {JSON.stringify(r.old_values)}
                          </td>
                          <td className="px-3 py-2 font-mono text-indigo-700">
                            {JSON.stringify(r.new_values)}
                          </td>
                          <td className="px-3 py-2">
                            {r.sensitive_fields.length > 0 ? (
                              <span className="rounded-full bg-amber-100 px-2 py-0.5 font-medium text-amber-800">
                                Requires Approval ({r.sensitive_fields.join(", ")})
                              </span>
                            ) : (
                              <span className="rounded-full bg-emerald-100 px-2 py-0.5 font-medium text-emerald-800">
                                Safe Update
                              </span>
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}

            {batch.status === "previewed" && batch.valid_rows_count > 0 && (
              <div className="flex flex-wrap items-center justify-between gap-4 border-t border-slate-100 pt-4">
                <div className="flex flex-wrap items-center gap-4">
                  <label className="flex items-center gap-2 text-sm text-slate-700">
                    <input
                      type="checkbox"
                      checked={allowPartial}
                      onChange={(e) => setAllowPartial(e.target.checked)}
                    />
                    Allow partial import of valid rows
                  </label>
                  <input
                    type="text"
                    value={reason}
                    onChange={(e) => setReason(e.target.value)}
                    placeholder="Reason for audit modification..."
                    className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
                  />
                </div>
                <Button onClick={() => void handleConfirm()} loading={loading}>
                  Confirm & Apply Audit Import
                </Button>
              </div>
            )}
          </div>
        )}
      </div>
    </AppShell>
  );
};
