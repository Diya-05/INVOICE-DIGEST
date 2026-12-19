"""
Idempotent Database Seeding Module for Invoice Digest
Populates an empty SQLite database on first startup using bundled sample emails,
precomputed FinBERT predictions, and saved benchmark metrics so cloud deployments
render immediately without needing to load large transformer weights on boot.
"""

import os
import pandas as pd
from src.database import (
    DEFAULT_DB_PATH,
    get_db_connection,
    init_database,
    insert_prediction,
    record_model_run,
)
from src.email_import import import_emails_from_csv

PROJECT_ROOT = os.path.dirname(os.path.dirname(__file__))
SAMPLE_EMAILS_CSV = os.path.join(PROJECT_ROOT, "data", "sample_emails.csv")
SEED_PREDICTIONS_CSV = os.path.join(PROJECT_ROOT, "data", "seed_predictions.csv")
BENCHMARK_METRICS_CSV = os.path.join(PROJECT_ROOT, "reports", "model_comparison_metrics.csv")


def ensure_seeded_database(db_path: str = DEFAULT_DB_PATH) -> bool:
    """
    Ensures the SQLite schema exists and seeds sample data only when tables are empty.
    Returns True if any seed data was inserted, False otherwise.
    """
    init_database(db_path)
    seeded = False

    with get_db_connection(db_path) as conn:
        email_count = conn.execute("SELECT COUNT(*) FROM emails;").fetchone()[0]
        model_run_count = conn.execute("SELECT COUNT(*) FROM model_runs;").fetchone()[0]

    if email_count == 0 and os.path.isfile(SAMPLE_EMAILS_CSV):
        import_res = import_emails_from_csv(SAMPLE_EMAILS_CSV, db_path=db_path)
        if import_res.get("success") and import_res.get("imported", 0) > 0:
            seeded = True

            if os.path.isfile(SEED_PREDICTIONS_CSV):
                with get_db_connection(db_path) as conn:
                    rows = conn.execute("SELECT id, source_id FROM emails WHERE source_id IS NOT NULL;").fetchall()
                    source_to_id = {r["source_id"]: r["id"] for r in rows}

                preds_df = pd.read_csv(SEED_PREDICTIONS_CSV)
                for _, row in preds_df.iterrows():
                    email_id = source_to_id.get(str(row.get("source_id", "")).strip())
                    if email_id is not None:
                        insert_prediction(
                            email_id=email_id,
                            model_name=str(row["model_name"]),
                            sentiment=str(row["sentiment"]),
                            positive_score=float(row["positive_score"]),
                            negative_score=float(row["negative_score"]),
                            neutral_score=float(row["neutral_score"]),
                            inference_ms=float(row["inference_ms"]),
                            db_path=db_path,
                        )

    if model_run_count == 0 and os.path.isfile(BENCHMARK_METRICS_CSV):
        metrics_df = pd.read_csv(BENCHMARK_METRICS_CSV)
        for _, row in metrics_df.iterrows():
            record_model_run(
                model_name=str(row["Model"]),
                dataset_name="data/test.csv",
                model_version="v1.0",
                accuracy=float(row["Accuracy"]),
                macro_precision=float(row["Macro Precision"]),
                macro_recall=float(row["Macro Recall"]),
                macro_f1=float(row["Macro F1"]),
                train_time_seconds=None,
                db_path=db_path,
            )
        seeded = True

    return seeded
