import React from "react";
import { NavLink } from "react-router-dom";
import {
  Banknote,
  BarChart3,
  Bike,
  Building2,
  ClipboardCheck,
  FileSpreadsheet,
  LayoutDashboard,
  LogOut,
  PieChart,
  Receipt,
  Settings,
  ShieldCheck,
  Users,
  Wrench,
} from "lucide-react";
import { useAuth } from "../../stores/authStore";
import { Button } from "../ui/FormControls";

const navItems = [
  { to: "/", label: "Overview", icon: LayoutDashboard },
  { to: "/vehicles", label: "Vehicles & Stock", icon: Bike },
  { to: "/inspections", label: "Inspections", icon: ClipboardCheck },
  { to: "/crm", label: "CRM & Leads", icon: Users },
  { to: "/sales", label: "Sales", icon: Receipt },
  { to: "/payments", label: "Payments", icon: Banknote },
  { to: "/service", label: "Service", icon: Wrench },
  { to: "/analytics", label: "Analytics", icon: PieChart },
  { to: "/audit/bulk", label: "Bulk Audit", icon: FileSpreadsheet },
  { to: "/audit/dashboard", label: "Audit & Approvals", icon: BarChart3 },
  { to: "/team", label: "Team & Settings", icon: Settings },
];

export const AppShell: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const { user, memberships, activeBusiness, selectBusiness, logout } = useAuth();

  return (
    <div className="min-h-screen bg-slate-50 flex flex-col">
      <header className="sticky top-0 z-20 border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-7xl items-center justify-between px-4 py-3 sm:px-6">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-indigo-600 text-white">
              <Bike className="h-5 w-5" />
            </div>
            <div>
              <div className="text-sm font-bold tracking-tight text-slate-900">
                IYNGARAN MOTORS
              </div>
              <div className="text-xs text-slate-500">Two-Wheeler Business OS</div>
            </div>
          </div>

          <div className="flex items-center gap-3">
            {memberships.length > 0 && (
              <div className="flex items-center gap-2 rounded-lg border border-slate-200 bg-slate-50 px-3 py-1.5">
                <Building2 className="h-4 w-4 text-slate-500" />
                <select
                  aria-label="Active Business"
                  value={activeBusiness?.business_id ?? ""}
                  onChange={(e) => selectBusiness(e.target.value)}
                  className="bg-transparent text-sm font-medium text-slate-800 focus:outline-none"
                >
                  {memberships.map((m) => (
                    <option key={m.business_id} value={m.business_id}>
                      {m.business_name} ({m.role_key.replace("_", " ")})
                    </option>
                  ))}
                </select>
              </div>
            )}

            <div className="hidden md:flex items-center gap-2 text-right">
              <ShieldCheck className="h-4 w-4 text-emerald-600" />
              <div className="text-xs">
                <div className="font-semibold text-slate-800">{user?.full_name}</div>
                <div className="text-slate-500">{user?.email}</div>
              </div>
            </div>

            <Button variant="secondary" onClick={() => void logout()} className="px-3 py-1.5">
              <LogOut className="h-4 w-4" />
              <span className="hidden sm:inline">Sign Out</span>
            </Button>
          </div>
        </div>

        {activeBusiness && (
          <nav className="border-t border-slate-100 bg-slate-50/70">
            <div className="mx-auto flex max-w-7xl items-center gap-1 overflow-x-auto px-4 py-1.5 sm:px-6">
              {navItems.map((item) => {
                const Icon = item.icon;
                return (
                  <NavLink
                    key={item.to}
                    to={item.to}
                    end={item.to === "/"}
                    className={({ isActive }) =>
                      `inline-flex items-center gap-2 whitespace-nowrap rounded-lg px-3 py-1.5 text-sm font-medium transition ${
                        isActive
                          ? "bg-indigo-600 text-white shadow-xs"
                          : "text-slate-600 hover:bg-slate-200/70 hover:text-slate-900"
                      }`
                    }
                  >
                    <Icon className="h-4 w-4" />
                    {item.label}
                  </NavLink>
                );
              })}
            </div>
          </nav>
        )}
      </header>

      <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-6 sm:px-6">{children}</main>
    </div>
  );
};
