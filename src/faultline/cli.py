"""Data preparation and baseline execution entry point."""
import argparse
import json
from pathlib import Path
from .prepare import prepare
from .telemetry import TelemetryView
from .b1_runner import add_parser, from_args
from . import b3_runner


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    prep = sub.add_parser('prepare')
    prep.add_argument('--raw', type=Path, default=Path('data/raw'))
    prep.add_argument('--output', type=Path, default=Path('data/prepared'))
    prep.add_argument('--manifest', type=Path, default=Path('manifests/cases.json'))
    prep.add_argument('--source-lock', type=Path, default=Path('manifests/source_lock.json'))
    prep.add_argument('--config', type=Path, default=Path('configs/pilot.json'))
    prep.add_argument('--selection', choices=['pilot','development','held_out','all'], default='pilot')
    inspect = sub.add_parser('inspect')
    inspect.add_argument('directory', type=Path)
    inspect.add_argument('--condition', choices=['clean','missing_logs','stale_metrics'], default='clean')
    add_parser(sub)
    add_parser(sub, system='B2')
    b3_runner.add_parser(sub)
    a = parser.parse_args()
    if a.command in ('b1', 'b2', 'paired'):
        try:
            result = b3_runner.from_args(a) if a.command == 'paired' else from_args(a)
        except (ValueError, OSError) as exc:
            parser.exit(2, f'{a.command.upper()} setup failed ({type(exc).__name__}); check settings and input preparation.\n')
        print(json.dumps(result))
        if result['failures']:
            raise SystemExit(1)
        return
    if a.command == 'prepare':
        read = lambda p: json.loads(p.read_text())
        result = prepare(a.raw, a.output, read(a.manifest), read(a.source_lock), read(a.config), a.selection)
        print(json.dumps({'prepared_incidents': len(result)}))
    else:
        view = TelemetryView.open(a.directory, a.condition)
        print(json.dumps({'incident': view.describe(), 'logs': view.query('logs', limit=3)}, indent=2))

if __name__ == '__main__':
    main()
