# Industrial Adaptive Authentication & AI Security Intelligence Platform

An enterprise-grade web application for **Industrial Manufacturing Solutions Pvt. Ltd.** featuring:

- **Separate Role-Based Authentication**: Simple email/password login for Administrators; multi-factor adaptive authentication (password + webcam face verification + typing behavioural check + risk evaluation + Email OTP) for Employees.
- **Computer Vision Engine**: OpenCV face detection, quality check, passive liveness heuristic, 128-dim L2-normalized embeddings encrypted at rest with Fernet, cosine similarity matching, and Ultralytics YOLO wrapper (with graceful OpenCV HOG fallback).
- **Typing Behavioural Biometrics**: Privacy-preserving timing feature extraction (WPM, key hold, inter-key latency, rhythm variance, pause duration) evaluated via `StandardScaler` + `IsolationForest` against employee-specific baselines.
- **Adaptive Risk Engine**: Configurable weights (Face 35%, Typing 25%, Device 15%, Location 15%, Session 10%) with **hard security rule overrides** (confirmed face mismatch cannot be overridden by Email OTP).
- **Location Intelligence**: FortiGuard provider abstraction + Hyderabad demo mode (exact coordinates for Hyderabad HQ `17.3850, 78.4867`, HITEC City `17.4435, 78.3772`, RGIA `17.2403, 78.4294`), Haversine distance & impossible-travel heuristic, React Leaflet with Mapbox/OpenStreetMap switcher.
- **SOC Dashboard & 3D Analytics**: 8 KPI cards, Recharts 2D charts, interactive **Plotly.js 3D scatter visualizations**, real-time WebSocket alerts with audio option, and CSV + PDF (ReportLab) incident report exports.
- **Deployment Ready**: **Vercel Services** (root `vercel.json` routes between the Vite frontend and FastAPI API), **Streamlit Cloud** (`streamlit_app/app.py`), and **Docker Compose** (`docker-compose.yml` with PostgreSQL).

## Demo Credentials

| Role | Email | Password |
|---|---|---|
| Administrator | `admin@industrial-mfg.local` | `Admin@12345` |
| Employee | `arjun.mehta@industrial-mfg.local` | `Employee@12345` |

> All synthetic employee, incident, and Hyderabad location records are clearly labeled `DEMO DATA`.

## Local Setup

### 1. Backend (FastAPI — http://localhost:8000)
```bash
cd backend
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```
API docs: http://localhost:8000/docs

### 2. Frontend (React + Vite — http://localhost:5173)
```bash
cd frontend
npm install
npm run dev
```

### 3. Streamlit Companion App (http://localhost:8501)
```bash
streamlit run streamlit_app/app.py
```

### 4. Automated Tests
```bash
pytest tests/test_platform.py -v
```

## Deployment

- **Vercel (Frontend + FastAPI)**: Import the repository and set Vercel's **Root Directory** to `.` (the repository root). The root `vercel.json` defines a `frontend` Vite service and a `backend` FastAPI service. It routes `/api/*`, `/docs`, `/openapi.json`, and `/ws/*` to FastAPI; all other paths go to the frontend. Leave `VITE_API_URL` and `VITE_WS_URL` unset for same-origin service routing. Set `VITE_MAPBOX_TOKEN` if needed. The browser calls the public API routes directly, so no service binding is needed.
- **Vercel (Frontend only)**: If deploying `frontend/` as a separate Vercel project, set `VITE_API_URL` to the public FastAPI base URL before building and ensure backend CORS allows the frontend origin.
- **Streamlit Cloud**: Deploy `streamlit_app/app.py` with `streamlit_app/requirements.txt`. Optionally set `BACKEND_API_URL` secret to link to your hosted FastAPI backend.
- **Docker Compose**: Run `docker compose up --build` (uses PostgreSQL 16).

## Security Note

Never commit `.env`, API keys, or biometric templates to GitHub. `.env.example` contains placeholders only.
