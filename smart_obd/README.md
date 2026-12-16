# SMART OBD — AI-Powered Vehicle Health Monitoring & Diagnostic System

A dark, automotive-style **Streamlit** dashboard that connects to a car through an **ELM327 OBD-II
(Bluetooth/USB) adapter**, reads live data and fault codes, runs AI anomaly detection, scores vehicle
health and produces maintenance guidance and PDF reports.

## Quick start

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows   (Linux/macOS: source .venv/bin/activate)
pip install -r requirements.txt
streamlit run app.py
```

The app opens at http://localhost:8501 and starts in **Demo simulator** mode, so every page works
without a car.

## DTC simulation mode (no hardware needed)

The **DTC code(s)** field in the Vehicle section on **Home** drives the app:

* Pick standard OBD-II codes from the searchable dropdown (search by code or description), **or type any code**
  (`P0301`, `u0100`, a made-up `P1234`) and press Enter. Several codes can be typed at once: `P0301, P0420 U0100`.
  Codes outside the generic database are treated as custom/manufacturer-specific (Medium severity).
* **Quick preset** loads ready-made fault scenarios (overheating, charging failure, misfire + catalyst, ...).
* Home (faults, critical status, AI status, services overdue, health score), **Predictive Maintenance**
  (priorities, actions, service schedule, system risk), **Analytics** (fault distribution, severity,
  parameter trends, health score, code knowledge base) and **Reports & History** (new scans, PDFs) all follow the active codes.
* **Live Monitoring**, **DTC Diagnostics** and **AI Analysis** keep their original behaviour (live data / code search).
  Codes added on the DTC Diagnostics page ("Add to detected faults") join the same active list.

How the codes are used: severity and health deduction come from the dataset; each fault's system group is linked to
service items (e.g. misfire → spark plugs, cooling → coolant flush) which are escalated to *Inspect now*; the parameter
simulator distorts sensor signals per fault (cooling → coolant climbs, charging → low voltage, misfire → unstable idle ...);
cross-code rules add AI insights (e.g. over-temperature + fan code → fan failure likely).

## Connect a real car (ELM327)

1. Plug the adapter into the OBD-II port and switch the ignition ON (engine running for live data).
2. Pair it with your laptop (Bluetooth PIN is usually `1234` or `0000`).
3. Find its serial port: **Windows** → Bluetooth settings → *More Bluetooth options → COM Ports* (the
   *Outgoing* port, e.g. `COM5`); **Linux** → `sudo rfcomm bind 0 <MAC>` → `/dev/rfcomm0`.
   The sidebar button **List serial ports** helps too.
4. Sidebar → **Connection** → *ELM327 Bluetooth / USB* → enter the port (or leave blank for auto-detect)
   → **Connect to ELM327**.

The app is **read-only**: it reads PIDs and stored fault codes, it never clears codes or writes to the ECU.

## Pages

| # | Page | What it does |
|---|------|--------------|
| 1 | Home | Vehicle details, connection status, health score (0–100) with Maintenance / Age-Miles / Issues sub-scores, detected faults, critical alerts, one-click **full scan** |
| 2 | Live Monitoring | RPM, speed, coolant temp, load, throttle, battery voltage: tiles, gauges, live graphs, threshold alerts, CSV download |
| 3 | DTC Diagnostics | Search 9,415 codes by prefix (`P`, `P0`, `P03`), exact code (`P0301`) or keyword; description, system, severity, first check, related PID |
| 4 | AI Analysis | Isolation-Forest anomaly detection + rules that classify overheating, charging faults, misfire, throttle/airflow problems; related DTC suggestions |
| 5 | Predictive Maintenance | Prioritised actions (Urgent → Low), service schedule with editable last-service km, system risk index |
| 6 | Analytics | Fault distribution, severity, parameter trends, health-score history, code-library treemap |
| 7 | Reports & History | SQLite scan history, scan details, **PDF report** per scan, CSV export |

## Health score

`overall = 0.4 × Issues + 0.3 × Maintenance + 0.3 × Age/Miles`

* **Issues** = 100 − DTC deductions from the dataset (High 30, Medium 15, Low 5) − AI findings (Critical 12, Warning 5)
* **Maintenance** = 100 − 12 per overdue service − 4 per service due soon
* **Age/Miles** = 100 − age penalty (max 20) − mileage penalty (max 40)

Edit vehicle details on **Home** and service history on **Predictive Maintenance**.

## Demo scenarios

Sidebar → Connection → *Demo simulator* → **Fault scenario**: Healthy, Overheating,
Weak battery / alternator, Misfire at idle, Throttle sensor fault. This affects the live data only (Live Monitoring / AI Analysis);
use the DTC field on Home for the fault-code simulation, then press **Run full scan**.
**Reports & History → Load demo history** adds sample past scans for the analytics charts.

## Project layout

```
app.py                  entry point, sidebar, navigation
pages/                  the 7 dashboard pages
core/sources.py         live-data simulator + ELM327 (python-obd) data sources
core/simulate.py        DTC-driven parameter simulation
core/ai.py              anomaly detection and fault classification
core/dtc.py             DTC database search / enrichment
core/health.py          health score
core/maintenance.py     service schedule and recommendations
core/history.py         SQLite scan history (data/history.db)
core/report.py          PDF reports (ReportLab)
data/generic_obd_codes_enriched_13cols.csv   DTC knowledge base
```

## Notes

* AI results are indicators, not a diagnosis; always confirm with the suggested first checks.
* Never probe airbag (SRS) circuits; the dataset flags these for service-centre inspection.
* Python 3.10+ recommended.
