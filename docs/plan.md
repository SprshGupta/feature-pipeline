# Feature Pipeline — Upgraded Design (plan.md)

> Scope: the **"No Code platform"** red box from `image_feature_pipeline.png`.
> This rewrites it as a **static (batch), fully deterministic, open-source** feature pipeline
> that runs end-to-end with **zero agentic/LLM input**, where **adding a new feature from a DB
> is a config change** — not a code change and not a human-in-the-loop decision.

---

## 1. Goals & hard constraints

| # | Constraint | Consequence for the design |
|---|---|---|
| G1 | **Open source only** | No Snowflake/Databricks/Tecton/managed SaaS. Everything self-hostable. |
| G2 | **Deterministic** | Same inputs + same config + same code version ⇒ **byte-identical** feature output. No randomness, no wall-clock leakage, no "latest" dependencies. |
| G3 | **End-to-end runnable, no agentic input** | One command / one scheduled trigger runs the whole DAG. No LLM, no human picking columns mid-run. |
| G4 | **No-code feature addition** | "Include a new feature from DB X, column Y" = edit **one YAML file** + open a PR. The pipeline compiles and materializes it deterministically. |
| G5 | **Static / batch** | Scheduled batch runs (e.g. hourly/daily). Streaming (Kafka) is explicitly **out of v1**, parked for a later online-serving phase. |

**Non-goal (v1):** real-time / online inference with sub-second feature freshness. That is the one thing a static pipeline cannot do; it is a deliberate phase-2 item (see §11).

---

## 2. What changes vs. the diagram

The original red box is streaming-first and tool-soup (`kafka`, `airflow/mlflow`, `Spark`, `feast or other ??`). Upgrades:

| Original box element | Problem for our constraints | Upgrade |
|---|---|---|
| `kafka / streams` as the ingestion spine | Streaming ⇒ non-deterministic ordering/timing; contradicts "static" | **Drop from v1.** Batch extracts into an immutable landing zone. Kafka returns only in phase 2. |
| "No Code platform" + Airflow + Spark + MLflow | Those are code/config tools → it's *low-code*, not no-code | Add a **declarative YAML feature-spec layer** on top. That layer is the actual "no-code" surface; Spark/dbt are the compiled-to engine users don't touch. |
| Airflow | Time-based, task-centric, weak data lineage, easy to make non-idempotent | **Dagster** (asset-based, data-aware, typed configs, built-in lineage, easy backfills). Airflow kept as a fallback option. |
| "data storage · feast or other ??" | Undecided; raw files drift | **Apache Iceberg tables on MinIO** (open-source S3) as the Feature Lake, **Feast** (offline store) as the serving/registry layer on top. |
| validation/cleaning/normalisation (prose) | Not enforced, not reproducible | **Great Expectations / Pandera** validation gates that **fail the run** on violation. |
| "feature types – one hot encoding" done ad hoc | Encoders fit at runtime ⇒ non-deterministic categories | Encoders are **fit-once, versioned artifacts** pinned per run (see §7). |
| No lineage / no data versioning | Can't reproduce a past run | **Iceberg snapshots** (time-travel) + **OpenLineage** emission + config pinned in git. |

---

## 3. Upgraded architecture (open source)

```
           ┌──────────────────────── Deterministic Batch Pipeline (Dagster) ─────────────────────────┐
           │                                                                                          │
 Sources   │   LANDING (immutable)      TRANSFORM (declarative)       FEATURE LAKE        SERVING      │   Consumers
 ───────   │   ───────────────────      ──────────────────────       ───────────         ───────      │   ─────────
 Postgres  │                                                                                          │
 (orders)  ├─►  Extract  ─► Parquet ─►  Validate (GX) ─► dbt/Spark ─► Iceberg tables ─► Feast         ├─► ML training
 order_json│    (connector)  snapshot    schema+quality   SQL models    on MinIO (S3)     offline     │    (batch)
 history   │                 partitioned  gate            (compiled                        store +    │
 CDP       │                 by run_id    (fail-closed)    from YAML)   point-in-time      registry   ├─► Batch inference
           │                                                            correct joins                 │    (offline)
           │   ▲ feature specs (YAML) ────────────────────► compiler ──► dbt models + Feast defs       │
           └───┼──────────────────────────────────────────────────────────────────────────────────────┘
               │
         features/*.yaml   ◄── the ONLY thing a user edits to add a feature (G4)
```

### Component choices (all OSS)

| Layer | Choice | Why (vs. alternatives) |
|---|---|---|
| **Orchestration** | **Dagster** (Apache-2.0) | Software-defined **assets** = deterministic, data-aware DAG; typed run config; native backfills; built-in lineage. Alt: Apache Airflow if team already knows it. |
| **Extraction / ingest** | **dlt** or **Airbyte (OSS)** / Debezium snapshots | Declarative source→landing connectors; incremental cursors are explicit & reproducible. For simple DBs, a plain SQL extract step is fine. |
| **Landing format** | **Apache Parquet**, partitioned by `run_id` / logical date | Columnar, immutable, cheap to re-read; one partition per run = idempotent. |
| **Transform engine** | **dbt-core** (SQL) over **DuckDB** (small/medium) or **Apache Spark** (large) | dbt = declarative, versioned, testable, lineage-aware SQL. DuckDB keeps it single-node + fast + deterministic; Spark when data outgrows one node. |
| **Validation** | **Great Expectations** or **Pandera** | Declarative expectation suites; **fail-closed** gates. Schema + null + range + cardinality checks. |
| **Table format / Lake** | **Apache Iceberg** on **MinIO** | ACID, schema evolution, **snapshot time-travel** (reproduce any past run), hidden partitioning. Delta Lake is an acceptable alt. |
| **Feature store** | **Feast** (offline store = Iceberg/Parquet) | Registry + **point-in-time-correct** joins (no label leakage), feature versioning. Online store deferred to phase 2. |
| **Encoders / stats artifacts** | scikit-learn / custom, **serialized & versioned** per run | One-hot categories, scalers, imputation stats are **fit once**, written to the lake, and **pinned by hash** so later runs reuse them (determinism). |
| **Lineage / catalog** | **OpenLineage** + **Marquez** (or DataHub) | Every asset emits lineage automatically; full reproducibility audit. |
| **Data/version control** | Git (config + code) + Iceberg snapshots (data) + optional **lakeFS** | Reproduce run = (git SHA of config) × (Iceberg snapshot id). |
| **Model lifecycle** | **MLflow** (tracking + registry) | Logs the exact feature-set version, config SHA, and data snapshot each model was trained on. |
| **Packaging/run** | Docker Compose (local) / Kubernetes (prod); `make run` one-liner | Reproducible environment, pinned image digests. |

---

## 4. The "no-code add a feature" workflow (G4) — the core of the design

The declarative surface is a **feature spec YAML**. A user (analyst, not engineer) adds a feature by adding one entry. No Python, no SQL by hand, no agent.

**`features/orders.yaml`** (example)
```yaml
source:
  type: postgres                 # registered connection, read-only
  connection: shop_db
  table: orders
  entity: customer_id            # the join key / entity
  timestamp: created_at          # event-time column (for point-in-time joins)

features:
  - name: order_total_30d
    description: "Sum of order value over trailing 30 days per customer"
    column: amount
    aggregation: sum
    window: 30d
    dtype: float
    fillna: 0

  - name: order_count_lifetime
    column: order_id
    aggregation: count
    window: all
    dtype: int
    fillna: 0

  - name: payment_method                 # <-- NEW feature someone just added
    column: payment_method               #     a new DB column, no code written
    transform: one_hot_encode
    dtype: category
    unknown_value: "__other__"           # deterministic handling of unseen categories
```

**What happens deterministically when this is merged:**
1. **CI validates the spec** against a JSON Schema (valid aggregation, dtype, window, that `payment_method` exists in `orders` and is readable). Fail ⇒ PR blocked. No run touched.
2. On the next scheduled run, the **compiler** (a plain deterministic Python step — no LLM) turns each spec into:
   - a **dbt model** (templated SQL for the aggregation/window), and
   - a **Feast FeatureView** definition.
3. Dagster runs: extract → GX validation gate → compiled dbt models → write Iceberg feature table → Feast `apply` + `materialize`.
4. The new `payment_method` one-hot columns appear in the Feature Lake and Feast registry, available to training/inference — **end to end, no human in the loop after merge.**

> Key point: the YAML is the contract. The compiler is pure and deterministic (template → SQL). "New feature from DB" never requires judgment calls at runtime, so it needs no agent.

---

## 5. Determinism — how each source of nondeterminism is killed (G2)

| Nondeterminism risk | Control |
|---|---|
| "Latest" data read differently each run | Every run is bound to an explicit **logical date / `run_id`**; it reads a **fixed landing snapshot**, never a live table. |
| Streaming/event ordering | **Removed** in v1. Batch extracts with a deterministic sort key. |
| Encoder categories change run-to-run | Encoders **fit once**, stored & hashed; later runs **load the pinned artifact**. Unseen categories ⇒ `__other__`, never re-fit silently. |
| Wall-clock in windows (`30d` from "now") | Windows computed relative to the **run's logical date**, passed in as config — not `now()`. |
| Floating-point / parallelism ordering | Deterministic aggregations; stable sorts; fixed Spark/DuckDB settings; no race-y UDFs. |
| Dependency drift | **Pinned** image digests, locked `requirements`/`uv.lock`, pinned dbt/Feast/engine versions. |
| Label leakage in joins | Feast **point-in-time-correct** joins only. |
| Non-idempotent writes | Iceberg **overwrite-by-partition** keyed on `run_id`; re-running a run produces the same snapshot. |
| Can't reproduce a past result | `(git SHA) × (Iceberg snapshot id) × (config hash)` recorded in MLflow + OpenLineage for every run. |

**Determinism test (CI):** run the pipeline twice on the same frozen input fixture; assert the two output Iceberg snapshots are **byte/row-hash identical**. This guards the whole contract.

---

## 6. End-to-end run (the DAG, no agentic steps)

```
1. extract_sources        # dlt/SQL → Parquet landing, partitioned by run_id        [idempotent]
2. validate_landing       # Great Expectations gate — FAIL-CLOSED on bad schema/quality
3. compile_specs          # features/*.yaml → dbt models + Feast defs (pure template)
4. build_features         # dbt run on DuckDB/Spark → feature tables
5. fit_or_load_encoders   # one-hot/scalers: load pinned artifact or fit-once-and-pin
6. validate_features      # GX gate on the feature tables (ranges, nulls, cardinality)
7. write_feature_lake     # Iceberg tables on MinIO (snapshot = run_id)
8. feast_apply_materialize# register + materialize to offline store
9. emit_lineage           # OpenLineage → Marquez; log run to MLflow
10. (optional) train/batch_infer  # consume feast offline store
```

One trigger (`dagster job execute` / scheduled sensor) runs 1→10. No branch requires human or model judgment.

---

## 7. Suggested repo layout

```
feature_pipeline/
├─ features/                 # ◄── no-code surface: YAML feature specs (G4)
│  ├─ orders.yaml
│  ├─ history.yaml
│  └─ cdp.yaml
├─ compiler/                 # pure, deterministic YAML → dbt/Feast generator (unit-tested)
├─ dbt/                      # generated + hand-written SQL models, dbt tests
├─ dagster/                  # assets, jobs, schedules, run config
├─ expectations/             # Great Expectations / Pandera suites
├─ feast/                    # feature_store.yaml, registry
├─ connections/              # registered read-only DB connections (secrets via env/Vault)
├─ artifacts/                # versioned encoders/scalers (content-hashed)
├─ tests/                    # determinism test, golden fixtures
├─ docker-compose.yml        # MinIO, Marquez, (Postgres), Dagster, dbt
└─ Makefile                  # `make run`, `make test-determinism`
```

---

## 8. Reproducibility & data versioning

- **Code/config:** git. A run records its exact commit SHA + `features/` hash.
- **Data:** Apache Iceberg snapshots give time-travel — read features *as of* any past run. Optional **lakeFS** for git-like branching of the whole lake.
- **Models:** MLflow logs feature-set version + data snapshot id + config hash, so any model is traceable to the exact bytes it was trained on.

---

## 9. Phasing / roadmap

| Phase | Delivers | New components |
|---|---|---|
| **P1 — Static core (this plan)** | Deterministic batch pipeline, YAML-driven features, Feature Lake, offline Feast, batch train/infer | Dagster, dbt+DuckDB, GX, Iceberg+MinIO, Feast(offline), OpenLineage, MLflow |
| **P2 — Scale** | Swap DuckDB→Spark when data outgrows one node; no logic change | Apache Spark |
| **P3 — Online serving** (only if real-time needed) | Low-latency feature serving; reintroduce the diagram's Kafka path | Feast **online store** (Redis), Kafka + Debezium CDC, streaming ingestion |

---

## 10. Open questions to close before build

1. **Data volume & SLA** — decides DuckDB vs. Spark from day one, and run cadence (hourly/daily).
2. **Entities & keys** — confirm the canonical entity (`customer_id`?) and event-time columns across orders/history/CDP.
3. **Feast store backend** — Parquet-on-MinIO vs. Iceberg offline store connector.
4. **Secrets/connections** — Vault vs. env; read-only DB roles for extraction.
5. **Who owns `features/*.yaml`** — governance/review for the no-code PRs.
6. **"1 month training" note from the diagram** — is that retraining cadence or training-window size? Affects window defaults.

---

### One-line summary
Keep the red box's intent, but make the **YAML feature spec** the no-code surface, compile it deterministically into **dbt + Feast** jobs orchestrated by **Dagster**, land everything in **Iceberg/MinIO**, gate with **Great Expectations**, drop Kafka until phase 2, and pin every input so the same run always yields the same bytes — no agent, ever.
