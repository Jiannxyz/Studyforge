# StudyForge learning-risk model 1.0.0

StudyForge estimates the risk category of the next recorded assessment from the three most recent scores on the selected topic. This estimate supports study planning. Established grade, access and session rules remain authoritative.

## Data and target

The Open University Learning Analytics Dataset (OULAD) is the Open University 2013–2014 release of anonymized module assessment records. The benchmark uses `assessments.csv` and `studentAssessment.csv` from the UCI archive, licensed CC BY 4.0. Cite Kuzilek, J., Hlosta, M., & Zdrahal, Z. (2015), *Open University Learning Analytics dataset*. [UCI dataset and license](https://doi.org/10.24432/C5KK69) · [Dataset authors’ data description](https://doi.org/10.1038/sdata.2017.171)

We evaluated the official ASSISTments 2009–10 corrected release as an alternative. Its skill tags are closer to app topics, but its outcome is first-attempt correctness with hints counted as incorrect. Turning that binary outcome into an assignment percentage would change the meaning of a single assessment score. OULAD provides observed 0–100 scores without that conversion. [Corrected ASSISTments dataset and attribution](https://sites.google.com/site/assistmentsdata/home/2009-2010-assistment-data/skill-builder-data-2009-2010)

- **Prediction unit and horizon.** One learner and module presentation in training, one learner and topic in StudyForge. The outcome is the next observed score after the available history. The horizon is one assessment rather than a fixed number of calendar days. Separate assessments on the same submission day use the same earlier history.
- **Inputs.** Mean of the most recent three observed scores, latest score, and latest minus earliest score in percentage points. The online adapter orders saved results by assessment day and ID. Training uses only days strictly before the target's submission day and uses assessment ID to break history ties. Unknown grades are omitted and an actual zero remains a score.
- **Labels.** Below 60 is High Risk. Scores from 60 through less than 80 are Moderate Risk. Scores from 80 through 100 are On Track. The labels come from subsequent observed scores.
- **Exclusions.** Exam and banked records, missing or invalid observations, and repeated learner-assessment keys are excluded. Assessment identifiers and learner identifiers are used only to join and split the source records. The artifact and evaluation contain aggregate results and parameters. They contain no individual observations, learner identifiers, demographic attributes, or notes.

There were 173,912 source rows, 172 invalid or incomplete rows, 6,868 exam or banked rows, and no repeated eligible learner-assessment keys. Of 166,872 usable rows, 96,694 had three eligible prior observations. The training, validation and final test sets held 67,772, 14,473 and 14,449 windows, respectively. No learner occurs in multiple partitions.

## Results

Logistic Regression selected by validation macro F1, using class balancing and a StandardScaler fitted on training rows. Validation macro F1 was **0.533** for Logistic Regression, **0.520** for Decision Tree, **0.526** for Random Forest and **0.227** for the majority baseline.

Held-out accuracy was **58.09%**, with macro F1 **0.529** and weighted F1 **0.574**. The majority baseline reached **52.54%** accuracy and macro F1 **0.230**. High-risk precision was **0.399** and recall **0.635**. Moderate risk was the weakest class by F1 (**0.377**). The portable inference implementation matched all 14,449 sklearn test probability vectors within an absolute tolerance of `1e-10`.

[Complete machine-readable evaluation](evaluation.json) · [Model comparison chart](validation-model-comparison.png) · [Held-out confusion matrix](held-out-confusion-matrix.png)

## Limitations and planner behavior

- The benchmark covers UK distance-learning modules from 2013–2014. Local StudyForge topics can have fewer or differently structured assessments and may include AI practice scores. This benchmark does not validate predictions for current StudyForge learners.
- OULAD records submission days and eventual scores. It does not record when grades were published, so training uses earlier submission days as a proxy for when the score could be known. Missing submissions are outside the supervised target. The reported class probabilities are uncalibrated and are unsuitable for high-stakes decisions.
- Deadline urgency, difficulty, completed and missed sessions, and review cadence retain their current meanings in the rules engine. They have no equivalent in the three trained features. The current deterministic priority contributes 85% when an estimate exists. Expected model risk contributes 15%, weighted as 0 for On Track, 0.5 for Moderate Risk, and 1 for High Risk. Fewer than three scores or a missing model leaves the existing priority unchanged and shows the fallback reason.
- The planner separately labels mastery and recommends concept review, retrieval practice or distributed review from the learner's saved evidence. These labels have no role in the trained feature vector. The scheduler uses ranked priority, the actual minute budget and existing sessions. The OULAD module-level accuracy does not establish topic-level predictive accuracy or gains from the recommended activities. See the [learning policy](../srs/ai-learning-addendum.md).
- ML estimates refresh from stored assessment results and distinguish an assessed zero from an unassessed topic. No raw learning records are sent outside the app for offline ML.

## Reproduce the artifact

Download the official UCI ZIP into a temporary folder outside the repository. The expected source archive SHA-256 is in the evaluation JSON. Run this from the repository root in Git Bash using a separate Python 3.14 virtual environment.

```bash
py -3.14 -m venv "$TEMP/studyforge-training"
train_py="$TEMP/studyforge-training/Scripts/python.exe"
"$train_py" -m pip install -r scripts/requirements-ml.txt
PYTHONPATH=src "$train_py" scripts/train_risk_model.py "/path/to/oulad.zip" \
  --artifact src/assets/models/learning-risk-v1.json --report-dir docs/ml
```

The bundled JSON contains the training-fitted scaler and classifier parameters. Its expected SHA-256 is pinned by the production loader. Update the checksum only after model-version review and export parity verification. The desktop runtime uses Python's standard library for inference.

On December 11, 2026, retraining from the official archive reproduced the bundled artifact byte for byte and reproduced the tracked evaluation values. The artifact SHA-256 was `c81e2a7a0c735e983c1a2e94c96ca9a97c46752f848d7f7572296e210c4b5dc7`. All 14,449 held-out probability vectors passed the portable inference parity check during the rerun.
