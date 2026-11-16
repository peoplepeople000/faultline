"""Controlled offline perturbations. Audit metadata must never be sent to an agent."""
from dataclasses import replace
import math
import numpy as np
from .common import digest
from .data import NormalizedCase

CONDITIONS = ('clean', 'missing_logs', 'stale_metrics')


def perturb(case: NormalizedCase, condition: str, *, seed: int = 20261115,
            missing_fraction: float = 0.25, target_service: str | None = None):
    if condition not in CONDITIONS:
        raise ValueError('Unknown condition')
    if not math.isfinite(missing_fraction) or not 0 <= missing_fraction <= 1:
        raise ValueError('missing_fraction must be in [0,1]')
    audit = {'incident_id': case.incident_id, 'condition': condition, 'seed': seed,
             'changed': False, 'scope': 'offline_only'}
    if condition == 'clean':
        return case, audit
    if condition == 'missing_logs':
        eligible = case.logs.loc[case.logs.timestamp_us >= case.incident_time_us, '_row'].tolist()
        # Hash-ranked sampling has no dependence on dataframe order or Python hash seed.
        ranked = sorted(eligible, key=lambda row: digest(f'{seed}:{case.incident_id}:log:{row}'))
        selected = ranked[:math.floor(len(eligible) * missing_fraction)]
        logs = case.logs.loc[~case.logs._row.isin(selected)].copy().reset_index(drop=True)
        audit.update({'eligible_rows': len(eligible), 'removed_rows': len(selected),
                      'requested_fraction': missing_fraction,
                      'actual_fraction': len(selected)/len(eligible) if eligible else 0,
                      'selection_sha256': digest(','.join(map(str, sorted(selected)))),
                      'changed': bool(selected)})
        return replace(case, logs=logs), audit
    if not target_service:
        raise ValueError('Stale metrics requires an offline target_service')
    metrics = case.metrics.copy()
    columns = sorted(c for c in metrics if c.startswith(target_service + '_'))
    if not columns:
        raise ValueError('No metric columns for selected target service')
    frozen, skipped, changed = [], [], 0
    pre = metrics.timestamp_us < case.incident_time_us
    post = ~pre
    for col in columns:
        previous = metrics.loc[pre & metrics[col].notna(), ['timestamp_us', col]]
        if previous.empty:
            skipped.append(col)
            continue
        last = previous.iloc[-1]
        mask = post & metrics[col].notna()
        n_changed = int((metrics.loc[mask, col] != last[col]).sum())
        metrics.loc[mask, col] = float(last[col])
        changed += n_changed
        frozen.append({'column': col, 'source_timestamp_us': int(last.timestamp_us),
                       'frozen_value': float(last[col]), 'eligible_cells': int(mask.sum()),
                       'changed_cells': n_changed})
    audit.update({'target_service': target_service, 'target_policy': 'offline_root_cause_service',
                  'frozen_columns': frozen, 'skipped_no_pre_fault_value': skipped,
                  'changed_cells': changed, 'changed': changed > 0,
                  'timestamp_policy': 'retain_observation_timestamps; simulate silent cached values'})
    return replace(case, metrics=metrics), audit
