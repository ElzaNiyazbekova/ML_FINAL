"""View saved HypeDecoder v6 results locally, without retraining or uploading data."""

import argparse
import hashlib
import os
from pathlib import Path
import sys

os.environ["MLFLOW_DISABLE_TELEMETRY"] = "true"
os.environ["MLFLOW_DISABLE_AGENT_HINT"] = "1"
os.environ["DO_NOT_TRACK"] = "1"

import mlflow
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
STORE = ROOT / ".cache/mlflow"
REPORTS = ROOT / "reports"
URI = f"sqlite:///{STORE / 'tracking.db'}"
PORT = 5001


def experiment(title):
    name = "HypeDecoder - " + title
    exp = mlflow.get_experiment_by_name(name)
    if exp:
        return exp.experiment_id
    return mlflow.create_experiment(name, artifact_location=(STORE / "artifacts" / title[:2]).as_uri())


def record(exp, title, metrics, params):
    """Reopening the viewer does not duplicate an unchanged result."""
    digest = hashlib.sha256(repr((title, sorted(metrics.items()), sorted(params.items()))).encode())
    key = digest.hexdigest()
    runs = mlflow.search_runs(
        experiment_ids=[exp],
        filter_string=f"tags.snapshot = '{key}' and attributes.status = 'FINISHED'",
        max_results=1,
    )
    if len(runs):
        return
    with mlflow.start_run(
        experiment_id=exp, run_name=title, tags={"snapshot": key, "source": "Saved historical CV"}
    ):
        mlflow.log_params(params)
        mlflow.log_metrics({k: float(v) for k, v in metrics.items()})


def import_nlp_results():
    """Review polarity and product verdicts have separate targets and denominators."""
    path = REPORTS / "nlp_evaluation.csv"
    if not path.exists():
        return
    for row in pd.read_csv(path).to_dict("records"):
        name, unit = row.pop("model"), row.pop("unit")
        if unit == "review":
            title, target = "07 NLP review polarity", "is_recommended"
        else:
            title, target = "08 NLP skincare verdict", "Worth it vs Mixed or Overhyped"
        record(experiment(title), name, row, {
            "target": target, "validation": "5 product family folds", "unit": unit,
            "n": sum(row[k] for k in ("tp", "tn", "fp", "fn")),
        })


def import_results():
    import_nlp_results()
    return experiment("08 NLP skincare verdict")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--import-only", action="store_true")
    args = parser.parse_args()
    STORE.mkdir(parents=True, exist_ok=True)
    os.chdir(STORE)
    os.environ["MLFLOW_TRACKING_URI"] = URI
    os.environ["MLFLOW_REGISTRY_URI"] = URI
    mlflow.set_tracking_uri(URI)
    mlflow.set_registry_uri(URI)
    first = import_results()
    if not args.import_only:
        print(
            f"http://127.0.0.1:{PORT}/#/experiments/{first}/runs?workflowType=machine_learning",
            flush=True,
        )
        os.execv(
            sys.executable,
            [
                sys.executable,
                "-m",
                "mlflow",
                "server",
                "--host",
                "127.0.0.1",
                "--port",
                str(PORT),
                "--workers",
                "1",
                "--backend-store-uri",
                URI,
                "--no-serve-artifacts",
                "--default-artifact-root",
                (STORE / "artifacts").as_uri(),
            ],
        )


if __name__ == "__main__":
    main()
