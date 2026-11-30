# B1 held-out results

The frozen B1 baseline ran once per condition for each of 60 held-out incidents. The experiment contains 180 paired observations across three conditions. All saved provider replies identify the original model, `gpt-6-luna`. The separate access test is excluded.

| Condition | Observations | Readable raw replies | Correct first-choice service | Raw abstentions | Wrong definitive raw answers | Outputs passing validation | Correct definitive answers passing validation |
|---|---:|---:|---:|---:|---:|---:|---:|
| Clean | 60 | 60 | 51 | 2 | 9 | 55 | 45 |
| Missing logs | 60 | 60 | 54 | 4 | 6 | 58 | 48 |
| Stale metrics | 60 | 60 | 3 | 10 | 50 | 58 | 0 |
| All | 180 | 180 | 108 | 16 | 65 | 171 | 93 |

The first-choice service is recorded even when the model abstains. Passing validation means the output met the application's format and citation checks. A definitive answer passes through to the user only if the output also has abstain set to false.

## Validation findings

- Citation was not supplied to the model (9 observations).

The repository's strict scorer declines to compute a score if any output fails validation. The original raw-decision audit supplies the descriptive counts above. All original rows and model replies are included, including rejections. The audit JSON contains a generic legacy development-only note. Its selection field, frozen manifest and run plan identify this batch as held out.

## Reproducing the audit

From the FAULTLINE repository root, use the original manifest and pass the extracted run directory to `python scripts/audit_b1_results.py PATH_TO_RUN`. The bundle includes the plan, inference settings, prompts, responses and row-level audit. The B1 run alone cannot measure the effect of cross-source verification.

## Supporting files

The run directory includes all 180 model replies and the row-level audit. [Download the project handoff ZIP](https://drive.google.com/file/d/1OqDAhNTGWxH_8tqQoDetXOTmQzkpYpgG/view?usp=drivesdk).
