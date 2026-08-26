# 🏥 Rural Healthcare: Doctor, Ambulance & Medicine Routing Engine

A high-performance, real-time dispatch and routing simulation engine for a decentralized rural healthcare network. This is **not** a static CRUD dashboard — every screen is a window into a live algorithmic pipeline:

```
Emergency Request (Voice / Form / Preset)
   │
   ▼
[1] Priority Queue (Urgency Weights + Anti-Starvation Aging)
   │
   ▼
[2] Hard Constraint Filtering (Specialist / ICU Beds / Medicine Stock / Reachability / SLA)
   │
   ▼
[3] Multi-Factor Hospital Scoring (Travel Time + Wait Queue + Congestion + Capacity)
   │
   ▼
[4] Travel-Time Ambulance Allocation (A* Arrival Ranking, Type Compatibility, Atomic Reservation)
   │
   ▼
[5] A* / Dijkstra Multi-Profile Routing (Fastest / Safest / Shortest over Weighted Graph)
   │
   ▼
[6] Discrete Event Simulation Clock (Ambulance Pickup, Hospital Arrival, Road Events)
   │
   ▼
[7] Dynamic Re-routing Engine (Real-Time Recalculation on Sudden Road Closures)
   │
   ▼
[8] Full Decision Explanation Trail + ER Pre-Alert Broadcast
```

---

## 🌟 Key Features & Technical Highlights

### 1. 🔍 Live Step-by-Step Execution Loader (Visual Proof of Algorithm)
Provides transparent, animated proof of computation on every dispatch:
- `✓ Step 1: Analyzing symptom severity & mapping constraints... (0.3 ms)`
- `✓ Step 2: Filtering hospitals by bed & specialist availability... (0.29 ms)`
- `✓ Step 3: Running A* / Dijkstra routing engine... (0.49 ms, 15 nodes explored)`
- `✓ Step 4: Optimal Hospital & Ambulance Dispatched!`

### 2. 🏥 Multi-Hospital Comparison Card with Constraint Breakdown
- Displays top 3 feasible candidate hospitals ranked with full scoring components.
- Highlights rejected facilities with structured constraint failure codes:
  - `SPECIALIST_UNAVAILABLE`: *Required specialist (cardiology) unavailable*
  - `BEDS_UNAVAILABLE`: *No ICU beds available (Full capacity)*
  - `MEDICINE_OUT_OF_STOCK`: *Required emergency medication depleted*
  - `SLA_BREACH`: *Cannot meet SLA target window*
  - `UNREACHABLE`: *Road closure isolating facility*

### 3. 🎙️ Local AI Emergency Voice Agent (Hands-Free & Empathetic)
- **Voice Recognition**: Web Speech API (`SpeechRecognition`) for speech-to-text.
- **Local Ollama LLM**: Queries `http://localhost:11434/api/generate` with dynamic dispatch prompts.
- **Resilient Fallback**: Built-in dynamic clinical response generator guaranteeing zero voice failures.
- **Voice Synthesis**: Web Speech Synthesis reads the calm dispatcher response out loud.

### 4. 🎯 Interactive 1-Click Demo Scenarios (Judge Showcase)
- **Scenario 1 (Normal Traffic)**: Closer Hospital B rejected (no cardiology). Hospital C selected. Next-best ALS Ambulance A4 dispatched by travel time.
- **Scenario 2 (Heavy Congestion Bypass)**: Injects 2.8x congestion onto main highway; routing engine dynamically routes through the lowest-congestion bypass.
- **Scenario 3 (Road Blocked - Dynamic A* Reroute)**: Closes Road R3 while ambulance is en route; active dispatch is automatically recalculated with updated ETA.
- **Scenario 4 (Anti-Starvation Aging)**: Simulates a 35-minute waiting MEDIUM request overtaking a fresh HIGH request without violating CRITICAL precedence.

### 5. ⚡ Backend Latency Header (`X-Execution-Time-Ms`)
- FastAPI middleware measuring request processing time and attaching the header to every response.
- Top bar displays live latency (e.g. `⚡ 0.85 ms`).

### 6. 🟢 "ER Pre-Alert Transmitted" Status Pill
- Displays: `🟢 ER Pre-Alert Transmitted to <Hospital Name> (Patient Vitals & ETA Shared)`
- Confirms hospital trauma bay readiness before ambulance arrival.

### 7. 📊 Live Queue & Fleet Counter Badge
- Real-time global counter in top bar:
  `📋 Active: [X] | ⏳ Queued: [Y] | 🚑 Dispatched: [Z] | 🛏️ Free Beds: [W]`

---

## 🏗️ Architecture & Project Structure

```
ruralhealth/
├── backend/
│   ├── app/
│   │   ├── algorithms/
│   │   │   ├── routing.py          # Adjacency-list Graph, Dijkstra, A*, Multi-Profiles, GeoJSON
│   │   │   ├── scheduling.py       # PriorityQueue with Anti-Starvation Aging
│   │   │   ├── allocation.py       # Constraint Filtering & Multi-Factor Scoring
│   │   │   └── simulation.py       # Discrete-Event Engine & Dynamic Rerouting
│   │   ├── api/
│   │   │   └── routes.py           # REST APIs, AI Voice Agent, WebSockets
│   │   ├── data/
│   │   │   └── seed.py             # Geographically coherent network & synthetic generator
│   │   ├── models/
│   │   │   └── schemas.py          # Pydantic validation models
│   │   ├── services/
│   │   │   ├── state.py            # Hot in-memory simulation state & WS manager
│   │   │   └── db.py               # SQLite audit history persistence
│   │   └── main.py                 # FastAPI app entrypoint with latency middleware
│   ├── scripts/
│   │   └── benchmark.py            # Standalone Dijkstra vs A* 8,000-node benchmark
│   ├── main_cli.py                 # Standalone Terminal CLI runner
│   └── requirements.txt
└── frontend/
    ├── src/
    │   ├── components/
    │   │   ├── AIEmergencyAgent.jsx # Voice dictation & audio readout
    │   │   ├── EmergencyForm.jsx    # Intake form, step loader, hospital comparison card
    │   │   ├── SimControls.jsx      # Scenario presets, road toggles, clock advance
    │   │   ├── QueuePanel.jsx       # Live priority queue & active dispatches
    │   │   ├── DecisionLog.jsx      # Structured explainability log
    │   │   └── Analytics.jsx        # Response time, SLA, fleet charts
    │   ├── dashboard/
    │   │   └── Dashboard.jsx        # Facilities, beds, road closures, medicine alerts
    │   ├── map/
    │   │   └── MapView.jsx          # Leaflet dark map, node markers, route polylines
    │   ├── services/
    │   │   └── api.js               # REST + WebSocket client with latency tracking
    │   ├── App.jsx                  # Tabbed shell with live badges
    │   └── index.css                # Healthcare design system
    ├── package.json
    └── vite.config.js
```

---

## 🔬 Algorithmic Foundations & Complexity

### 1. Graph Model & Adjacency List
- Stored as `dict[node_id] -> list[Edge]` ensuring $\mathcal{O}(V + E)$ memory instead of $\mathcal{O}(V^2)$ matrix representation, scaling to 50,000+ nodes.
- Dynamic road toggles: `Edge.status` flipped `OPEN <-> CLOSED` in place in $\mathcal{O}(\text{degree})$ without rebuilding the graph.

### 2. Multi-Criteria Route Profiles
- **`fastest`**:
  $$\text{Cost} = \text{base\_time} + \text{base\_time} \cdot (\text{congestion} - 1.0) + \text{risk} \cdot 10$$
- **`safest`**:
  $$\text{Cost} = \text{base\_time} \cdot (\text{congestion}^{1.8}) + \text{risk} \cdot 30$$
- **`shortest`**:
  $$\text{Cost} = \text{distance\_km}$$

### 3. Dijkstra vs A* Search
- **Dijkstra**: Binary-heap relaxation, $\mathcal{O}((V + E) \log V)$, guaranteed optimal shortest path.
- **A\***: Same relaxation with admissible Haversine heuristic $h(u) = \frac{\text{haversine}(u, \text{goal})}{\text{AVG\_SPEED\_KMPH}} \cdot 60$. Admissibility guarantees mathematical optimality while exploring significantly fewer nodes.

### 4. Anti-Starvation Priority Queue
$$\text{Effective Priority} = \text{Urgency Weight} - (\text{Waiting Factor} \cdot \text{Wait Minutes})$$
- `CRITICAL=0, HIGH=100, MEDIUM=200, LOW=300`
- Aging rate ($3.0\text{ pts/min}$) allows a long-waiting `MEDIUM` case to overtake a fresh `HIGH` case after 34 minutes, while strictly preserving `CRITICAL` precedence.

### 5. Multi-Factor Hospital Cost Function
$$\text{Score} = \alpha \cdot \text{Travel Time} + \beta \cdot \text{Wait Time} + \gamma \cdot \text{Congestion Penalty} + \delta \cdot \text{Capacity Penalty}$$

---

## 📈 Scalability Benchmark Results

Run the automated benchmark across 8,000 synthetic nodes and 50 randomized query pairs:
```bash
cd backend
python scripts/benchmark.py 8000 4 50
```

| Metric | Dijkstra Baseline | A* (Haversine Heuristic) | Improvement / Delta |
| :--- | :--- | :--- | :--- |
| **Graph Size (Nodes / Edges)** | 8,000 / 32,000 | 8,000 / 32,000 | — |
| **Evaluated Queries** | 50 randomized pairs | 50 randomized pairs | — |
| **Optimality Verification** | 100% Guaranteed | 100.0% Identical Optimal Cost | Verified Admissible |
| **Avg Explored Nodes** | **3,981.1 nodes** | **2,547.2 nodes** | **36.0% fewer nodes explored** |
| **Avg Execution Latency** | **46.59 ms** | **42.31 ms** | **9.2% faster search** |

---

## 💻 Quick Start & Setup

### Prerequisites
- Python 3.10+
- Node.js 18+

### 1. Start Backend Server
```bash
cd backend
pip install -r requirements.txt
python -m uvicorn app.main:app --reload --port 8000
```
- API Root: `http://localhost:8000`
- Interactive Swagger Docs: `http://localhost:8000/docs`

### 2. Start Frontend UI
```bash
cd frontend
npm install
npm run dev
```
- Web Application: `http://localhost:5173`

### 3. Run Standalone Pure Python Terminal Demo
```bash
cd backend
python main_cli.py
```

---

## 🌐 API Reference

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/network-info` | Summary of nodes, roads, beds, and ambulances |
| `GET` | `/facilities` | Hospital & clinic inventory, beds, and specialists |
| `GET` | `/ambulances` | Fleet state and locations |
| `GET` | `/requests` | Live emergency requests |
| `GET` | `/graph` | Nodes and road graph data |
| `GET` | `/simulation/state` | Full live state snapshot |
| `GET` | `/logs` | In-memory audit trail |
| `GET` | `/decisions/{id}` | Explainability log for a request |
| `POST` | `/requests` | Create emergency intake request |
| `POST` | `/ai-emergency-agent` | AI Voice dispatcher (Ollama + speech synthesis) |
| `POST` | `/route` | Custom route computation (A* / Dijkstra) |
| `POST` | `/roads/{id}/close` | Close road segment (triggers dynamic reroute) |
| `POST` | `/roads/{id}/open` | Reopen road segment |
| `POST` | `/simulation/scenario/{id}` | Launch 1-click interactive demo scenarios |
| `POST` | `/simulation/tick` | Advance simulated time |
| `POST` | `/simulation/reset` | Reset simulation state |
| `WS` | `/simulation/live` | WebSocket live state push updates |
