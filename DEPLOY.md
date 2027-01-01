# Deploying TomEase for free

| Piece | Where |
|---|---|
| API | Render (free web service, built from `Dockerfile`) |
| Database and scan photos | Neon (free Postgres) |
| Website | Vercel |
| Keep-awake | cron-job.org, plus UptimeRobot for alerts |
| Android app | EAS build, APK shared from GitHub Releases |

## 0. Publish the model file (once per model)
The model (about 94 MB) is too big for git. The current model is already published. For a new one, upload `backend/model_files/tomease.onnx`
to a GitHub Release, put its download address in the `url` field of
`backend/model_files/tomease.json`, then commit.

## 1. Database
Create a Neon account and project (region: Singapore). Copy the connection string.

## 2. API on Render
New > Blueprint, pick this repository (it reads `render.yaml`). Type in:
- `DATABASE_URL`: the Neon string
- `ADMIN_EMAIL`: your own email, then register that account straight away
- `AGROMONITORING_API_KEY`: optional

`JWT_SECRET_KEY` is generated for you. Never commit any of these.

If an old `tomease` service already exists and is not a Docker service, delete it
first. If your new address is not `https://tomease.onrender.com`, update
`VITE_API_BASE` in Vercel and `EXPO_PUBLIC_API_URL` in `mobile/eas.json`.
Suspend any other free Render services: they share the same 750 hours a month.

Check `https://<your-service>.onrender.com/health` shows `"model_loaded": true`.

## 3. Website
In Vercel, set `VITE_API_BASE` to the API address and redeploy.

## 4. Keep it awake
- cron-job.org: call `/health` every 10 minutes, with failure emails on.
- UptimeRobot: monitor the same address so you hear about outages.

## 5. Android app
```
cd mobile
npx eas-cli login
npx eas-cli build -p android --profile preview
```

## Limits to expect
- Render may restart a free service at any time; no free host guarantees uptime.
- Neon's free storage is about 1 GB. Each scan uses roughly 0.2 MB (a few thousand scans).
- Measured under Render's limits (512 MB, 0.1 CPU): peak memory about 320 MB,
  a scan 2 to 5 seconds, startup about 15 seconds.

## Running locally
```
cd backend
pip install -r requirements.txt
uvicorn app.main:app --reload
python -m unittest discover -s tests
```
