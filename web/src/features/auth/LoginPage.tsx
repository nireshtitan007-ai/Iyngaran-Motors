import React, { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Bike } from "lucide-react";
import { ApiClientError, apiRequest, tokenStorage } from "../../api/client";
import { Button, Input } from "../../components/ui/FormControls";
import { useAuth } from "../../stores/authStore";

export const LoginPage: React.FC = () => {
  const navigate = useNavigate();
  const { refreshMe } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const res = await apiRequest<{ access_token: string; refresh_token: string }>(
        "/auth/login",
        {
          method: "POST",
          skipAuth: true,
          body: JSON.stringify({ email, password, device_info: "web" }),
        }
      );
      tokenStorage.setTokens(res.access_token, res.refresh_token);
      await refreshMe();
      navigate("/");
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Unable to sign in");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-slate-50 flex items-center justify-center px-4">
      <div className="w-full max-w-md rounded-2xl border border-slate-200 bg-white p-8 shadow-sm">
        <div className="mb-6 flex items-center gap-3">
          <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-indigo-600 text-white">
            <Bike className="h-6 w-6" />
          </div>
          <div>
            <h1 className="text-xl font-bold text-slate-900">Iyngaran Motors</h1>
            <p className="text-xs text-slate-500">Two-Wheeler Dealership & Operations OS</p>
          </div>
        </div>

        <h2 className="text-lg font-semibold text-slate-900 mb-1">Sign in to your account</h2>
        <p className="text-sm text-slate-500 mb-6">
          Manage vehicles, inspections, customers, sales and branches.
        </p>

        {error && (
          <div className="mb-4 rounded-lg border border-red-200 bg-red-50 px-3.5 py-2.5 text-sm text-red-700">
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          <Input
            label="Work Email"
            type="email"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="owner@dealership.in"
          />
          <Input
            label="Password"
            type="password"
            required
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder="••••••••"
          />
          <Button type="submit" loading={loading} className="w-full">
            Sign In
          </Button>
        </form>

        <p className="mt-6 text-center text-sm text-slate-600">
          New dealership?{" "}
          <Link to="/register" className="font-semibold text-indigo-600 hover:text-indigo-700">
            Create an account
          </Link>
        </p>
      </div>
    </div>
  );
};
