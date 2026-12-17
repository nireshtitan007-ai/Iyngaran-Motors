# Iyngaran Motors — Maintenance & Operations Guide

## 1. Security & Secrets Hygiene
- Never commit `.env` files. Rotate `JWT_ACCESS_SECRET` and `JWT_REFRESH_SECRET` immediately if compromised (rotating `JWT_REFRESH_SECRET` or revoking `auth_sessions` invalidates active refresh tokens).
- Audit logs (`audit_logs`, `audit_activity_logs`) and `inventory_history` are append-only; never truncate or overwrite them.

## 2. Database Backups & Atlas M0 Monitoring
- Atlas M0 does not include automated continuous cloud backups; schedule regular `mongodump` exports to encrypted storage before schema changes or major imports.
- Monitor Atlas M0 storage (512 MB cap) and connection count (100 max). Keep all photos/PDFs in Supabase Storage—never store binary blobs in MongoDB.

## 3. Running Verification Tests
```powershell
# Backend tests (in-memory adapter by default; set TEST_MONGODB_URI for live Atlas/MongoDB testing)
cd backend
.\.venv\Scripts\python.exe -m pytest -v

# Web TypeScript + Vite build
cd ..\web
npm run build

# Mobile TypeScript check
cd ..\mobile
npm run typecheck
```
