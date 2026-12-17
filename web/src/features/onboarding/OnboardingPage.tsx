import React, { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Building2 } from "lucide-react";
import { ApiClientError, apiRequest, tokenStorage } from "../../api/client";
import { AppShell } from "../../components/layout/AppShell";
import { Button, Input } from "../../components/ui/FormControls";
import { useAuth } from "../../stores/authStore";

export const OnboardingPage: React.FC = () => {
  const navigate = useNavigate();
  const { user, refreshMe } = useAuth();

  const [name, setName] = useState("");
  const [businessType, setBusinessType] = useState("used_dealer");
  const [phone, setPhone] = useState("");
  const [email, setEmail] = useState(user?.email ?? "");
  const [line1, setLine1] = useState("");
  const [city, setCity] = useState("");
  const [state, setState] = useState("Tamil Nadu");
  const [pincode, setPincode] = useState("");
  const [hqName, setHqName] = useState("Main Showroom");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const res = await apiRequest<{ business: { id: string } }>("/businesses", {
        method: "POST",
        body: JSON.stringify({
          name,
          business_type: businessType,
          contact_phone: phone,
          contact_email: email,
          hq_branch_name: hqName,
          address: { line1, city, state, pincode, country: "India" },
        }),
      });
      tokenStorage.setActiveBusinessId(res.business.id);
      await refreshMe();
      navigate("/");
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to create business");
    } finally {
      setLoading(false);
    }
  };

  return (
    <AppShell>
      <div className="mx-auto max-w-2xl rounded-2xl border border-slate-200 bg-white p-6 sm:p-8 shadow-sm">
        <div className="mb-6 flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-indigo-50 text-indigo-600">
            <Building2 className="h-5 w-5" />
          </div>
          <div>
            <h1 className="text-xl font-bold text-slate-900">Set up your Two-Wheeler Business</h1>
            <p className="text-sm text-slate-500">
              Creates your tenant workspace, HQ showroom branch, and 8 default staff roles.
            </p>
          </div>
        </div>

        {error && (
          <div className="mb-4 rounded-lg border border-red-200 bg-red-50 px-3.5 py-2.5 text-sm text-red-700">
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="grid gap-4 sm:grid-cols-2">
            <Input
              label="Business / Dealership Name"
              required
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="Sri Murugan Motors"
            />
            <div className="space-y-1.5">
              <label className="block text-sm font-medium text-slate-700">Business Type</label>
              <select
                value={businessType}
                onChange={(e) => setBusinessType(e.target.value)}
                className="w-full rounded-lg border border-slate-300 bg-white px-3.5 py-2.5 text-sm text-slate-900 focus:border-indigo-500 focus:outline-none"
              >
                <option value="new_dealership">New Two-Wheeler Dealership</option>
                <option value="used_dealer">Used Two-Wheeler Dealer</option>
                <option value="multi_brand">Multi-Brand Outlet</option>
                <option value="broker">Independent Vehicle Consultant / Broker</option>
                <option value="service_centre">Two-Wheeler Service Centre</option>
              </select>
            </div>
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <Input
              label="Business Contact Phone"
              required
              value={phone}
              onChange={(e) => setPhone(e.target.value)}
              placeholder="9876543210"
            />
            <Input
              label="Business Contact Email"
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="sales@dealership.in"
            />
          </div>

          <Input
            label="HQ Showroom Name"
            required
            value={hqName}
            onChange={(e) => setHqName(e.target.value)}
          />

          <Input
            label="Street Address"
            required
            value={line1}
            onChange={(e) => setLine1(e.target.value)}
            placeholder="45 GST Road"
          />

          <div className="grid gap-4 sm:grid-cols-3">
            <Input label="City" required value={city} onChange={(e) => setCity(e.target.value)} />
            <Input label="State" required value={state} onChange={(e) => setState(e.target.value)} />
            <Input
              label="Pincode"
              required
              value={pincode}
              onChange={(e) => setPincode(e.target.value)}
            />
          </div>

          <div className="pt-2 flex justify-end">
            <Button type="submit" loading={loading}>
              Complete Business Onboarding
            </Button>
          </div>
        </form>
      </div>
    </AppShell>
  );
};
