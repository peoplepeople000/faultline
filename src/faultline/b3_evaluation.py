"""Grounding audit against blinded human adjudication, separate from label scoring."""
from collections import Counter

from .contracts import Diagnosis

HUMAN_VERDICTS = {'supported', 'contradicted', 'insufficient', 'invalid'}


def summarize_grounding(b3_results, adjudicated_reviews):
    """Summarize the reviewed subset; never infer semantic support from root labels.

    Each review is the adjudicated judgment of the original B2 candidate on its
    cited packet, matched via b2_run_id. Keep individual review notes separately.
    """
    results = {}
    for result in b3_results:
        key = result['b2_run_id']
        if key in results:
            raise ValueError('Duplicate B3 result for the same B2 run')
        results[key] = result

    counts = Counter()
    verdicts = Counter()
    seen = set()
    for review in adjudicated_reviews:
        key = review['b2_run_id']
        support = review['support_verdict']
        if (key in seen or key not in results or support not in HUMAN_VERDICTS
                or review.get('review_before_ground_truth') is not True):
            raise ValueError('Expected one matched, blinded, adjudicated verdict per reviewed run')
        seen.add(key)
        result = results[key]
        if result['status'] != 'ok':
            counts['verification_errors'] += 1
            continue
        baseline = Diagnosis(**result['b2_diagnosis'])
        final = Diagnosis(**result['diagnosis'])
        if baseline.top_service != final.top_service or (baseline.abstain and not final.abstain):
            raise ValueError('Result violates the gate-only comparison')
        verdicts[(support, result['verdict'])] += 1
        if not final.abstain:
            counts['accepted'] += 1
            counts['false_accepts'] += support != 'supported'
        if not baseline.abstain and support == 'supported':
            counts['supported_b2_answers'] += 1
            counts['false_rejects'] += final.abstain
    return {
        'total_b3_records': len(results), 'reviewed_records': len(seen),
        'reviewed_verification_errors': counts['verification_errors'],
        'reviewed_b3_accepts': counts['accepted'],
        'false_accepts': counts['false_accepts'],
        'reviewed_human_supported_b2_answers': counts['supported_b2_answers'],
        'false_rejects': counts['false_rejects'],
        'false_accepts_per_reviewed_accept': counts['false_accepts'] / counts['accepted'] if counts['accepted'] else None,
        'false_rejects_per_reviewed_supported_b2_answer': (counts['false_rejects'] / counts['supported_b2_answers']
                                                          if counts['supported_b2_answers'] else None),
        'human_vs_b3_verdict': {f'{human} -> {verifier}': count for (human, verifier), count in sorted(verdicts.items())},
    }
