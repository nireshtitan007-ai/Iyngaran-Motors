# Iyngaran Motors

**Specialized Two-Wheeler Business Management SaaS Platform** (India-first, globally extensible).

## Architecture Overview
- **Backend (`/backend`):** Python 3.12 + FastAPI + Pydantic v2 + PyMongo Async API (`AsyncMongoClient`) + Argon2id + JWT with Refresh Token Rotation + Multi-Tenant RBAC.
- **Web (`/web`):** React + TypeScript + Vite + Tailwind CSS.
- **Mobile (`/mobile`):** React Native + Expo + TypeScript (Phase 5).
- **Database:** MongoDB Atlas M0 (strict `business_id` tenant isolation, `branch_id` scoping, atomic transactions).
- **Object Storage:** Supabase Storage private buckets with backend-issued short-lived signed URLs.

## Getting Started (Phase 1 — Backend)
1. Copy `backend/.env.example` to `backend/.env` and fill in your `MONGODB_URI` and cryptographic secrets.
2. Create and activate the Python virtual environment:
   ```powershell
   cd backend
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```
3. Initialize MongoDB collections, validators, and indexes:
   ```powershell
   python -m app.scripts.init_db
   ```
4. Run the API server:
   ```powershell
   uvicorn app.main:app --reload --port 8000
   ```
5. Open Swagger UI at `http://localhost:8000/docs`.
