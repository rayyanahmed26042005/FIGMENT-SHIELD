# FIGMENT — Production-Style UPI Fraud Detection Middleware

FIGMENT is a high-performance, multi-agent fraud detection backend designed for real-time UPI transaction evaluation. It combines **trained ML models**, **graph-based network analysis**, and **deterministic rules** into a single weighted risk score.

## Architecture

1. **4 Parallel Agents** (run via `asyncio.gather`):
   - **Pattern Agent**: TF-IDF + Logistic Regression scam message classifier
   - **Behavior Agent**: Isolation Forest anomaly detection on 20+ features
   - **Network Agent**: Neo4j/NetworkX graph-based merchant cluster risk
   - **Biometric Agent**: Random Forest keystroke & touch dynamics classifier
2. **Risk Fusion Engine**:
   - `Risk = 0.30*Pattern + 0.35*Behavior + 0.25*Network + 0.10*Biometric + RuleBonus`
   - Weights configurable via `weights.json` (hot-reloadable)
3. **Threshold Engine**: `ALLOW (0–34)` / `CHALLENGE (35–69)` / `BLOCK (70–100)`
4. **Explainability Engine**: Per-agent human-readable reasons in every response
5. **Zero-Dependency Mode**: In-memory fallbacks for MongoDB, Redis, Neo4j

---

## Quick Start

### 1. Install Dependencies
```bash
pip install -r requirements.txt
```

### 2. Train ML Models
```bash
python training/train_pattern.py
python training/train_behavior.py
python training/train_biometric.py
```

### 3. Bootstrap Databases (Optional — seeds in-memory stores)
```bash
python training/bootstrap_database.py
```

### 4. Evaluate Models
```bash
python training/evaluate_models.py
```

### 5. Run the Backend
```bash
uvicorn app.main:app --reload --port 8000
```

### 6. Load Testing
```bash
python load_test.py --batch-sizes 100 1000 --concurrency 50
```

---

## API Endpoints

### Core Analysis
| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/api/v1/analyze` | Main UPI fraud detection |
| `GET` | `/api/v1/transaction/{id}` | Fetch past decision log |

### Simulation & Info
| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/api/v1/simulate?count=10` | Run traffic simulation (7 scenarios) |
| `GET` | `/api/v1/user/{user_id}` | User behavioral profile |
| `GET` | `/api/v1/network/{merchant_id}` | Merchant graph connections |

### Model Registry & Operations
| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/api/v1/models/reload` | Hot-reload ML models without restart |
| `GET` | `/api/v1/models/status` | In-memory model cache status |
| `GET` | `/api/v1/model-metadata` | Full model metadata & metrics |
| `POST` | `/api/v1/bootstrap` | Load CSVs into databases |
| `POST` | `/api/v1/evaluate` | Run evaluation suite |

### System
| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/health` | Database connectivity status |
| `GET` | `/metrics` | Throughput, latency, decisions, model versions |

---

## Model Training Results

| Agent | Algorithm | Accuracy | F1 | ROC AUC |
|-------|-----------|----------|-----|---------|
| Pattern | TF-IDF + Logistic Regression | 1.0000 | 1.0000 | 1.0000 |
| Behavior | Isolation Forest + OneHot + StandardScaler | 0.9900 | 0.9667 | 0.9994 |
| Biometric | StandardScaler + Random Forest | 1.0000 | 1.0000 | 1.0000 |

---

## Project Structure

```
FIGMENT/
├── app/
│   ├── main.py                  # FastAPI entry point
│   ├── config.py                # Environment settings
│   ├── dependencies.py          # DI helpers
│   ├── middleware.py             # Trace ID logging
│   ├── api/                     # REST endpoints
│   ├── agents/                  # Pattern, Behavior, Network, Biometric
│   ├── fusion/                  # Risk engine, threshold, explainability
│   ├── models/                  # Trained .joblib files & registry
│   ├── feature_engineering/     # Feature extraction pipelines
│   ├── database/                # MongoDB, Redis, Neo4j + fallbacks
│   ├── services/                # Transaction, User, Simulation
│   ├── schemas/                 # Pydantic data models
│   └── utils/                   # Logger, timers, constants, hashing
├── training/
│   ├── train_pattern.py         # TF-IDF + LogReg training
│   ├── train_behavior.py        # Isolation Forest training
│   ├── train_biometric.py       # Random Forest training
│   ├── bootstrap_database.py    # CSV → MongoDB/Redis/Neo4j loader
│   ├── evaluate_models.py       # Full evaluation suite
│   └── utils.py                 # Shared training utilities
├── datasets/                    # CSV datasets
├── weights.json                 # Hot-reloadable agent weights
├── load_test.py                 # Async load testing framework
├── evaluation_report.json       # Latest model metrics
├── requirements.txt
├── docker-compose.yml
└── Dockerfile
```

---

## Docker (Production)
```bash
docker compose up --build
```

---

## Interactive Docs
- **Swagger UI**: http://localhost:8000/docs
- **ReDoc**: http://localhost:8000/redoc
