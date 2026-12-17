import React, { useCallback, useEffect, useState } from "react";
import { Globe, Plus, Users } from "lucide-react";
import { ApiClientError, apiRequest } from "../../api/client";
import { AppShell } from "../../components/layout/AppShell";
import { Button, Input } from "../../components/ui/FormControls";
import { useAuth } from "../../stores/authStore";

interface MemberItem {
  id: string;
  user_email: string;
  user_full_name: string;
  role_key: string;
  status: string;
}

interface RoleItem {
  id: string;
  key: string;
  name: string;
  permissions: string[];
}

interface BusinessSettingsData {
  id: string;
  name: string;
  slug: string;
  public_catalogue_enabled: boolean;
}

export const TeamAndSettingsPage: React.FC = () => {
  const { activeBusiness } = useAuth();
  const [members, setMembers] = useState<MemberItem[]>([]);
  const [roles, setRoles] = useState<RoleItem[]>([]);
  const [biz, setBiz] = useState<BusinessSettingsData | null>(null);
  const [email, setEmail] = useState("");
  const [fullName, setFullName] = useState("");
  const [roleKey, setRoleKey] = useState("sales_executive");
  const [tempPassword, setTempPassword] = useState("");
  const [error, setError] = useState<string | null>(null);

  const loadAll = useCallback(async () => {
    if (!activeBusiness) return;
    const [mList, rList, bInfo] = await Promise.all([
      apiRequest<MemberItem[]>("/rbac/members", { requireTenant: true }).catch(() => []),
      apiRequest<RoleItem[]>("/rbac/roles", { requireTenant: true }).catch(() => []),
      apiRequest<BusinessSettingsData>("/businesses/current", { requireTenant: true }).catch(() => null),
    ]);
    setMembers(mList);
    setRoles(rList);
    setBiz(bInfo);
  }, [activeBusiness]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const handleAddMember = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      await apiRequest("/rbac/members", {
        method: "POST",
        requireTenant: true,
        body: JSON.stringify({
          email,
          full_name: fullName,
          role_key: roleKey,
          temporary_password: tempPassword,
        }),
      });
      setEmail("");
      setFullName("");
      setTempPassword("");
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to add employee");
    }
  };

  const toggleCatalogue = async () => {
    if (!biz) return;
    const updated = await apiRequest<BusinessSettingsData>("/businesses/current", {
      method: "PATCH",
      requireTenant: true,
      body: JSON.stringify({ public_catalogue_enabled: !biz.public_catalogue_enabled }),
    });
    setBiz(updated);
  };

  return (
    <AppShell>
      <div className="space-y-6">
        <div>
          <h1 className="text-xl font-bold text-slate-900">Team, Roles & Business Settings</h1>
          <p className="text-sm text-slate-500">
            Manage dealership employees, RBAC permissions, and public bike catalogue visibility.
          </p>
        </div>

        {biz && (
          <section className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
            <div className="flex items-center gap-3">
              <Globe className="h-5 w-5 text-indigo-600" />
              <div>
                <div className="text-sm font-semibold text-slate-900">
                  Public Digital Bike Catalogue (/dealer/{biz.slug})
                </div>
                <div className="text-xs text-slate-500">
                  Status: {biz.public_catalogue_enabled ? "Enabled (Approved vehicles visible)" : "Disabled"}
                </div>
              </div>
            </div>
            <Button variant="secondary" onClick={() => void toggleCatalogue()}>
              {biz.public_catalogue_enabled ? "Disable Public Catalogue" : "Enable Public Catalogue"}
            </Button>
          </section>
        )}

        <form onSubmit={handleAddMember} className="rounded-2xl border border-slate-200 bg-white p-5 space-y-4 shadow-xs">
          <div className="flex items-center gap-2 text-sm font-semibold text-slate-900">
            <Users className="h-4 w-4 text-indigo-600" />
            Add Employee
          </div>
          {error && (
            <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
              {error}
            </div>
          )}
          <div className="grid gap-3 sm:grid-cols-4">
            <Input label="Full Name" required value={fullName} onChange={(e) => setFullName(e.target.value)} />
            <Input label="Email" type="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
            <div className="space-y-1.5">
              <label className="block text-sm font-medium text-slate-700">Role</label>
              <select
                value={roleKey}
                onChange={(e) => setRoleKey(e.target.value)}
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-sm"
              >
                {roles.map((r) => (
                  <option key={r.id} value={r.key}>
                    {r.name}
                  </option>
                ))}
              </select>
            </div>
            <Input
              label="Temporary Password"
              type="password"
              required
              minLength={8}
              value={tempPassword}
              onChange={(e) => setTempPassword(e.target.value)}
            />
          </div>
          <div className="flex justify-end">
            <Button type="submit">
              <Plus className="h-4 w-4" />
              Add Team Member
            </Button>
          </div>
        </form>

        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
          <h2 className="mb-3 text-base font-semibold text-slate-900">Team Directory ({members.length})</h2>
          <div className="space-y-2">
            {members.map((m) => (
              <div key={m.id} className="flex items-center justify-between rounded-lg border border-slate-100 px-3.5 py-2.5 text-sm">
                <div>
                  <div className="font-semibold text-slate-900">{m.user_full_name}</div>
                  <div className="text-xs text-slate-500">{m.user_email}</div>
                </div>
                <span className="rounded-full bg-indigo-50 px-2.5 py-0.5 text-xs font-medium text-indigo-700">
                  {m.role_key.replace("_", " ")} · {m.status}
                </span>
              </div>
            ))}
          </div>
        </div>
      </div>
    </AppShell>
  );
};
