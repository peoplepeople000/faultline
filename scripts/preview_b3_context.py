"""Compile all selected context-ablation inputs without importing a model client."""
import argparse
import json
from pathlib import Path

from faultline.b3_context_preview import CONTEXT_VERSION, preview_cached_context
from faultline.common import sha256_file, write_json
from faultline.experiment import run_plan


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--b2-run', type=Path, required=True)
    parser.add_argument('--prepared', type=Path, required=True)
    parser.add_argument('--manifest', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error('Output must be a new directory; existing results are never overwritten.')
    config = json.loads((args.b2_run / 'config.json').read_text())
    manifest = json.loads(args.manifest.read_text())
    plan = run_plan(manifest, config, 'pilot')
    # Preflight the complete selection before writing a ready preview package.
    previews = [preview_cached_context(run_dir=args.b2_run, run_id=run['run_id'],
                                       prepared=args.prepared, manifest=manifest)
                for run in plan['runs']]
    args.output.mkdir(parents=True)
    for preview in previews:
        write_json(args.output / (preview['b2_run_id'] + '.json'), preview)
    summary = {'kind': 'input_preview_only', 'context_version': CONTEXT_VERSION,
               'model_requests': 0, 'performance_results': False, 'records': len(previews),
               'ready_within_input_budget': sum(p['ready_within_input_budget'] for p in previews),
               'added_observation_counts': [len(p['selected_context']) for p in previews],
               'max_input_bytes': max((p['input_bytes'] for p in previews), default=0),
               'module_sha256': sha256_file(Path(__file__).resolve().parents[1] /
                                           'src/faultline/b3_context_preview.py'),
               'note': 'No model judgments or answers. V1 policy prompt unchanged; footprint expanded. '
                       'Live integration, full provenance freezing and paired inference are separate work.'}
    write_json(args.output / 'summary.json', summary)
    print(json.dumps(summary, indent=2))


if __name__ == '__main__':
    main()
