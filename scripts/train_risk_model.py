"""Train and evaluate StudyForge risk models from the official OULAD ZIP."""

import argparse
import csv
import io
import json
import platform
from collections import Counter, defaultdict
from hashlib import sha256
from importlib.metadata import version
from pathlib import Path
from zipfile import ZipFile

import numpy as np
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, confusion_matrix, precision_recall_fscore_support
from sklearn.model_selection import GroupShuffleSplit
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.tree import DecisionTreeClassifier

from ml.contracts import LearningRisk
from ml.features import FEATURES, HISTORY_SIZE, extract_features, observed_category
from ml.predictor import load_model

SEED = 106
LABELS = tuple(LearningRisk)


def _read(archive, name):
    matches = [member for member in archive.namelist() if member.rsplit("/", 1)[-1] == name]
    if len(matches) != 1:
        raise ValueError(f"Expected one {name} in the official OULAD archive.")
    with io.TextIOWrapper(archive.open(matches[0]), encoding="utf-8-sig", newline="") as stream:
        yield from csv.DictReader(stream)


def prepare(path):
    """Build prior-only windows and discard identifiers from model inputs."""
    counts = Counter()
    records = {}
    duplicates = set()
    with ZipFile(path) as archive:
        assessments = {row["id_assessment"]: row for row in _read(archive, "assessments.csv")}
        for row in _read(archive, "studentAssessment.csv"):
            counts["source_rows"] += 1
            assessment = assessments.get(row["id_assessment"])
            if not assessment:
                counts["missing_assessment"] += 1
                continue
            if row["is_banked"] != "0" or assessment["assessment_type"] == "Exam":
                counts["banked_or_exam"] += 1
                continue
            try:
                day, score = int(row["date_submitted"]), float(row["score"])
                if not row["id_student"] or not 0 <= score <= 100:
                    raise ValueError
            except ValueError:
                counts["missing_or_invalid_score_date_learner"] += 1
                continue
            key = row["id_student"], row["id_assessment"]
            if key in records:
                counts["duplicate_learner_assessment"] += 1
                duplicates.add(key)
            records[key] = (day, score, assessment["code_module"], assessment["code_presentation"])

    groups = defaultdict(list)
    for (learner, assessment), (day, score, module, presentation) in records.items():
        if (learner, assessment) not in duplicates:
            groups[learner, module, presentation].append((day, int(assessment), score))
    counts["usable_rows"] = sum(map(len, groups.values()))
    counts["learner_module_presentations"] = len(groups)
    features, targets, learners = [], [], []
    for (learner, _, _), history in groups.items():
        history.sort()
        prior = []
        day_scores = []
        last_day = None
        for day, _, score in history:
            if day != last_day:
                prior.extend(day_scores)
                day_scores.clear()
                last_day = day
            if len(prior) >= HISTORY_SIZE:
                features.append(extract_features(prior))
                targets.append(LABELS.index(observed_category(score)))
                learners.append(learner)
            else:
                counts["targets_without_three_prior_scores"] += 1
            day_scores.append(score)
    return np.asarray(features), np.asarray(targets), np.asarray(learners), dict(counts)


def metrics(actual, predictions):
    """Report aggregate and per-class results on explicit partitions."""
    labels = list(range(len(LABELS)))
    precision, recall, f1, support = precision_recall_fscore_support(
        actual, predictions, labels=labels, zero_division=0
    )
    output = {
        "accuracy": accuracy_score(actual, predictions),
        "confusion_matrix": confusion_matrix(actual, predictions, labels=labels).tolist(),
        "per_class": {
            label: {"precision": p, "recall": r, "f1": f, "support": int(n)}
            for label, p, r, f, n in zip(LABELS, precision, recall, f1, support, strict=True)
        },
    }
    for average in ("macro", "weighted"):
        p, r, f, _ = precision_recall_fscore_support(
            actual, predictions, labels=labels, average=average, zero_division=0
        )
        output[average] = {"precision": p, "recall": r, "f1": f}
    return output


def export_model(estimator, name, evaluation):
    """Export learned parameters without raw records, identifiers, or pickle."""
    payload = {
        "schema": 1,
        "version": "1.0.0",
        "algorithm": name,
        "features": FEATURES,
        "classes": LABELS,
        "evaluation": evaluation,
    }
    if name == "logistic_regression":
        scaler, model = estimator.steps[0][1], estimator.steps[1][1]
        payload.update(
            mean=scaler.mean_.tolist(),
            scale=scaler.scale_.tolist(),
            weights=model.coef_.tolist(),
            bias=model.intercept_.tolist(),
        )
    else:

        def node(tree, index):
            left, right = tree.children_left[index], tree.children_right[index]
            if left == right:
                values = tree.value[index][0]
                return (values / values.sum()).tolist()
            return [
                int(tree.feature[index]),
                float(tree.threshold[index]),
                node(tree, left),
                node(tree, right),
            ]

        trees = estimator.estimators_ if name == "random_forest" else [estimator]
        payload["trees"] = [node(tree.tree_, 0) for tree in trees]
    return (
        json.dumps(payload, ensure_ascii=True, separators=(",", ":"), sort_keys=True) + "\n"
    ).encode()


def _plots(directory, report):
    import matplotlib

    matplotlib.use("Agg")
    from matplotlib import pyplot as plt
    from sklearn.metrics import ConfusionMatrixDisplay

    results = report["validation"]
    names = [name.replace("_", " ").title() for name in results]
    values = [result["macro"]["f1"] for result in results.values()]
    fig, ax = plt.subplots(figsize=(7.1, 3.4), layout="constrained")
    bars = ax.barh(names, values, color="#3d5183")
    ax.bar_label(bars, fmt="%.3f", padding=5)
    ax.set(
        xlim=(0, 1), xlabel="Validation macro F1 (0–1)", title="OULAD learner-held-out validation"
    )
    fig.savefig(directory / "validation-model-comparison.png", dpi=140)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(6.0, 4.1), layout="constrained")
    matrix = np.asarray(report["held_out"]["selected"]["confusion_matrix"])
    ConfusionMatrixDisplay(matrix, display_labels=LABELS).plot(ax=ax, cmap="Blues", colorbar=False)
    ax.set(title="Selected model · OULAD held-out assessment windows", xlabel="Predicted class")
    fig.savefig(directory / "held-out-confusion-matrix.png", dpi=140)
    plt.close(fig)


def main():
    """Evaluate candidates, select on validation macro F1, and verify the JSON export."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path, help="Official OULAD ZIP")
    parser.add_argument("--artifact", required=True, type=Path)
    parser.add_argument("--report-dir", required=True, type=Path)
    args = parser.parse_args()
    x, y, learners, counts = prepare(args.dataset)
    split = GroupShuffleSplit(n_splits=1, train_size=0.70, random_state=SEED)
    train, evaluation = next(split.split(x, y, learners))
    split = GroupShuffleSplit(n_splits=1, train_size=0.5, random_state=SEED + 1)
    validation_test = split.split(x[evaluation], y[evaluation], learners[evaluation])
    valid, test = (evaluation[ix] for ix in next(validation_test))
    partitions = {"train": train, "validation": valid, "test": test}
    if sum(len(set(learners[ix])) for ix in partitions.values()) != len(set(learners)):
        raise RuntimeError("Learner leakage between partitions.")

    candidates = {
        "majority_baseline": DummyClassifier(strategy="most_frequent"),
        "logistic_regression": make_pipeline(
            StandardScaler(), LogisticRegression(C=1.0, class_weight="balanced", max_iter=1000)
        ),
        "decision_tree": DecisionTreeClassifier(
            max_depth=5, min_samples_leaf=200, class_weight="balanced", random_state=SEED
        ),
        "random_forest": RandomForestClassifier(
            n_estimators=48,
            max_depth=5,
            min_samples_leaf=100,
            class_weight="balanced_subsample",
            random_state=SEED,
            n_jobs=1,
        ),
    }
    for estimator in candidates.values():
        estimator.fit(x[train], y[train])
    validation = {
        name: metrics(y[valid], estimator.predict(x[valid]))
        for name, estimator in candidates.items()
    }
    selected = max(
        (name for name in candidates if name != "majority_baseline"),
        key=lambda name: validation[name]["macro"]["f1"],
    )
    estimator = candidates[selected]
    held_out = metrics(y[test], estimator.predict(x[test]))
    raw = export_model(
        estimator,
        selected,
        {
            "windows": len(test),
            "accuracy": held_out["accuracy"],
            "macro_f1": held_out["macro"]["f1"],
        },
    )
    digest = sha256(raw).hexdigest()
    args.artifact.parent.mkdir(parents=True, exist_ok=True)
    args.artifact.write_bytes(raw)
    portable = load_model(args.artifact, digest)
    predictions = np.asarray([portable.probabilities(tuple(row)) for row in x[test]])
    np.testing.assert_allclose(estimator.predict_proba(x[test]), predictions, atol=1e-10, rtol=0)
    report = {
        "dataset": {
            "name": "Open University Learning Analytics Dataset (OULAD)",
            "doi": "10.24432/C5KK69",
            "license": "CC BY 4.0",
            "archive_sha256": sha256(args.dataset.read_bytes()).hexdigest(),
            "preparation": counts,
        },
        "features": FEATURES,
        "class_order": LABELS,
        "seed": SEED,
        "partitions": {
            name: {
                "windows": len(ix),
                "learners": len(set(learners[ix])),
                "class_counts": {
                    label: int((y[ix] == offset).sum()) for offset, label in enumerate(LABELS)
                },
            }
            for name, ix in partitions.items()
        },
        "environment": {
            "python": platform.python_version(),
            **{name: version(name) for name in ("numpy", "scipy", "scikit-learn", "matplotlib")},
        },
        "candidate_configurations": {name: str(model) for name, model in candidates.items()},
        "validation": validation,
        "selected": selected,
        "held_out": {
            "selected": held_out,
            "majority_baseline": metrics(y[test], candidates["majority_baseline"].predict(x[test])),
        },
        "artifact_sha256": digest,
        "portable_verification": {"windows": len(test), "absolute_tolerance": 1e-10},
    }
    args.report_dir.mkdir(parents=True, exist_ok=True)
    (args.report_dir / "evaluation.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8"
    )
    _plots(args.report_dir, report)
    print(f"{selected} selected. Held-out accuracy {held_out['accuracy']:.3f}")
    print(f"Verified {len(test)} offline predictions. Model SHA-256: {digest}")


if __name__ == "__main__":
    main()
