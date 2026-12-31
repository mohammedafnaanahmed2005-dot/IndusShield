"""Location Intelligence provider abstraction, Haversine distance & Hyderabad demo mode."""
from __future__ import annotations

import math
from typing import Any, Dict, Optional

import httpx

from app.core.config import settings

# Exact requested Hyderabad demo coordinates
DEMO_LOCATIONS: Dict[str, Dict[str, Any]] = {
    "hyderabad": {
        "label": "Hyderabad HQ (DEMO DATA)",
        "city": "Hyderabad",
        "region": "Telangana",
        "country": "India",
        "latitude": 17.3850,
        "longitude": 78.4867,
        "ip_address": "103.21.125.10",
        "base_risk": 5.0,
    },
    "hitec_city": {
        "label": "HITEC City Plant (DEMO DATA)",
        "city": "Hyderabad",
        "region": "Telangana",
        "country": "India",
        "latitude": 17.4435,
        "longitude": 78.3772,
        "ip_address": "103.21.125.44",
        "base_risk": 8.0,
    },
    "rgia": {
        "label": "Rajiv Gandhi Intl Airport (DEMO DATA)",
        "city": "Shamshabad, Hyderabad",
        "region": "Telangana",
        "country": "India",
        "latitude": 17.2403,
        "longitude": 78.4294,
        "ip_address": "49.207.18.92",
        "base_risk": 28.0,
    },
    "mumbai": {
        "label": "Mumbai Remote Gateway (DEMO DATA)",
        "city": "Mumbai",
        "region": "Maharashtra",
        "country": "India",
        "latitude": 19.0760,
        "longitude": 72.8777,
        "ip_address": "182.73.112.64",
        "base_risk": 62.0,
    },
    "london": {
        "label": "Unknown Foreign Proxy — London (DEMO DATA)",
        "city": "London",
        "region": "England",
        "country": "United Kingdom",
        "latitude": 51.5072,
        "longitude": -0.1276,
        "ip_address": "185.220.101.19",
        "base_risk": 86.0,
    },
}


CITY_COORDINATES: Dict[str, Dict[str, Any]] = {
    "hyderabad": {"city": "Hyderabad", "region": "Telangana", "country": "India", "latitude": 17.3850, "longitude": 78.4867},
    "hitec city": {"city": "HITEC City, Hyderabad", "region": "Telangana", "country": "India", "latitude": 17.4435, "longitude": 78.3772},
    "shamshabad": {"city": "Shamshabad, Hyderabad", "region": "Telangana", "country": "India", "latitude": 17.2403, "longitude": 78.4294},
    "secunderabad": {"city": "Secunderabad", "region": "Telangana", "country": "India", "latitude": 17.4399, "longitude": 78.4983},
    "bengaluru": {"city": "Bengaluru", "region": "Karnataka", "country": "India", "latitude": 12.9716, "longitude": 77.5946},
    "bangalore": {"city": "Bengaluru", "region": "Karnataka", "country": "India", "latitude": 12.9716, "longitude": 77.5946},
    "mumbai": {"city": "Mumbai", "region": "Maharashtra", "country": "India", "latitude": 19.0760, "longitude": 72.8777},
    "chennai": {"city": "Chennai", "region": "Tamil Nadu", "country": "India", "latitude": 13.0827, "longitude": 80.2707},
    "delhi": {"city": "New Delhi", "region": "Delhi", "country": "India", "latitude": 28.6139, "longitude": 77.2090},
    "new delhi": {"city": "New Delhi", "region": "Delhi", "country": "India", "latitude": 28.6139, "longitude": 77.2090},
    "pune": {"city": "Pune", "region": "Maharashtra", "country": "India", "latitude": 18.5204, "longitude": 73.8567},
    "kolkata": {"city": "Kolkata", "region": "West Bengal", "country": "India", "latitude": 22.5726, "longitude": 88.3639},
    "ahmedabad": {"city": "Ahmedabad", "region": "Gujarat", "country": "India", "latitude": 23.0225, "longitude": 72.5714},
    "visakhapatnam": {"city": "Visakhapatnam", "region": "Andhra Pradesh", "country": "India", "latitude": 17.6868, "longitude": 83.2185},
    "vijayawada": {"city": "Vijayawada", "region": "Andhra Pradesh", "country": "India", "latitude": 16.5062, "longitude": 80.6480},
    "warangal": {"city": "Warangal", "region": "Telangana", "country": "India", "latitude": 17.9689, "longitude": 79.5941},
    "london": {"city": "London", "region": "England", "country": "United Kingdom", "latitude": 51.5072, "longitude": -0.1276},
    "new york": {"city": "New York", "region": "NY", "country": "USA", "latitude": 40.7128, "longitude": -74.0060},
    "san francisco": {"city": "San Francisco", "region": "CA", "country": "USA", "latitude": 37.7749, "longitude": -122.4194},
    "austin": {"city": "Austin", "region": "TX", "country": "USA", "latitude": 30.2672, "longitude": -97.7431},
    "chicago": {"city": "Chicago", "region": "IL", "country": "USA", "latitude": 41.8781, "longitude": -87.6298},
    "seattle": {"city": "Seattle", "region": "WA", "country": "USA", "latitude": 47.6062, "longitude": -122.3321},
    "boston": {"city": "Boston", "region": "MA", "country": "USA", "latitude": 42.3601, "longitude": -71.0589},
}


def resolve_city(city_name: Optional[str]) -> Dict[str, Any]:
    """Resolve a user-supplied city name to approximate coordinates for the SOC map."""
    key = (city_name or "hyderabad").strip().lower()
    if key in CITY_COORDINATES:
        return dict(CITY_COORDINATES[key])
    for k, val in CITY_COORDINATES.items():
        if k in key or key in k:
            return dict(val)
    return {
        "city": (city_name or "Hyderabad").strip() or "Hyderabad",
        "region": "Telangana",
        "country": "India",
        "latitude": 17.3850,
        "longitude": 78.4867,
    }


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Calculate great-circle Haversine distance in kilometers between two coordinates."""
    r = 6371.0
    p1 = math.radians(lat1)
    p2 = math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2.0) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2.0) ** 2
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))
    return round(r * c, 2)


class LocationIntelligenceService:
    """Provider abstraction: FortiGuard when configured with documented URL+key, else Hyderabad Demo."""

    def lookup(
        self,
        ip_address: Optional[str] = None,
        demo_preset: Optional[str] = None,
        prev_lat: Optional[float] = None,
        prev_lon: Optional[float] = None,
        hours_since_prev: Optional[float] = None,
    ) -> Dict[str, Any]:
        result: Optional[Dict[str, Any]] = None

        # Only attempt FortiGuard when BOTH an authorized API URL and API key are configured
        if settings.LOCATION_PROVIDER == "fortiguard" and settings.FORTIGUARD_API_URL and settings.FORTIGUARD_API_KEY and ip_address:
            result = self._lookup_fortiguard(ip_address)

        if result is None:
            key = (demo_preset or "hyderabad").lower()
            if key in DEMO_LOCATIONS:
                preset = DEMO_LOCATIONS[key]
                result = {
                    "ip_address": ip_address or preset["ip_address"],
                    "city": preset["city"],
                    "region": preset["region"],
                    "country": preset["country"],
                    "location_label": preset["label"],
                    "latitude": preset["latitude"],
                    "longitude": preset["longitude"],
                    "provider": "hyderabad_demo",
                    "is_demo": True,
                    "risk_score": preset["base_risk"],
                }
            else:
                geo = resolve_city(key)
                result = {
                    "ip_address": ip_address or "198.51.100.10",
                    "city": geo["city"],
                    "region": geo["region"],
                    "country": geo["country"],
                    "location_label": f"{geo['city']}, {geo['country']} (DEMO DATA)",
                    "latitude": geo["latitude"],
                    "longitude": geo["longitude"],
                    "provider": "city_demo",
                    "is_demo": True,
                    "risk_score": 8.0,
                }

        # Distance & impossible-travel heuristic
        distance_km = 0.0
        impossible = False
        if prev_lat is not None and prev_lon is not None:
            distance_km = haversine_km(prev_lat, prev_lon, result["latitude"], result["longitude"])
            if hours_since_prev is not None and hours_since_prev > 0:
                speed_kmh = distance_km / hours_since_prev
                if speed_kmh > 900.0 and distance_km > 150.0:
                    impossible = True
                    result["risk_score"] = max(result["risk_score"], 85.0)
            elif distance_km > 500.0:
                result["risk_score"] = max(result["risk_score"], 68.0)

        status = "normal"
        if impossible or result["risk_score"] >= 75.0:
            status = "blocked"
        elif result["risk_score"] >= 35.0:
            status = "suspicious"

        result["distance_km"] = distance_km
        result["is_impossible_travel"] = impossible
        result["status"] = status
        result["fortiguard_key_configured"] = bool(settings.FORTIGUARD_API_KEY)
        return result

    def _lookup_fortiguard(self, ip_address: str) -> Optional[Dict[str, Any]]:
        try:
            with httpx.Client(timeout=4.0) as client:
                resp = client.get(
                    settings.FORTIGUARD_API_URL,
                    params={"ip": ip_address},
                    headers={"Authorization": f"Bearer {settings.FORTIGUARD_API_KEY}"},
                )
                if resp.status_code != 200:
                    return None
                data = resp.json()
                return {
                    "ip_address": ip_address,
                    "city": data.get("city", "Unknown"),
                    "region": data.get("region", ""),
                    "country": data.get("country", "Unknown"),
                    "location_label": f"{data.get('city', 'Unknown')}, {data.get('country', '')}",
                    "latitude": float(data.get("latitude", 17.3850)),
                    "longitude": float(data.get("longitude", 78.4867)),
                    "provider": "fortiguard",
                    "is_demo": False,
                    "risk_score": float(data.get("risk_score", 15.0)),
                }
        except Exception:
            return None


location_service = LocationIntelligenceService()
