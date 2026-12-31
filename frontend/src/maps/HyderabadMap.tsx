import React, { useEffect, useState } from "react";
import { CircleMarker, MapContainer, Popup, TileLayer, useMap } from "react-leaflet";

export interface MapMarkerItem {
  id: string;
  employee_name: string;
  employee_id?: string;
  department?: string;
  ip_address: string;
  location_label: string;
  latitude: number;
  longitude: number;
  distance_km: number;
  risk_score: number;
  status: string;
  is_impossible_travel?: boolean;
  is_demo?: boolean;
  timestamp?: string;
}

const STATUS_COLORS: Record<string, string> = {
  normal: "#10B981",
  previous: "#2563EB",
  suspicious: "#F59E0B",
  blocked: "#EF4444",
};

type MapRegion = "world" | "hyderabad" | "usa";

const VIEWS: Record<MapRegion, { center: [number, number]; zoom: number; label: string }> = {
  world: { center: [28.0, 10.0], zoom: 2, label: "All (World)" },
  hyderabad: { center: [17.385, 78.4867], zoom: 11, label: "India / Hyderabad" },
  usa: { center: [38.5, -96.0], zoom: 4, label: "USA" },
};

const MapViewController: React.FC<{ region: MapRegion }> = ({ region }) => {
  const map = useMap();
  useEffect(() => {
    const v = VIEWS[region];
    map.flyTo(v.center, v.zoom, { duration: 0.9 });
  }, [region, map]);
  return null;
};

export const HyderabadMap: React.FC<{ markers: MapMarkerItem[]; height?: number }> = ({
  markers,
  height = 460,
}) => {
  const [region, setRegion] = useState<MapRegion>("world");
  const mapboxToken = import.meta.env.VITE_MAPBOX_TOKEN;
  const useMapbox = Boolean(mapboxToken && mapboxToken.startsWith("pk."));

  const tileUrl = useMapbox
    ? `https://api.mapbox.com/styles/v1/mapbox/streets-v12/tiles/{z}/{x}/{y}?access_token=${mapboxToken}`
    : "https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png";

  const attribution = useMapbox
    ? "&copy; Mapbox &copy; OpenStreetMap"
    : "&copy; OpenStreetMap contributors";

  return (
    <div className="space-y-2.5">
      <div className="flex flex-wrap items-center gap-2">
        {(Object.keys(VIEWS) as MapRegion[]).map((key) => (
          <button
            key={key}
            type="button"
            onClick={() => setRegion(key)}
            className={`px-3 py-1 rounded-lg text-xs font-medium transition ${
              region === key
                ? "bg-blue-600 text-white"
                : "bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-300 hover:bg-slate-200 dark:hover:bg-slate-700"
            }`}
          >
            {VIEWS[key].label}
          </button>
        ))}
      </div>

      <div style={{ height }} className="w-full rounded-xl overflow-hidden border border-slate-200 dark:border-slate-800">
        <MapContainer center={VIEWS.world.center} zoom={VIEWS.world.zoom} style={{ height: "100%", width: "100%" }}>
          <MapViewController region={region} />
          <TileLayer
            url={tileUrl}
            attribution={attribution}
            tileSize={useMapbox ? 512 : 256}
            zoomOffset={useMapbox ? -1 : 0}
          />
          {markers.map((m) => (
            <CircleMarker
              key={m.id}
              center={[m.latitude, m.longitude]}
              radius={m.status === "blocked" ? 10 : 8}
              pathOptions={{
                color: STATUS_COLORS[m.status] || "#2563EB",
                fillColor: STATUS_COLORS[m.status] || "#2563EB",
                fillOpacity: 0.82,
                weight: 2,
              }}
            >
              <Popup>
                <div className="text-xs space-y-1 min-w-[190px]">
                  <div className="font-bold text-slate-900">{m.employee_name}</div>
                  <div className="text-slate-600">{m.location_label}</div>
                  <div>IP: <span className="font-mono">{m.ip_address}</span></div>
                  <div>Distance: <strong>{m.distance_km} km</strong></div>
                  <div>Risk Score: <strong>{m.risk_score}/100</strong></div>
                  <div>Status: <strong className="uppercase">{m.status}</strong></div>
                  {m.is_impossible_travel && (
                    <div className="text-red-600 font-semibold">Impossible Travel Flagged</div>
                  )}
                </div>
              </Popup>
            </CircleMarker>
          ))}
        </MapContainer>
      </div>
    </div>
  );
};
