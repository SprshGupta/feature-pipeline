"""fpipe — a minimal, deterministic feature pipeline PoC (local SQLite simulation).

Simulates the AWS managed-service architecture locally:
  landing.db   -> S3 raw data lake
  warehouse.db -> Athena / Glue-cataloged warehouse (Trino/Postgres in the diagram)
  feature_store.db -> SageMaker Feature Store (offline store)
"""
__version__ = "0.1.0"
