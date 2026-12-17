import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Building2, MapPin, Plus, Shield, Users } from "lucide-react";
import { apiRequest } from "../../api/client";
import { AppShell } from "../../components/layout/AppShell";
import { Button } from "../../components/ui/FormControls";
import { useAuth } from "../../stores/authStore";

interface BusinessDetail {
  id: string;
  name: string;
  slug: string;
  business_type: string;
  contact_phone: string;
  contact_email: string;
  address: { city: string; state: string };
}

interface BranchItem {
  id: string;
  name: string;
  code: string;
  is_headquarters: boolean;
  status: string;
  address: { city: string; state: string };
}

interface RoleItem {
  id: string;
  key: string;
  name: string;
  permissions: string[];
}

export const WorkspaceHome: React.FC = () => {
  const { activeBusiness } = useAuth();
  const [business, setBusiness] = useState<BusinessDetail | null>(null);
  const [branches, setBranches] = useState<BranchItem[]>([]);
  const [roles, setRoles] = useState<RoleItem[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!activeBusiness) {
      setLoading(false);
      return;
    }
    setLoading(true);
    Promise.all([
      apiRequest<BusinessDetail>("/businesses/current", { requireTenant: true }),
      apiRequest<BranchItem[]>("/branches", { requireTenant: true }),
      apiRequest<RoleItem[]>("/rbac/roles", { requireTenant: true }).catch(() => []),
    ])
      .then(([bizData, branchData, roleData]) => {
        setBusiness(bizData);
        setBranches(branchData);
        setRoles(roleData);
      })
      .finally(() => setLoading(false));
  }, [activeBusiness]);

  if (!activeBusiness) {
    return (
      <AppShell>
        <div className="rounded-2xl border border-slate-200 bg-white p-10 text-center shadow-sm">
          <Building2 className="mx-auto mb-3 h-10 w-10 text-indigo-600" />
          <h2 className="text-lg font-semibold text-slate-900">No Business Selected</h2>
          <p className="mt-1 text-sm text-slate-500">
            Create your dealership workspace to start managing vehicles and team members.
          </p>
          <div className="mt-5">
            <Link to="/onboarding">
              <Button>
                <Plus className="h-4 w-4" />
                Onboard a Business
              </Button>
            </Link>
          </div>
        </div>
      </AppShell>
    );
  }

  return (
    <AppShell>
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
          <div>
            <div className="inline-flex items-center gap-2 rounded-full bg-indigo-50 px-3 py-1 text-xs font-semibold text-indigo-700">
              Phase 1 Tenant Foundation Active
            </div>
            <h1 className="mt-2 text-2xl font-bold text-slate-900">
              {loading ? "Loading workspace..." : business?.name}
            </h1>
            {business && (
              <p className="mt-1 text-sm text-slate-500">
                Slug: <code className="rounded bg-slate-100 px-1.5 py-0.5">/dealer/{business.slug}</code>{" "}
                · Role:{" "}
                <span className="font-medium text-slate-700">
                  {activeBusiness.role_key.replace("_", " ")}
                </span>
              </p>
            )}
          </div>
          <Link to="/onboarding">
            <Button variant="secondary">
              <Plus className="h-4 w-4" />
              Add Another Business
            </Button>
          </Link>
        </div>

        <div className="grid gap-6 md:grid-cols-2">
          <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
            <div className="mb-4 flex items-center gap-2">
              <MapPin className="h-5 w-5 text-indigo-600" />
              <h2 className="text-base font-semibold text-slate-900">
                Accessible Branches ({branches.length})
              </h2>
            </div>
            <div className="space-y-3">
              {branches.map((b) => (
                <div
                  key={b.id}
                  className="flex items-center justify-between rounded-xl border border-slate-200 px-4 py-3"
                >
                  <div>
                    <div className="text-sm font-semibold text-slate-900">
                      {b.name}{" "}
                      <span className="ml-1 rounded bg-slate-100 px-1.5 py-0.5 text-xs text-slate-600">
                        {b.code}
                      </span>
                    </div>
                    <div className="text-xs text-slate-500">
                      {b.address.city}, {b.address.state}
                    </div>
                  </div>
                  <span className="rounded-full bg-emerald-50 px-2.5 py-0.5 text-xs font-medium text-emerald-700">
                    {b.is_headquarters ? "HQ" : b.status}
                  </span>
                </div>
              ))}
            </div>
          </section>

          <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
            <div className="mb-4 flex items-center gap-2">
              <Shield className="h-5 w-5 text-indigo-600" />
              <h2 className="text-base font-semibold text-slate-900">
                Configured Business Roles ({roles.length})
              </h2>
            </div>
            {roles.length === 0 ? (
              <p className="text-sm text-slate-500">
                Role directory is restricted to Owner / Branch Manager permissions.
              </p>
            ) : (
              <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                {roles.map((r) => (
                  <div
                    key={r.id}
                    className="flex items-center justify-between rounded-xl border border-slate-200 px-3 py-2.5"
                  >
                    <div className="flex items-center gap-2">
                      <Users className="h-4 w-4 text-slate-400" />
                      <span className="text-sm font-medium text-slate-800">{r.name}</span>
                    </div>
                    <span className="text-xs text-slate-500">{r.permissions.length} perms</span>
                  </div>
                ))}
              </div>
            )}
          </section>
        </div>
      </div>
    </AppShell>
  );
};
