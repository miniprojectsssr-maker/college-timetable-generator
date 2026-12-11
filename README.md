# College Automatic Timetable Generator

A full-stack web application for generating clash-free college timetables across semesters and sections using a stateless Python constraint solver, Firebase Authentication & Firestore permanent cloud persistence, independent backend validation, and PDF/Excel/Print exports.

## Architecture & Project Structure

- `firebase-applet-config.json` & `src/firebase.ts` — Firebase Authentication (Google Sign-In) and Firestore persistence layer.
- `firebase-blueprint.json` & `firestore.rules` — Firestore schema blueprint and hardened security rules isolating each user's timetable workspace.
- `backend/constants.py` — Fixed college schedule timings (6 teaching periods/day, fixed Morning Break 11:00–11:15 AM, fixed Lunch 1:15–2:00 PM).
- `backend/database.py` — In-memory repository for unit tests (zero SQLite).
- `backend/validator.py` — Independent backend validator enforcing global faculty clashes, section/room/lab clashes, faculty availability, exact weekly hours, consecutive lab periods, separate working days for different lab subjects, fixed break/lunch timings, Saturday/Sunday rules, and soft faculty relaxation reporting.
- `backend/timetable_generator.py` — Constraint solver with separate-day hard constraint for distinct labs (preferring consecutive working days), 1-hour faculty relaxation optimization, and alternative-arrangement regeneration.
- `backend/exporter.py` — Landscape PDF (PDF 1.4) and multi-sheet Excel (`.xlsx`) exporters with Days vertical and Time horizontal.
- `backend/main.py` — Stateless Python REST API compute & export server.
- `tests/test_validator.py` — Automated unit and integration test suite.
- `server.ts` & `src/` — Express + React + TypeScript + Tailwind CSS frontend.

## Running in a Virtual Environment & Universal Deployment

### 1. Create and activate a Python virtual environment (optional, zero external pip packages required)

Linux / macOS:
```bash
python3 -m venv .venv
source .venv/bin/activate
```

Windows (PowerShell):
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

> `server.ts` automatically detects `PYTHON_BIN`, active `VIRTUAL_ENV` / `CONDA_PREFIX`, or a local `.venv` / `venv` / `env` / `.conda` folder on Linux, macOS, and Windows before falling back to system Python.

### 2. Install Node dependencies

```bash
npm install
```

### 3. Development mode (full-stack Express + Vite + stateless Python engine on port 3000)

```bash
npm run dev
```

Or run the stateless Python compute backend inside your virtual environment and standalone Vite dev server separately (Vite automatically proxies `/api` to `PYTHON_API_PORT`, default `8001`):

```bash
python backend/main.py --host 127.0.0.1 --port 8001
npm run dev:vite
```

### 4. Production build & deployment

```bash
npm run build
NODE_ENV=production npm start
```

### Optional Environment Variables (`.env`)

- `HOST` / `PORT`: Server bind host and port (defaults: `0.0.0.0` and `3000`)
- `PYTHON_BIN`: Explicit path to Python interpreter inside your virtual environment
- `PYTHON_API_HOST` / `PYTHON_API_PORT`: Stateless Python API bind host and port (defaults: `127.0.0.1` and `8001`)
- `VITE_BASE_PATH` / `BASE_PATH`: Deploy under a subpath (e.g., `/timetable/`)
- `VITE_ALLOWED_HOSTS`: Comma-separated allowed hosts or `*` for reverse proxies / VMs (default: `*`)
- `VITE_API_TARGET`: Proxy target for standalone `vite` / `vite preview` (default: `http://127.0.0.1:8001`)
- `GEMINI_API_KEY`: Optional Gemini API key for server-side microphone voice transcription

## Running Tests

```bash
python3 -m unittest discover -s tests -v
```
