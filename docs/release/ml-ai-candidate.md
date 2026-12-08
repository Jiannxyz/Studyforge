# StudyForge 1.0.0 ML and AI candidate

The Windows application was built from the code at `c8da3f82e0b3ca21205d67205360836da8d77836` on `feat/ml-ai-integration`. This candidate includes the trained risk estimator and AI Study Assistant.

## Windows archive

- File `StudyForge-1.0.0-ml-ai-windows.zip`, 64,865,975 bytes
- SHA-256 `28c297ec2c5bfddf5767d0b2375807011098d52bde21fe3e61aeafa9f6567ced`
- Built using Flet 0.86.5 with the model JSON and both SQL files added to the bundle. Archive and checksum checks passed. No raw dataset, credentials or training libraries were present in the archive.
- The executable from the extracted archive opened on the development Windows host with a system-only PATH and no Gemini credentials. A fresh SQLite installation created the AI cache table and passed integrity and foreign-key checks. A separate frozen probe used the same model checksum and runtime inference code to predict two score histories without Python on PATH.

## Verification

- Python 3.12.10 and Python 3.14.7 each passed **328 tests**, including **26 new ML and AI tests**. Overall statement-and-branch coverage was **84.50%** and **84.06%**, respectively. Branch-only coverage was **68.47%** on both. The focused ML, AI, planner and production desktop run passed **47 tests**.
- Ruff lint and formatting, `pip check` on both interpreters, the direct import check and Git whitespace checks passed. Bandit reported zero findings. pip-audit reported zero known vulnerabilities in the 48 runtime/development pins and 17 isolated training pins.
- Training reproduced the model checksum byte for byte. The [model card](../ml/model-card.md) records the dataset, evaluation and export parity. The held-out score measures performance on OULAD, with module-level records as a proxy for app topics.
- Native Flet verification ran at 360 and 1280 logical pixels in light and dark modes. Real StudyForge services recorded assessments, used the trained model, allocated a plan, saved a locally scored quiz through Assessments, invalidated the plan preview, reopened the cached response and signed out. Quiz generation used mocked Gemini transport.
- The existing ST1–ST5 regressions passed. The [API1–API6 integration guide](../architecture/ai-integration.md) and [traceability notes](../testing/ai-learning-traceability.md) describe behavior tested by the suite.

## Pending acceptance

On a clean Windows machine without Python, extract the candidate and follow the [desktop checklist](../architecture/production-frontend-handoff.md#desktop-acceptance). Create a fictional Student and record three assessments for one topic. Confirm that Dashboard, Topics and Planner show **Trained model v1.0.0** for that topic. With a supported model ID and an authorized Gemini credential configured locally, use only fictional content to verify the four tasks, save a practice score, verify that an old plan becomes stale, then reopen a saved response without a network connection.

No provider credential was available for this run, so live Gemini behavior remains pending. The repository contains the scope addendum and traceability notes. The approved course SRS, full RTM and formal course acceptance evidence remain team deliverables.
