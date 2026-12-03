# FAULTLINE

**When telemetry is missing or stale, which root-cause diagnoses should an on-call engineer trust?** FAULTLINE tests whether checking a proposed diagnosis against the available evidence can prevent wrong answers, and how many correct answers that check withholds.

Three systems share the same incident start time and initial telemetry summary. **B1** proposes a service from the fixed summary. **B2** can investigate further by querying metrics, logs and request traces. **B3** checks B2's proposed service and either accepts it or abstains. To measure the effect of adding sources at the verification stage, we gave B3 the same candidate and metrics twice, with logs and traces available in only one setting.

## Final results

We evaluated 60 held-out RCAEval Online Boutique incidents across 20 service–fault groups. Each incident appears with clean telemetry, missing logs and stale metrics, for 180 observations per system. Coverage is the fraction of those 180 observations that received a definitive answer. Precision is the fraction of definitive answers that identified the correct service.

| System and reporting basis | Definitive answers | Correct | Wrong | Coverage | Precision |
| --- | ---: | ---: | ---: | ---: | ---: |
| B1, raw readable replies | 164 | 99 | 65 | 91.1% | 60.4% |
| B1, after citation and format checks | 155 | 93 | 62 | 86.1% | 60.0% |
| B2, tool-assisted investigation | 174 | 111 | 63 | 96.7% | 63.8% |
| B3, metrics only (recovery supplement) | 50 | 47 | 3 | 27.8% | 94.0% |
| B3, metrics, logs and traces (recovery supplement) | 51 | 50 | 1 | 28.3% | 98.0% |

**The full-source verifier blocked 62 of B2's 63 wrong answers and withheld 61 of its 111 correct answers.** Compared with metrics alone, it blocked two more wrong answers and withheld three fewer correct ones. Every acceptance relied on metric evidence. The group-level uncertainty intervals for the differences between verifier settings all included zero, so the added value of logs and traces remains uncertain. [Full comparison, uncertainty, cost and latency](docs/held_out_source_analysis.md)

**How failures are counted.** Nine B1 replies cited evidence absent from their inputs. The two B1 rows show the effect of validation. In the original B3 study, two of 360 judge replies reached the output limit, one in each setting on different observations. This left 178 jointly valid pairs. We preserved both failures and repeated both settings for each affected observation (four calls). The B3 rows above use the resulting 180-pair supplement. [B1 audit](docs/b1_held_out_results.md) · [B3 recovery record](docs/b3_completion_recovery_results.md)

## Quick start: reproduce the final comparison

Download the [v2 results bundle](https://drive.google.com/file/d/1sOKIu6SNcZsHxw7hur7G1Ldc0w0r545B/view) and save it in your Downloads folder. It contains the saved evidence packets, original judgments, recovery attempts and transfer manifest. The analysis runs locally from those files without an API key.

From the repository root, set up Python 3.10–3.12:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-lock.txt
python -m pip install --no-build-isolation --no-deps -e .
```

Extract the bundle and replay the analysis (adjust the ZIP path if saved elsewhere):

```bash
python -m zipfile -e ~/Downloads/FAULTLINE_COMPLETED_EXPERIMENTS_v2.zip outputs/handoff/v2
python scripts/analyze_held_out_sources.py --bundle outputs/handoff/v2 --output outputs/analysis/held_out_sources.json
```

The script checks the hashes of 2,609 payload files, replays 360 original and four recovery judgments, and writes the baseline counts, paired comparisons, uncertainty estimates and usage to the output JSON.

## Reading order

1. [Final held-out comparison](docs/held_out_source_analysis.md) — outcomes, reporting denominators and trade-offs.
2. [Eight held-out case reviews](docs/held_out_grounding_notes.md) — inspect cases where additional evidence changed an acceptance or abstention.
3. [Review of 14 correct diagnoses withheld during development](docs/b3_withheld_correct_review.md) — why a correct service label can still lack adequate support, and when a rule blocked supported answers.
4. [Frozen verifier comparison design](docs/b3_source_comparison_plan.md) and [execution record](docs/b3_source_execution.md) — shared candidates, evidence selection, controls and original failures.
5. [B1 held-out results](docs/b1_held_out_results.md), [B2 held-out results](docs/b2_held_out_results.md) and [dataset provenance](docs/provenance.md) — baseline details and the pinned RCAEval source.

## Development history

The first verifier withheld all 30 answers on the ten-incident pilot. A revised rule allowed several local metrics to support a working diagnosis. It accepted seven correct answers, blocked eight wrong answers, withheld fourteen correct answers and preserved one B2 abstention. These development findings motivated the frozen source comparison above. [First paired pilot](docs/b2_b3_luna_paired_pilot_report.md) · [Revised pilot](docs/b3_support_v2_pilot_report.md)

## Prepare data and run the baselines

To rebuild inputs from upstream, use the Python environment above and install `curl`. Downloading all 90 cases transfers about 1 GB. Allow at least 4 GB for the working copy and generated data.

```bash
python scripts/download_data.py
python scripts/validate_data.py
faultline prepare --selection all
python scripts/verify_handoff.py --selection all
```

To prepare only the ten-incident development pilot after downloading the data, use `faultline prepare --selection pilot`. Use an incident ID from `manifests/cases.json` to inspect a prepared view:

```bash
faultline inspect data/prepared/evidence/<incident_id> --condition missing_logs
```

Preview model inputs offline in new output directories:

```bash
faultline b1 --selection pilot --output outputs/b1-preview
faultline b2 --selection pilot --output outputs/b2-preview
```

For live inference, set `OPENAI_API_KEY` in your shell. The project used `gpt-6-luna` with reasoning effort `none` and provider-default temperature. The B1 pilot recipe below makes model requests and records usage. The experiment reports document the B2 tool budgets and B3 cached-input settings. [B1 pilot settings](docs/b1_luna_pilot_report.md) · [B2 implementation](docs/b2_implementation.md) · [B3 execution](docs/b3_source_execution.md)

```bash
bash scripts/run_b1_luna_pilot.sh outputs/b1-luna-pilot-new
```

Run the offline regression suite with `python -m pytest -q`.

## Repository layout

| Path | Contents |
| --- | --- |
| `src/faultline/` | Data preparation, telemetry tools, B1/B2 runners, B3 verification and evaluation |
| `configs/`, `manifests/` | Pinned data source, perturbation settings, grouped splits and evaluation labels |
| `scripts/`, `tests/` | Preparation, execution and analysis commands, plus offline regression tests |
| `examples/` | Examples for inspecting incidents and looking up evidence by ID |
| `docs/` | Experiment plans, pilot history, final results, evidence reviews and validation reports |
| `data/`, `outputs/` | Local raw and prepared telemetry, archived responses and generated analysis; excluded from Git |

## Team contributions

- **Yu-Chun Lo (Jim Lo)** prepared the data pipeline and evaluation setup, ran the held-out B1 baseline, and reviewed and endorsed the AI-assisted assessments of 14 withheld diagnoses.
- **Ta-Chun Tai** implemented the baseline agents and experiment runner, integrated the verifier, and produced the held-out source comparisons and recovery bundle.
- **Siva Srinivas Venigalla** developed the verifier, analyzed the paired outcomes, and reviewed eight held-out cases for evidence support and failure modes.
