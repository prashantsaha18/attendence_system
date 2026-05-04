# attendance-system

Face recognition attendance system with separate Admin and Employee dashboards.
Built with Flask + OpenCV. Deployed on Vercel + Neon PostgreSQL.

---

## How it works

### Three screens

**1. Setup (first visit ever)**
The very first person to open the site sees a setup form.
They fill in username, email and password — that creates the super admin account.
After that, the setup page is permanently locked.

**2. Admin dashboard**
- Add employees
- Register their face photos
- Create login accounts for employees
- Watch live camera and mark attendance via face scan
- View all attendance records, export CSV, reset passwords

**3. Employee dashboard**
- See today's attendance status
- View their own history (last 30 / 60 / 90 days)
- Weekly calendar view
- Change their own password
- Cannot see other employees' data at all

### How attendance gets marked
The camera page does a face scan every 4 seconds.
If a face matches someone in the database, it marks their check-in automatically.
A second scan later in the day marks their check-out.
There is a 5-minute cooldown to prevent duplicate entries.

---

## Deploy (GitHub → Vercel)

### 1. Push to GitHub

```bash
git init
git add .
git commit -m "first commit"
git branch -M main
git remote add origin https://github.com/YOUR_USERNAME/attendance-system.git
git push -u origin main
```

### 2. Connect to Vercel

Go to [vercel.com](https://vercel.com) → Add New → Project → Import your repo.
Vercel reads `vercel.json` automatically — do not change any build settings.

### 3. Add environment variables

In Vercel: Project → Settings → Environment Variables

| Key | Value |
|-----|-------|
| `SECRET_KEY` | `python -c "import secrets; print(secrets.token_hex(32))"` |
| `JWT_SECRET_KEY` | Run same command again (use a different output) |
| `DATABASE_URL` | `postgresql://neondb_owner:npg_TrHREniga7A8@ep-noisy-frog-amsla7ni.c-5.us-east-1.aws.neon.tech/neondb?sslmode=require` |

### 4. Deploy

Click Deploy. Tables are created automatically on the first request.

### 5. First login — create your admin

Open your Vercel URL. You will see the **Setup** form.
Fill in a username, email and password. That becomes your admin account.

---

## Running locally

```bash
python -m venv venv
source venv/bin/activate      # Windows: venv\Scripts\activate

pip install -r requirements.txt
pip install pytest

cp .env.example .env
# Edit .env — paste in your DATABASE_URL and generate SECRET keys

python run.py
# http://localhost:5000
```

Run tests:
```bash
pytest tests.py -v
```

---

## Project structure

```
attendance-system/
├── api/index.py              ← Vercel entry point
├── app.py                    ← Flask factory
├── config.py                 ← Settings per environment
├── run.py                    ← Local dev server
├── tests.py                  ← Pytest suite
│
├── models/
│   └── database.py           ← User, Employee, FaceEncoding,
│                               AttendanceRecord, RecognitionLog
├── services/
│   ├── face_service.py       ← OpenCV face detect + match
│   └── attendance_service.py ← Check-in / check-out logic
│
├── routes/
│   ├── auth.py               ← Setup, login, create-login, reset-password
│   ├── employees.py          ← Admin: CRUD + face registration
│   ├── me.py                 ← Employee: own data only
│   ├── attendance.py         ← Admin: all records, export, stats
│   └── recognition.py        ← Face scan → mark attendance
│
├── templates/index.html      ← Single HTML file, all 3 views
├── static/css/style.css
├── static/js/app.js
│
├── vercel.json
├── .vercelignore
├── .env.example
└── .github/workflows/ci.yml  ← Auto-test on every push
```

---

## API reference

```
# Setup (first run only)
GET  /api/auth/setup-status      → { needs_setup: bool }
POST /api/auth/setup             → creates super admin

# Auth (everyone)
POST /api/auth/login             → { access_token, user }
POST /api/auth/refresh
POST /api/auth/logout
GET  /api/auth/me

# Admin only
POST /api/auth/create-employee-login
POST /api/auth/reset-password
POST /api/auth/change-password   ← any user (own password)

GET  /api/employees/
POST /api/employees/
PUT  /api/employees/{id}
DELETE /api/employees/{id}
POST /api/employees/{id}/register-face
DELETE /api/employees/{id}/register-face
GET  /api/employees/departments/list

GET  /api/attendance/today
GET  /api/attendance/summary
GET  /api/attendance/summary/week
GET  /api/attendance/range
GET  /api/attendance/export/csv
POST /api/attendance/manual
GET  /api/attendance/stats

GET  /api/recognize/logs

# Employee only
GET  /api/me/today
GET  /api/me/attendance
GET  /api/me/stats
GET  /api/me/week
GET  /api/me/profile

# Public (no login needed — kiosk camera)
POST /api/recognize/
POST /api/recognize/checkout
GET  /api/recognize/status
```

---

## Common issues

**Setup page shows after I already created an admin**
Unlikely — but if it does, check your database connection. Tables may not have been created properly.

**`channel_binding` error**
Remove `&channel_binding=require` from `DATABASE_URL`. Use only `?sslmode=require`.

**Employee can't log in**
Admin must create a login account for them first via Employees → `+ Login`.

**Face not detected**
Upload a clear, front-facing photo with good lighting. No sunglasses or heavy shadows.

**Camera not working**
Browsers require HTTPS for camera access. Your Vercel URL has HTTPS — it should work.
