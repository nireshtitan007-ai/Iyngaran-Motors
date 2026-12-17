# Iyngaran Motors — Deployment Guide (Free-First Stack)

## 1. MongoDB Atlas M0 Setup
1. Create a free **M0** cluster on MongoDB Atlas (Mumbai `ap-south-1` recommended for India).
2. Create a database user with `readWrite` permissions on `iyngaran_motors` and restrict Network Access to Render egress IPs (or `0.0.0.0/0` with strong credentials + TLS).
3. Copy the SRV connection string into `MONGODB_URI`.
4. Run index initialization once from `backend/`:
   ```powershell
   .\.venv\Scripts\python.exe -m app.scripts.init_db
   .\.venv\Scripts\python.exe -m app.scripts.seed_superadmin
   ```

## 2. Supabase Storage (Private Media Bucket)
1. Create a free Supabase project.
2. Create a **Private** storage bucket named `iyngaran-private-media` (never set it public).
3. Set `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, and `SUPABASE_STORAGE_BUCKET` in backend environment variables.

## 3. Backend API (Render Free Web Service)
- **Root Directory:** `backend`
- **Build Command:** `pip install -r requirements.txt`
- **Start Command:** `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
- **Required Env Vars:** `APP_ENV=production`, `MONGODB_URI`, `MONGODB_DB_NAME`, `JWT_ACCESS_SECRET` (64+ hex chars), `JWT_REFRESH_SECRET` (different 64+ hex chars), `CORS_ORIGINS=https://your-vercel-domain.vercel.app`, `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `SUPABASE_STORAGE_BUCKET`.
- *Free-Tier Note:* Render Free spins down after 15 min of inactivity (~30–50s cold start). Upgrade to Render Starter when dealerships use the system continuously.

## 4. Web Frontend (Vercel)
- **Root Directory:** `web`
- **Build Command:** `npm run build`
- **Output Directory:** `dist`
- **Env Vars:** `VITE_API_BASE_URL=https://your-render-api.onrender.com/api/v1`
- Add a `vercel.json` SPA rewrite (`/* -> /index.html`) if deploying custom routes like `/dealer/:slug`.

## 5. Android Mobile App (Expo / EAS)
- Set `EXPO_PUBLIC_API_BASE_URL` in `mobile/.env`.
- Run `npx expo start --android` for development or `npx eas build -p android --profile preview` for an installable Android APK.
