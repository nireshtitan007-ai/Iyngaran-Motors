import React, { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { Bike, CheckCircle2, MapPin, Phone } from "lucide-react";
import { ApiClientError, apiRequest } from "../../api/client";
import { Button, Input } from "../../components/ui/FormControls";

interface PublicVehicle {
  id: string;
  category: string;
  condition_type: string;
  brand: string;
  model: string;
  variant?: string | null;
  manufacturing_year: number;
  fuel_type: string;
  colour: string;
  odometer_reading_km: number;
  selling_price_paise: number;
  description?: string | null;
}

interface CatalogueData {
  business_name: string;
  business_slug: string;
  contact_phone: string;
  city: string;
  state: string;
  vehicles: PublicVehicle[];
}

const formatInr = (paise: number) =>
  new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 0 }).format(
    paise / 100
  );

export const PublicCataloguePage: React.FC = () => {
  const { slug } = useParams<{ slug: string }>();
  const [catalogue, setCatalogue] = useState<CatalogueData | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [selectedVehicleId, setSelectedVehicleId] = useState<string>("");
  const [name, setName] = useState("");
  const [mobile, setMobile] = useState("");
  const [notes, setNotes] = useState("");
  const [submitted, setSubmitted] = useState(false);

  useEffect(() => {
    if (!slug) return;
    apiRequest<CatalogueData>(`/public/catalogue/${slug}`, { skipAuth: true })
      .then(setCatalogue)
      .catch((err) => setError(err instanceof ApiClientError ? err.message : "Catalogue unavailable"));
  }, [slug]);

  const handleEnquiry = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!slug) return;
    await apiRequest(`/public/catalogue/${slug}/enquiries`, {
      method: "POST",
      skipAuth: true,
      body: JSON.stringify({
        name,
        mobile_number: mobile,
        interested_vehicle_id: selectedVehicleId || null,
        notes: notes || null,
      }),
    });
    setSubmitted(true);
    setName("");
    setMobile("");
    setNotes("");
  };

  if (error) {
    return (
      <div className="min-h-screen bg-slate-50 flex items-center justify-center p-6 text-center">
        <div className="max-w-md rounded-2xl border border-slate-200 bg-white p-8">
          <Bike className="mx-auto mb-3 h-9 w-9 text-slate-400" />
          <h1 className="text-lg font-bold text-slate-900">Catalogue Not Available</h1>
          <p className="mt-1 text-sm text-slate-500">{error}</p>
        </div>
      </div>
    );
  }

  if (!catalogue) {
    return (
      <div className="min-h-screen bg-slate-50 flex items-center justify-center text-sm text-slate-500">
        Loading showroom catalogue...
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-slate-50">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4 px-4 py-5">
          <div className="flex items-center gap-3">
            <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-indigo-600 text-white">
              <Bike className="h-6 w-6" />
            </div>
            <div>
              <h1 className="text-xl font-bold text-slate-900">{catalogue.business_name}</h1>
              <div className="flex items-center gap-3 text-xs text-slate-500">
                <span className="inline-flex items-center gap-1">
                  <MapPin className="h-3.5 w-3.5" />
                  {catalogue.city}, {catalogue.state}
                </span>
                <span className="inline-flex items-center gap-1">
                  <Phone className="h-3.5 w-3.5" />
                  {catalogue.contact_phone}
                </span>
              </div>
            </div>
          </div>
          <span className="rounded-full bg-emerald-50 px-3 py-1 text-xs font-semibold text-emerald-700">
            {catalogue.vehicles.length} Two-Wheelers Available
          </span>
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-4 py-8 grid gap-8 lg:grid-cols-3">
        <div className="lg:col-span-2 grid gap-4 sm:grid-cols-2">
          {catalogue.vehicles.map((v) => (
            <div key={v.id} className="rounded-2xl border border-slate-200 bg-white p-5 flex flex-col justify-between shadow-xs">
              <div>
                <div className="flex items-center justify-between">
                  <span className="rounded-full bg-indigo-50 px-2.5 py-0.5 text-xs font-semibold uppercase text-indigo-700">
                    {v.condition_type}
                  </span>
                  <span className="text-xs text-slate-500">{v.manufacturing_year}</span>
                </div>
                <h2 className="mt-2 text-lg font-bold text-slate-900">
                  {v.brand} {v.model} {v.variant ?? ""}
                </h2>
                <p className="mt-1 text-xs text-slate-500">
                  {v.colour} · {v.fuel_type} · {v.odometer_reading_km.toLocaleString("en-IN")} km
                </p>
                {v.description && <p className="mt-2 text-sm text-slate-600">{v.description}</p>}
              </div>
              <div className="mt-4 flex items-center justify-between border-t border-slate-100 pt-3">
                <div className="text-lg font-bold text-slate-900">{formatInr(v.selling_price_paise)}</div>
                <Button
                  variant="secondary"
                  className="px-3 py-1.5 text-xs"
                  onClick={() => {
                    setSelectedVehicleId(v.id);
                    setSubmitted(false);
                  }}
                >
                  Enquire
                </Button>
              </div>
            </div>
          ))}
        </div>

        <aside className="h-fit rounded-2xl border border-slate-200 bg-white p-6 shadow-xs">
          <h2 className="text-base font-bold text-slate-900">Request Callback / Test Ride</h2>
          <p className="mt-1 text-xs text-slate-500">
            Leave your details and {catalogue.business_name} will reach out shortly.
          </p>

          {submitted && (
            <div className="mt-4 flex items-center gap-2 rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-xs text-emerald-800">
              <CheckCircle2 className="h-4 w-4 shrink-0" />
              Enquiry submitted! Our team will contact you soon.
            </div>
          )}

          <form onSubmit={handleEnquiry} className="mt-4 space-y-3">
            <Input label="Your Name" required value={name} onChange={(e) => setName(e.target.value)} />
            <Input label="Mobile Number" required value={mobile} onChange={(e) => setMobile(e.target.value)} placeholder="9876543210" />
            <div className="space-y-1.5">
              <label className="block text-sm font-medium text-slate-700">Interested Bike</label>
              <select
                value={selectedVehicleId}
                onChange={(e) => setSelectedVehicleId(e.target.value)}
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
              >
                <option value="">General Enquiry</option>
                {catalogue.vehicles.map((v) => (
                  <option key={v.id} value={v.id}>
                    {v.brand} {v.model} ({formatInr(v.selling_price_paise)})
                  </option>
                ))}
              </select>
            </div>
            <Input label="Message (Optional)" value={notes} onChange={(e) => setNotes(e.target.value)} />
            <Button type="submit" className="w-full">
              Send Enquiry
            </Button>
          </form>
        </aside>
      </main>
    </div>
  );
};
