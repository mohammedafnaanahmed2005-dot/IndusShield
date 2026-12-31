import React, { useEffect, useState } from "react";
import { Globe, MapPin, ShieldAlert } from "lucide-react";
import { HyderabadMap, MapMarkerItem } from "../maps/HyderabadMap";
import { api } from "../services/api";

export const LocationIntelligence: React.FC = () => {
  const [markers, setMarkers] = useState<MapMarkerItem[]>([]);
  const [providerInfo, setProviderInfo] = useState<{ provider: string; fortiguard_configured: boolean }>({
    provider: "hyderabad_demo",
    fortiguard_configured: false,
  });
  const [preset, setPreset] = useState("hitec_city");
  const [lookupResult, setLookupResult] = useState<Record<string, unknown> | null>(null);

  useEffect(() => {
    api.get("/api/admin/locations/map").then(({ data }) => {
      setMarkers(data.markers || []);
      setProviderInfo({
        provider: data.provider,
        fortiguard_configured: data.fortiguard_configured,
      });
    });
  }, []);

  const runLookup = async () => {
    const { data } = await api.post("/api/location/lookup", { demo_preset: preset });
    setLookupResult(data);
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <span className="text-xs font-semibold px-2.5 py-1 rounded-full bg-amber-100 text-amber-800 dark:bg-amber-900/30 dark:text-amber-300">
            DEMO DATA — HYDERABAD MODE
          </span>
          <span className="text-xs text-slate-500">
            Provider: <strong>{providerInfo.provider}</strong> • FortiGuard API: {providerInfo.fortiguard_configured ? "Configured" : "Fallback Active"}
          </span>
        </div>

        <div className="flex items-center gap-2">
          <select value={preset} onChange={(e) => setPreset(e.target.value)} className="input-field w-48 py-1.5">
            <option value="hyderabad">Hyderabad HQ</option>
            <option value="hitec_city">HITEC City Plant</option>
            <option value="rgia">RGIA Airport</option>
            <option value="mumbai">Mumbai Gateway</option>
            <option value="london">London Foreign Proxy</option>
          </select>
          <button onClick={runLookup} className="btn-primary py-1.5">
            <Globe className="w-4 h-4" /> Test Lookup
          </button>
        </div>
      </div>

      {lookupResult && (
        <div className="enterprise-card p-4 text-xs flex flex-wrap gap-6 items-center">
          <div><span className="text-slate-500">Location:</span> <strong>{String(lookupResult.location_label)}</strong></div>
          <div><span className="text-slate-500">Haversine Distance:</span> <strong>{String(lookupResult.distance_km)} km</strong></div>
          <div><span className="text-slate-500">Risk Score:</span> <strong>{String(lookupResult.risk_score)}/100</strong></div>
          <div><span className="text-slate-500">Status:</span> <strong className="uppercase">{String(lookupResult.status)}</strong></div>
        </div>
      )}

      <div className="enterprise-card p-5 space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-semibold flex items-center gap-2">
            <MapPin className="w-4 h-4 text-blue-600" /> Interactive Login Intelligence Map
          </h2>
          <div className="flex items-center gap-4 text-xs">
            <span className="flex items-center gap-1"><span className="w-2.5 h-2.5 rounded-full bg-emerald-500" /> Normal</span>
            <span className="flex items-center gap-1"><span className="w-2.5 h-2.5 rounded-full bg-blue-600" /> Previous</span>
            <span className="flex items-center gap-1"><span className="w-2.5 h-2.5 rounded-full bg-amber-500" /> Suspicious</span>
            <span className="flex items-center gap-1"><span className="w-2.5 h-2.5 rounded-full bg-red-500" /> Blocked</span>
          </div>
        </div>
        <HyderabadMap markers={markers} />
      </div>

      <div className="enterprise-card overflow-x-auto">
        <div className="px-5 py-3 border-b border-slate-200 dark:border-slate-800 flex items-center gap-2 text-sm font-semibold">
          <ShieldAlert className="w-4 h-4 text-amber-500" /> Recent Location Events
        </div>
        <table className="w-full text-xs">
          <thead className="bg-slate-50 dark:bg-slate-800/70 text-slate-500 uppercase">
            <tr>
              <th className="text-left px-4 py-2.5">Employee</th>
              <th className="text-left px-4 py-2.5">Location (DEMO)</th>
              <th className="text-left px-4 py-2.5">IP Address</th>
              <th className="text-left px-4 py-2.5">Distance</th>
              <th className="text-left px-4 py-2.5">Risk</th>
              <th className="text-left px-4 py-2.5">Status</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
            {markers.slice(0, 15).map((m) => (
              <tr key={m.id}>
                <td className="px-4 py-2.5 font-medium">{m.employee_name}</td>
                <td className="px-4 py-2.5">{m.location_label}</td>
                <td className="px-4 py-2.5 font-mono">{m.ip_address}</td>
                <td className="px-4 py-2.5">{m.distance_km} km</td>
                <td className="px-4 py-2.5 font-semibold">{m.risk_score}</td>
                <td className="px-4 py-2.5">
                  <span className={`px-2 py-0.5 rounded-full uppercase font-semibold ${
                    m.status === "blocked" ? "bg-red-100 text-red-700" :
                    m.status === "suspicious" ? "bg-amber-100 text-amber-700" :
                    "bg-emerald-100 text-emerald-700"
                  }`}>
                    {m.status}
                  </span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
};
