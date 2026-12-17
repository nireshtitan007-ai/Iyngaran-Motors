import React, { useCallback, useEffect, useState } from "react";
import { Check, FileDown, Plus, X } from "lucide-react";
import { ApiClientError, apiDownload, apiRequest } from "../../api/client";
import { AppShell } from "../../components/layout/AppShell";
import { Button, Input } from "../../components/ui/FormControls";
import { useAuth } from "../../stores/authStore";

interface PaymentItem {
  id: string;
  receipt_number: string;
  sale_id: string;
  payment_method: string;
  payment_type: string;
  amount_paise: number;
  transaction_reference?: string | null;
  payment_date: string;
  verification_status: string;
}

interface SaleOption {
  id: string;
  sale_number: string;
  pending_amount_paise: number;
}

const formatInr = (paise: number) =>
  new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 0 }).format(
    paise / 100
  );

export const PaymentsPage: React.FC = () => {
  const { activeBusiness } = useAuth();
  const [payments, setPayments] = useState<PaymentItem[]>([]);
  const [sales, setSales] = useState<SaleOption[]>([]);
  const [saleId, setSaleId] = useState("");
  const [method, setMethod] = useState("upi");
  const [amountInr, setAmountInr] = useState("");
  const [ref, setRef] = useState("");
  const [error, setError] = useState<string | null>(null);

  const loadAll = useCallback(async () => {
    if (!activeBusiness) return;
    const [payList, saleList] = await Promise.all([
      apiRequest<PaymentItem[]>("/payments", { requireTenant: true }).catch(() => []),
      apiRequest<SaleOption[]>("/sales", { requireTenant: true }).catch(() => []),
    ]);
    setPayments(payList);
    setSales(saleList);
    if (saleList[0] && !saleId) setSaleId(saleList[0].id);
  }, [activeBusiness, saleId]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const handleRecord = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      await apiRequest("/payments", {
        method: "POST",
        requireTenant: true,
        headers: { "Idempotency-Key": `web-pay-${saleId}-${Date.now()}` },
        body: JSON.stringify({
          sale_id: saleId,
          payment_method: method,
          payment_type: "balance",
          amount_paise: Math.round(Number(amountInr || 0) * 100),
          transaction_reference: ref || null,
        }),
      });
      setAmountInr("");
      setRef("");
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to record payment");
    }
  };

  const handleVerify = async (paymentId: string, decision: "verified" | "rejected") => {
    setError(null);
    try {
      await apiRequest(`/payments/${paymentId}/verify`, {
        method: "POST",
        requireTenant: true,
        body: JSON.stringify({ decision }),
      });
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Verification failed");
    }
  };

  return (
    <AppShell>
      <div className="space-y-6">
        <div>
          <h1 className="text-xl font-bold text-slate-900">Payments & Accountant Verification</h1>
          <p className="text-sm text-slate-500">
            Record Cash, UPI, Bank Transfer, or Card references. Sales reconcile only after Accountant/Manager verification.
          </p>
        </div>

        <form onSubmit={handleRecord} className="rounded-2xl border border-slate-200 bg-white p-5 space-y-4 shadow-xs">
          <h2 className="text-sm font-semibold text-slate-900">Record Payment</h2>
          {error && (
            <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
              {error}
            </div>
          )}
          <div className="grid gap-3 sm:grid-cols-4">
            <div className="space-y-1.5">
              <label className="block text-sm font-medium text-slate-700">Sale</label>
              <select
                value={saleId}
                onChange={(e) => setSaleId(e.target.value)}
                required
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-sm"
              >
                {sales.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.sale_number} (Due: {formatInr(s.pending_amount_paise)})
                  </option>
                ))}
              </select>
            </div>
            <div className="space-y-1.5">
              <label className="block text-sm font-medium text-slate-700">Method</label>
              <select
                value={method}
                onChange={(e) => setMethod(e.target.value)}
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-sm"
              >
                <option value="upi">UPI</option>
                <option value="cash">Cash</option>
                <option value="bank_transfer">Bank Transfer</option>
                <option value="card">Card (Ref Only)</option>
                <option value="other">Other</option>
              </select>
            </div>
            <Input
              label="Amount (INR)"
              type="number"
              required
              value={amountInr}
              onChange={(e) => setAmountInr(e.target.value)}
            />
            <Input
              label="Transaction Reference"
              value={ref}
              onChange={(e) => setRef(e.target.value)}
              placeholder="UTR / UPI Ref"
            />
          </div>
          <div className="flex justify-end">
            <Button type="submit" disabled={!saleId}>
              <Plus className="h-4 w-4" />
              Record Payment
            </Button>
          </div>
        </form>

        <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-xs">
          <table className="min-w-full divide-y divide-slate-200 text-sm">
            <thead className="bg-slate-50 text-left text-xs font-semibold uppercase text-slate-600">
              <tr>
                <th className="px-4 py-3">Receipt #</th>
                <th className="px-4 py-3">Method & Ref</th>
                <th className="px-4 py-3">Amount</th>
                <th className="px-4 py-3">Verification</th>
                <th className="px-4 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {payments.map((p) => (
                <tr key={p.id}>
                  <td className="px-4 py-3 font-semibold text-slate-900">{p.receipt_number}</td>
                  <td className="px-4 py-3">
                    <div className="uppercase font-medium text-slate-800">{p.payment_method}</div>
                    <div className="text-xs text-slate-500">{p.transaction_reference || "-"}</div>
                  </td>
                  <td className="px-4 py-3 font-semibold">{formatInr(p.amount_paise)}</td>
                  <td className="px-4 py-3">
                    <span
                      className={`rounded-full px-2.5 py-0.5 text-xs font-medium uppercase ${
                        p.verification_status === "verified"
                          ? "bg-emerald-100 text-emerald-800"
                          : p.verification_status === "rejected"
                            ? "bg-red-100 text-red-800"
                            : "bg-amber-100 text-amber-800"
                      }`}
                    >
                      {p.verification_status}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-right">
                    <div className="inline-flex items-center gap-2">
                      {p.verification_status === "pending" && (
                        <>
                          <Button
                            className="px-2.5 py-1 text-xs"
                            onClick={() => void handleVerify(p.id, "verified")}
                          >
                            <Check className="h-3.5 w-3.5" />
                            Verify
                          </Button>
                          <Button
                            variant="secondary"
                            className="px-2.5 py-1 text-xs"
                            onClick={() => void handleVerify(p.id, "rejected")}
                          >
                            <X className="h-3.5 w-3.5" />
                            Reject
                          </Button>
                        </>
                      )}
                      <Button
                        variant="secondary"
                        className="px-2.5 py-1 text-xs"
                        onClick={() =>
                          void apiDownload(`/payments/${p.id}/receipt.pdf`, `receipt-${p.receipt_number}.pdf`)
                        }
                      >
                        <FileDown className="h-3.5 w-3.5" />
                        PDF
                      </Button>
                    </div>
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
