# Sources and reproducibility

## Public dataset

- Dataset: https://huggingface.co/datasets/phamquiluan/RCAEval
- Pinned snapshot: https://huggingface.co/datasets/phamquiluan/RCAEval/tree/afeacb11bcc94dadfd1c8f483ee4377b2b8b614e
- Benchmark code: https://github.com/phamquiluan/RCAEval
- Dataset card license: MIT. Raw telemetry is downloaded from upstream, not included
  in this Git repository. Retain upstream attribution when distributing data.
- Inventory: `manifests/source_lock.json`, 361 files, 922,514,305 bytes.
  Large files use upstream LFS SHA-256; small Git objects use Git blob SHA-1 and size.
- Dataset card describes the Parquet files as conversions of original telemetry.
  This handoff validates the pinned Parquet files; it does not independently
  revalidate the author's conversion against all original CSV/JSON files.

Suggested citation:

Pham, Luan, Hongyu Zhang, Huong Ha, Flora Salim, and Xiuzhen Zhang. 2025.
RCAEval: A Benchmark for Root Cause Analysis of Microservice Systems with Telemetry
Data. Companion Proceedings of the ACM Web Conference 2025, pp. 777–780.

## Supplied project requirements

The implementation follows the supplied `FAULTLINE_Milestone2.pdf` ownership,
three-system comparison, perturbation plan and metric definitions. Context and
TA concerns were supplied in `FAULTLINE_Project_Handoff_Through_Milestone2_Feedback.md`
and the referenced ChatGPT conversation. The formal milestone and course-guideline
PDFs and submission screenshot determine the report scope and deadline.

These original course documents remain in the parent Project directory and are
not automatically included in the future source repository. All teammate-facing
instructions required to use this package are included here.

## What reproducibility means here

- Input content hashes, exact source revision and grouped case manifest are pinned.
- Core runtime dependencies are pinned in `pyproject.toml`; the tested environment
  is recorded in `requirements-lock.txt`. Python 3.10 was used for local verification.
- Perturbations depend on stable incident/row identity and explicit seed/settings.
- Prepared receipts record config/manifest hashes and output file hashes.
- Unit tests use synthetic telemetry and are not benchmark performance results.
- Real-data verification checks raw/prepared equality, repeated perturbations and
  evidence lookup across all incidents. It does not invoke an LLM.
- Model stochasticity, provider changes, prompt versions, caching, retry behavior
  and actual usage must be recorded by the inference runner, which is not implemented.

Git commits separate package setup, data ingestion, experiment design, evidence
integration, scoring, validation and documentation. No remote or GitHub publication
is performed until Jim approves the local handoff.
