#!/usr/bin/env python3
"""
For transparency: Generator for high-utilization task sets that expose DM vs EDF differences [made with CLAUDE].

Generates single-processor task sets with constrained deadlines (D < T).
Constrained deadlines are the key ingredient: with D == T (implicit), DM and EDF
produce nearly identical preemption behaviour. With D < T, DM can fail while EDF
(which is optimal for preemptive uniprocessor scheduling up to U=100%) still succeeds.

Schedulability tests applied per generated set:
  DM  — Tindell's response-time analysis (accounts for jitter)
  EDF — processor demand bound with effective deadline D_i - J_i (accounts for jitter)

Output layout matches generate_batch_results.py expectations:
  <tasksets-root>/<family>/<n>-task/<util>-util/tasksets/<name>.csv

Usage:
    dm_edf_generator.py              [options]

Options:
    --utilization=N, -u N      target utilization in percent        [default: 90]
    --ntask=N, -n N            tasks per set                        [default: 8]
    --nset=N, -s N             number of sets to generate           [default: 30]
    --deadline-ratio=F, -d F   deadline as fraction of period, e.g.
                               0.85 means D = uniform(0.6T, 0.85T) [default: 0.85]
    --jitter, -j               add release jitter (J up to 10% of period)
    --filter, -f               only save sets where DM fails and EDF passes
    --max-hyperperiod=N        reject sets whose hyperperiod exceeds N    [default: 200000]
    --tasksets-root=DIR        root directory for batch-compatible output [default: task-sets]
    --family=NAME              dataset family name                  [default: dm-edf-stress]
    --help, -h                 show this message
"""

import csv
import math
import os
import random
import sys
from math import ceil, floor
from functools import reduce

from docopt import docopt

sys.path.insert(0, os.path.dirname(__file__))
from lib.generator_Emberson import StaffordRandFixedSum, gen_periods

_UTIL_TOLERANCE = 0.03  # accept sets where |actual_U - target_U| <= this


# ---------------------------------------------------------------------------
# Schedulability tests
# ---------------------------------------------------------------------------

def dm_schedulable(wcets, periods, deadlines, jitters):
    """Tindell's response-time analysis under Deadline-Monotonic priority.

    With jitter: R_i = C_i + J_i + sum_{hp(i)} ceil((R_i + J_j) / T_j) * C_j
    Schedulable if R_i <= D_i for all tasks.
    """
    order = sorted(range(len(wcets)), key=lambda i: deadlines[i])
    for rank, i in enumerate(order):
        hp = order[:rank]
        R = wcets[i] + jitters[i]
        while True:
            R_new = wcets[i] + jitters[i] + sum(
                ceil((R + jitters[j]) / periods[j]) * wcets[j] for j in hp
            )
            if R_new > deadlines[i]:
                return False
            if R_new == R:
                break
            R = R_new
        if R > deadlines[i]:
            return False
    return True


def edf_schedulable(wcets, periods, deadlines, jitters):
    """EDF feasibility via processor demand criterion.

    With jitter J_i, the available execution window shrinks to D_i - J_i,
    so the effective deadline used in the DBF is D_eff_i = D_i - J_i.
    Checks dbf(t) <= t at all relevant instants up to the L* bound.
    """
    U = sum(c / p for c, p in zip(wcets, periods))
    if U >= 1.0:
        return False

    eff_deadlines = [d - j for d, j in zip(deadlines, jitters)]
    if any(d <= 0 for d in eff_deadlines):
        return False

    l_star = sum((p - d) * (c / p) for c, p, d in zip(wcets, periods, eff_deadlines)) / (1.0 - U)

    checkpoints = set()
    for p, d in zip(periods, eff_deadlines):
        k = 0
        while True:
            t = k * p + d
            if t > l_star:
                break
            if t > 0:
                checkpoints.add(t)
            k += 1

    for t in sorted(checkpoints):
        dbf = sum(
            max(0, floor((t - d) / p) + 1) * c
            for c, p, d in zip(wcets, periods, eff_deadlines)
        )
        if dbf > t:
            return False
    return True


# ---------------------------------------------------------------------------
# Task set generation
# ---------------------------------------------------------------------------

def _hyperperiod(periods):
    return reduce(lambda a, b: abs(a * b) // math.gcd(a, b), periods)


def generate_taskset(n, utilization, deadline_ratio, use_jitter, max_hyperperiod):
    """Generate one task set using Stafford's fixed-sum method.

    Returns (wcets, bcets, periods, deadlines, jitters) as integer lists.
    Periods drawn log-uniformly from [10, max_p] with granularity 5, where
    max_p is extended beyond 200 when n/utilization > 200 so that WCET=1 tasks
    can contribute small enough utilization to hit the target.
    Deadlines drawn uniformly from [0.6*T, deadline_ratio*T].
    Jitter drawn uniformly from [1, 0.1*T] when use_jitter is True.
    Rejects sets where |actual_U - target_U| > _UTIL_TOLERANCE.
    """
    # Ensure the period range is wide enough: with WCET=1 and max period max_p,
    # each task contributes at least 1/max_p utilization, so we need
    # max_p >= n / utilization for the target to be geometrically achievable.
    step = 5
    max_p = max(200, int(math.ceil(n / utilization / step)) * step)

    while True:
        utils = StaffordRandFixedSum(n, utilization, 1)[0]
        raw_periods = gen_periods(n, 1, 10, max_p, step, "logunif")[0]

        periods = [int(round(p)) for p in raw_periods]

        if _hyperperiod(periods) > max_hyperperiod:
            continue

        # Floor WCET so integer rounding never pushes U above 1
        wcets = [max(1, int(math.floor(u * p))) for u, p in zip(utils, periods)]

        actual_U = sum(c / p for c, p in zip(wcets, periods))
        if actual_U > 1.0:
            continue
        if abs(actual_U - utilization) > _UTIL_TOLERANCE:
            continue

        deadlines = [
            min(p, max(wcets[i], int(round(random.uniform(0.6, deadline_ratio) * p))))
            for i, p in enumerate(periods)
        ]

        if use_jitter:
            jitters = [random.randint(1, max(1, int(0.1 * p))) for p in periods]
            # Ensure jitter leaves a meaningful execution window: J < D
            if any(j >= d for j, d in zip(jitters, deadlines)):
                continue
        else:
            jitters = [0] * n

        bcets = [max(1, int(round(0.7 * c))) for c in wcets]

        return wcets, bcets, periods, deadlines, jitters


def write_taskset_csv(path, wcets, bcets, periods, deadlines, jitters):
    with open(path, 'w', newline='', encoding='UTF8') as f:
        writer = csv.writer(f)
        writer.writerow(['TaskID', 'Jitter', 'BCET', 'WCET', 'Period', 'Deadline', 'PE'])
        order = sorted(range(len(wcets)), key=lambda i: periods[i])
        for rank, i in enumerate(order):
            writer.writerow([rank, jitters[i], bcets[i], wcets[i], periods[i], deadlines[i], 0])


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    args = docopt(__doc__, version='1.0.0')

    utilization = float(args['--utilization']) / 100.0
    n_task = int(args['--ntask'])
    n_set = int(args['--nset'])
    deadline_ratio = float(args['--deadline-ratio'])
    only_filter = args['--filter']
    use_jitter = args['--jitter']
    max_hyperperiod = int(args['--max-hyperperiod'])
    tasksets_root = args['--tasksets-root']
    family = args['--family']

    # <root>/<family>/<n>-task/<util>-util/tasksets/
    util_label = f"{utilization:.2f}-util"
    task_label = f"{n_task}-task"
    tasksets_dir = os.path.join(tasksets_root, family, task_label, util_label, "tasksets")
    os.makedirs(tasksets_dir, exist_ok=True)

    summary_rows = []
    saved = 0
    attempts = 0

    print(f"Generating: U={utilization*100:.0f}%  n={n_task}  jitter={use_jitter}  max_hyperperiod={max_hyperperiod}  filter={only_filter}")
    print(f"Output: {tasksets_dir}/\n")

    while saved < n_set:
        attempts += 1
        if attempts > n_set * 200:
            print(f"Warning: stopped after {attempts} attempts, only {saved} sets saved.")
            break

        wcets, bcets, periods, deadlines, jitters = generate_taskset(
            n_task, utilization, deadline_ratio, use_jitter, max_hyperperiod
        )
        U_actual = sum(c / p for c, p in zip(wcets, periods))

        dm_ok = dm_schedulable(wcets, periods, deadlines, jitters)
        edf_ok = edf_schedulable(wcets, periods, deadlines, jitters)

        if only_filter and not (not dm_ok and edf_ok):
            continue

        fname = f'{family}_{saved}.csv'
        write_taskset_csv(os.path.join(tasksets_dir, fname), wcets, bcets, periods, deadlines, jitters)

        dm_label = 'PASS' if dm_ok else 'FAIL'
        edf_label = 'PASS' if edf_ok else 'FAIL'
        flag = ' <-- DM fails, EDF passes' if (not dm_ok and edf_ok) else ''
        print(f"  {fname}  U={U_actual*100:.1f}%  DM={dm_label}  EDF={edf_label}{flag}")

        summary_rows.append([fname, f'{U_actual*100:.1f}', dm_label, edf_label])
        saved += 1

    # Summary one level up, outside tasksets/ so the batch runner ignores it
    summary_path = os.path.join(tasksets_root, family, task_label, util_label, 'summary.csv')
    with open(summary_path, 'w', newline='', encoding='UTF8') as f:
        writer = csv.writer(f)
        writer.writerow(['File', 'Utilization_%', 'DM', 'EDF'])
        writer.writerows(summary_rows)

    dm_fail_edf_pass = sum(1 for r in summary_rows if r[2] == 'FAIL' and r[3] == 'PASS')
    both_fail        = sum(1 for r in summary_rows if r[2] == 'FAIL' and r[3] == 'FAIL')
    both_pass        = sum(1 for r in summary_rows if r[2] == 'PASS' and r[3] == 'PASS')

    print(f"\nSummary ({saved} sets): both_pass={both_pass}  dm_fail_edf_pass={dm_fail_edf_pass}  both_fail={both_fail}")
    print(f"Summary written to: {summary_path}")


if __name__ == '__main__':
    main()
