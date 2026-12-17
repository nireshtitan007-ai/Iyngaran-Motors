import React from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AuthProvider, useAuth } from "./stores/authStore";
import { LoginPage } from "./features/auth/LoginPage";
import { RegisterPage } from "./features/auth/RegisterPage";
import { OnboardingPage } from "./features/onboarding/OnboardingPage";
import { WorkspaceHome } from "./features/dashboard/WorkspaceHome";
import { VehiclesPage } from "./features/vehicles/VehiclesPage";
import { NewVehiclePage } from "./features/vehicles/NewVehiclePage";
import { InspectionsPage } from "./features/inspections/InspectionsPage";
import { BulkAuditPage } from "./features/audit/BulkAuditPage";
import { AuditDashboardPage } from "./features/audit/AuditDashboardPage";
import { CRMPage } from "./features/crm/CRMPage";
import { SalesPage } from "./features/sales/SalesPage";
import { PaymentsPage } from "./features/payments/PaymentsPage";
import { ServicePage } from "./features/service/ServicePage";
import { AnalyticsPage } from "./features/analytics/AnalyticsPage";
import { TeamAndSettingsPage } from "./features/team/TeamAndSettingsPage";
import { PublicCataloguePage } from "./features/public-catalogue/PublicCataloguePage";

const ProtectedRoute: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const { user, loading } = useAuth();
  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-50 text-sm text-slate-500">
        Verifying session...
      </div>
    );
  }
  if (!user) {
    return <Navigate to="/login" replace />;
  }
  return <>{children}</>;
};

export const App: React.FC = () => {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route path="/register" element={<RegisterPage />} />
          <Route path="/dealer/:slug" element={<PublicCataloguePage />} />
          <Route path="/onboarding" element={<ProtectedRoute><OnboardingPage /></ProtectedRoute>} />
          <Route path="/" element={<ProtectedRoute><WorkspaceHome /></ProtectedRoute>} />
          <Route path="/vehicles" element={<ProtectedRoute><VehiclesPage /></ProtectedRoute>} />
          <Route path="/vehicles/new" element={<ProtectedRoute><NewVehiclePage /></ProtectedRoute>} />
          <Route path="/inspections" element={<ProtectedRoute><InspectionsPage /></ProtectedRoute>} />
          <Route path="/crm" element={<ProtectedRoute><CRMPage /></ProtectedRoute>} />
          <Route path="/sales" element={<ProtectedRoute><SalesPage /></ProtectedRoute>} />
          <Route path="/payments" element={<ProtectedRoute><PaymentsPage /></ProtectedRoute>} />
          <Route path="/service" element={<ProtectedRoute><ServicePage /></ProtectedRoute>} />
          <Route path="/analytics" element={<ProtectedRoute><AnalyticsPage /></ProtectedRoute>} />
          <Route path="/audit/bulk" element={<ProtectedRoute><BulkAuditPage /></ProtectedRoute>} />
          <Route path="/audit/dashboard" element={<ProtectedRoute><AuditDashboardPage /></ProtectedRoute>} />
          <Route path="/team" element={<ProtectedRoute><TeamAndSettingsPage /></ProtectedRoute>} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  );
};

export default App;
