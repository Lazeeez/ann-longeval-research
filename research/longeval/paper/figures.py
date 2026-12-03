"""Publication-grade paper figures from verified analysis outputs (aggregate numbers only).

Usage:
    python research/longeval/paper/figures.py BUILD_DIR OUTPUT_DIR

Inputs:
    BUILD_DIR/longeval-heldout-analysis-01/report.json
    BUILD_DIR/longeval-heldout-exploratory-01/cohort-ratios.json
    BUILD_DIR/longeval-development-order-01/report.json
    BUILD_DIR/longeval-heldout-extension-analysis-01/report.json
    plus committed JSONs in research/longeval/:
      insertion-pilot-*.json, insertion-order-full.json, insertion-strata.json

Writes vector PDFs (300-dpi PNG previews alongside) sized cleanly for both Springer LNCS
(single-column 4.8 in) and ACM SIGIR acmart (two-column figure* 7.0 in).
"""
from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

# Okabe-Ito / CVD-safe high-contrast academic palette
COLOR = {'epzero': '#1f6ec4', 'faiss_hnsw': '#d95f24', 'faiss_ivf': '#139368'}
MARKER = {'epzero': 'o', 'faiss_hnsw': 's', 'faiss_ivf': '^'}
INK, MUTED, GRID = '#111111', '#4f4e4b', '#e2e2de'
NAME = {'epzero': 'Epzero HNSW', 'faiss_hnsw': 'FAISS HNSW', 'faiss_ivf': 'IVF (frozen)'}

plt.rcParams.update({
    'font.family': 'serif',
    'font.size': 8.5,
    'axes.titlesize': 9,
    'axes.labelsize': 8.5,
    'xtick.labelsize': 8,
    'ytick.labelsize': 8,
    'legend.fontsize': 8,
    'axes.edgecolor': MUTED,
    'axes.labelcolor': INK,
    'xtick.color': INK,
    'ytick.color': INK,
    'axes.linewidth': 0.7,
    'lines.linewidth': 1.5,
    'pdf.fonttype': 42,
    'ps.fonttype': 42,
})


def style(ax, grid_axis='y'):
    ax.grid(axis=grid_axis, color=GRID, linewidth=0.6, zorder=0)
    ax.set_axisbelow(True)
    for side in ('top', 'right'):
        ax.spines[side].set_visible(False)
    ax.tick_params(length=3, width=0.6)


def gap_recall(build: Path, out: Path):
    """Fig. 1: Effectiveness gap (calibrated) and test neighbour recall across s1..s3."""
    r = json.loads((build / 'longeval-heldout-analysis-01/report.json').read_text(encoding='utf-8'))
    block = r['secondary']['gpt-oss-120b']
    recall = defaultdict(list)
    for key, value in r['ann'].items():
        backend, mode, seed, step, regime = key.split()
        recall[(backend, mode, regime, int(step))].append(value['mean'])

    fig, (a, b) = plt.subplots(1, 2, figsize=(6.2, 2.55), constrained_layout=True)
    arms = (
        ('epzero', 'epzero_hnsw', 'incremental', 'matched_recall', -0.07),
        ('faiss_hnsw', 'faiss_hnsw', 'incremental', 'matched_recall', 0.0),
        ('faiss_ivf', 'ivf_frozen', 'frozen_incremental', 'current_calibration', 0.07),
    )
    steps = [1, 2, 3]
    for backend, name, mode, regime, dx in arms:
        gaps = [block[name]['gap_by_snapshot'][str(s)] for s in steps]
        y = [g['mean_difference'] for g in gaps]
        err = [[g['mean_difference'] - g['percentile_interval'][0] for g in gaps],
               [g['percentile_interval'][1] - g['mean_difference'] for g in gaps]]
        xs = [s + dx for s in steps]
        a.errorbar(xs, y, yerr=err, color=COLOR[backend], marker=MARKER[backend], markersize=4.5,
                   capsize=2.2, capthick=0.8, elinewidth=0.95, zorder=3)
        ys = [sum(recall[(backend, mode, regime, s)]) / 3 for s in steps]
        b.plot(steps, ys, color=COLOR[backend], marker=MARKER[backend], markersize=4.5, zorder=3)

    # Uncalibrated fixed ef=200 FAISS curve for direct comparison with Epzero (which stayed at ef=200)
    ys_f200 = [sum(recall[('faiss_hnsw', 'incremental', 'frozen', s)]) / 3 for s in steps]
    b.plot(steps, ys_f200, color=COLOR['faiss_hnsw'], marker=MARKER['faiss_hnsw'], markersize=4.5,
           linestyle='--', markerfacecolor='white', markeredgewidth=1.1, zorder=3)

    # Equivalence margin (-0.01) and zero line in (a); 0.95 calibration target in (b)
    a.axhline(0, color=MUTED, linewidth=0.75, zorder=1)
    a.axhline(-0.01, color='#8b8a85', linewidth=0.8, linestyle=':', zorder=1)
    a.text(0.77, -0.0104, 'margin (−0.01)', fontsize=7, color=MUTED, va='top', ha='left')
    a.set_ylim(-0.0195, 0.0022)
    a.set_ylabel('ANN − exact nDCG@10')
    a.set_title('(a) Effectiveness gap (calibrated)', loc='left', pad=5)

    b.axhline(0.95, color='#8b8a85', linewidth=0.8, linestyle=':', zorder=1)
    b.text(0.77, 0.9506, 'target (0.95)', fontsize=7, color=MUTED, va='bottom', ha='left')
    b.set_ylabel('Neighbour recall@100')
    b.set_ylim(0.928, 0.969)
    b.set_title('(b) Test-query neighbour recall', loc='left', pad=5)

    for ax in (a, b):
        style(ax, 'y')
        ax.set_xticks(steps, ['s1 (0.87M)', 's2 (1.32M)', 's3 (1.66M)'])
        ax.set_xlim(0.72, 3.28)

    handles = [
        Line2D([0], [0], color=COLOR['epzero'], marker=MARKER['epzero'], markersize=4.5, label='Epzero HNSW (ef 200)'),
        Line2D([0], [0], color=COLOR['faiss_hnsw'], marker=MARKER['faiss_hnsw'], markersize=4.5, label='FAISS HNSW (cal.)'),
        Line2D([0], [0], color=COLOR['faiss_hnsw'], marker=MARKER['faiss_hnsw'], markersize=4.5,
               linestyle='--', markerfacecolor='white', label='FAISS HNSW (ef 200)'),
        Line2D([0], [0], color=COLOR['faiss_ivf'], marker=MARKER['faiss_ivf'], markersize=4.5, label='IVF frozen (cal.)'),
    ]
    fig.legend(handles=handles, loc='outside upper center', ncol=2, frameon=False,
               columnspacing=1.4, handlelength=2.2, borderaxespad=0.2)

    for ext in ('pdf', 'png'):
        fig.savefig(out / f'fig-gap-recall.{ext}', dpi=300, bbox_inches='tight')
    plt.close(fig)


def cohort(build: Path, out: Path):
    """Optional supplementary figure (kept compatible with existing scripts)."""
    held = json.loads((build / 'longeval-heldout-exploratory-01/cohort-ratios.json').read_text(encoding='utf-8'))['rows']
    dev = json.loads((build / 'longeval-development-order-01/report.json').read_text(encoding='utf-8'))['cohort_misses']
    fig, (a, b) = plt.subplots(1, 2, figsize=(6.2, 2.2), constrained_layout=True, gridspec_kw={'width_ratios': [1.15, 1]})
    rows = (
        ('epzero/incremental/frozen', 'epzero', 'Epzero HNSW'),
        ('faiss_hnsw/incremental/frozen', 'faiss_hnsw', 'FAISS HNSW'),
        ('faiss_ivf/frozen_incremental/current_calibration', 'faiss_ivf', 'IVF, frozen'),
        ('faiss_ivf/refreshed_rebuild/current_calibration', 'faiss_ivf', 'IVF, refreshed'),
    )
    for i, (arm, backend, text) in enumerate(rows):
        r = next(x for x in held if x['arm'] == arm and x['snapshot'] == 3)
        lo, hi = r['interval_95']
        a.errorbar(r['ratio'], i, xerr=[[r['ratio'] - lo], [hi - r['ratio']]], color=COLOR[backend],
                   marker=MARKER[backend], markersize=4.5, elinewidth=0.95, capsize=2.2,
                   markerfacecolor='white' if 'refreshed' in text else COLOR[backend])
    a.set_yticks(range(len(rows)), [t for _, _, t in rows])
    a.invert_yaxis()
    a.axvline(1, color=MUTED, linewidth=0.75, linestyle='--')
    a.set_xlim(0.9, 1.9)
    a.set_xlabel('Miss ratio, later vs snapshot-1 documents')
    a.set_title('(a) Held-out, snapshot 3', loc='left', pad=5)

    def ratio(arm, step):
        cells = {(x['inserted_at'], x['exact_rank_band']): (x['exact_neighbours'], x['missed'])
                 for x in dev if x['arm'] == arm and x['snapshot'] == step}
        bands = ('1-10', '11-50', '51-100')
        obs = sum(cells[(c, band)][1] for c in (2, 3) for band in bands if (c, band) in cells)
        exp = sum(cells[(c, band)][0] * cells[(1, band)][1] / cells[(1, band)][0]
                  for c in (2, 3) for band in bands if (c, band) in cells)
        return obs / exp

    labels = []
    for y, (backend, step) in enumerate((('epzero', 2), ('epzero', 3), ('faiss_hnsw', 2), ('faiss_hnsw', 3))):
        appended, shuffled = ratio(f'{backend}/incremental/frozen', step), ratio(f'{backend}/shuffled/frozen', step)
        b.plot([shuffled, appended], [y, y], color=COLOR[backend], linewidth=1.2)
        b.plot(appended, y, marker=MARKER[backend], color=COLOR[backend], markersize=4.5)
        b.plot(shuffled, y, marker=MARKER[backend], color=COLOR[backend], markersize=4.5, markerfacecolor='white')
        labels.append((y, f"{NAME[backend].split()[0]}, s{step}"))
    b.set_yticks([y for y, _ in labels], [t for _, t in labels])
    b.invert_yaxis()
    b.axvline(1, color=MUTED, linewidth=0.75, linestyle='--')
    b.set_xlim(0.9, 1.9)
    b.set_xlabel('Miss ratio, development')
    b.set_title('(b) Insertion order', loc='left', pad=5)
    for ax in (a, b):
        style(ax, 'x')
    for ext in ('pdf', 'png'):
        fig.savefig(out / f'fig-cohort.{ext}', dpi=300, bbox_inches='tight')
    plt.close(fig)


def recall_gap(build: Path, out: Path):
    """Fig. 2: Effectiveness gap against neighbour recall across ef=100..3200."""
    r = json.loads((build / 'longeval-heldout-extension-analysis-01/report.json').read_text(encoding='utf-8'))
    ramp = {1: '#7ab0ee', 2: '#2570c7', 3: '#0b356b'}
    markers = {1: '^', 2: 's', 3: 'o'}
    fig, axes = plt.subplots(1, 2, figsize=(6.2, 2.55), constrained_layout=True, sharey=True)

    # Clean per-point offsets so ef labels never touch lines or each other
    ef_offsets = {
        'epzero': {100: (6, -2), 200: (6, -9), 400: (6, -10), 800: (-18, 8)},
        'faiss_hnsw': {100: (5, -10), 200: (5, -11), 400: (6, -11), 800: (-18, 8)},
    }
    for ax, backend in zip(axes, ('epzero', 'faiss_hnsw')):
        for step in (1, 2, 3):
            pts = sorted((c['recall_mean'], c['mean_difference'], c['ef']) for c in r['curve']
                         if c['backend'] == backend and c['mode'] == 'incremental' and c['snapshot'] == step)
            ax.plot([x for x, _, _ in pts], [y for _, y, _ in pts], color=ramp[step],
                    marker=markers[step], markersize=3.8, linewidth=1.4, zorder=2 + step)
            if step == 3:
                for x, y, ef in pts:
                    if ef in ef_offsets[backend]:
                        dx, dy = ef_offsets[backend][ef]
                        ax.annotate(f'ef {ef}', (x, y), xytext=(dx, dy), textcoords='offset points',
                                    fontsize=6.8, color=MUTED, ha='left' if dx >= 0 else 'center')
        ax.axhline(0, color=MUTED, linewidth=0.75, zorder=1)
        ax.axvline(0.98, color='#8b8a85', linewidth=0.75, linestyle=':', zorder=1)
        ax.text(0.978, -0.0228, '98%', fontsize=6.8, color=MUTED, ha='right', va='bottom')
        ax.set_xlim(0.875, 1.002)
        ax.set_ylim(-0.0242, 0.0018)
        ax.set_xlabel('Neighbour recall@100')
        ax.set_title(f"({'ab'[backend != 'epzero']}) {NAME[backend]} (incremental)", loc='left', pad=5)
        style(ax, 'y')

    axes[0].set_ylabel('ANN − exact nDCG@10')
    handles = [
        Line2D([0], [0], color=ramp[1], marker=markers[1], markersize=4, label='Snapshot 1 (0.87M)'),
        Line2D([0], [0], color=ramp[2], marker=markers[2], markersize=4, label='Snapshot 2 (1.32M)'),
        Line2D([0], [0], color=ramp[3], marker=markers[3], markersize=4, label='Snapshot 3 (1.66M)'),
    ]
    fig.legend(handles=handles, loc='outside upper center', ncol=3, frameon=False,
               columnspacing=1.4, handlelength=2.0, borderaxespad=0.2)

    for ext in ('pdf', 'png'):
        fig.savefig(out / f'fig-recall-gap.{ext}', dpi=300, bbox_inches='tight')
    plt.close(fig)


def insertion_pilot(summary: Path, out: Path, name='fig-insertion-pilot', limits=(0.6, 2.0)):
    """Pilot miss ratio figure (kept for completeness)."""
    r = json.loads(Path(summary).read_text(encoding='utf-8'))
    orders = (('appended', 'As arrived'), ('shuffled', 'Shuffled'), ('reversed', 'Reversed'))
    fig, ax = plt.subplots(figsize=(5.6, 2.1), constrained_layout=True)
    for i, (order, _) in enumerate(orders):
        for backend, dy in (('epzero', -0.17), ('faiss_hnsw', 0.17)):
            mean = r['contrasts'][backend]['cohort3_vs_cohort1']['seed_mean'][order]
            lo, hi = mean['interval_95']
            y = i + dy
            seeds = [b['miss_ratio_cohort3_vs_cohort1']['ratio'] for b in r['builds']
                     if b['backend'] == backend and b['order'] == order]
            ax.plot(seeds, [y] * len(seeds), linestyle='none', marker='|', markersize=7, markeredgewidth=0.9,
                    color=COLOR[backend], alpha=0.55)
            ax.errorbar(mean['value'], y, xerr=[[mean['value'] - lo], [hi - mean['value']]], color=COLOR[backend],
                        marker=MARKER[backend], markersize=4.5, elinewidth=0.95, capsize=2.2)
    ax.set_yticks(range(len(orders)), [text for _, text in orders])
    ax.set_ylim(len(orders) - 0.5, -0.5)
    ax.axvline(1, color=MUTED, linewidth=0.75, linestyle='--')
    ax.set_xlim(*limits)
    ax.set_xlabel('Miss ratio, snapshot-3 arrivals vs snapshot-1 arrivals')
    style(ax, 'x')
    handles = [
        Line2D([0], [0], color=COLOR['epzero'], marker=MARKER['epzero'], markersize=4.5, label=NAME['epzero']),
        Line2D([0], [0], color=COLOR['faiss_hnsw'], marker=MARKER['faiss_hnsw'], markersize=4.5, label=NAME['faiss_hnsw']),
    ]
    fig.legend(handles=handles, loc='outside upper center', ncol=2, frameon=False, borderaxespad=0.2)
    for ext in ('pdf', 'png'):
        fig.savefig(out / f'{name}.{ext}', dpi=300, bbox_inches='tight')
    plt.close(fig)


def insertion_order(strata: Path, out: Path):
    """Fig. 3: Full-collection miss ratio by insertion order, pooled and within query."""
    r = json.loads(Path(strata).read_text(encoding='utf-8'))['collections']['full']['implementations']
    orders = (('appended', 'As arrived'), ('shuffled', 'Shuffled'), ('reversed', 'Reversed'))
    panels = (('pooled_ratio', '(a) Pooled over queries'), ('within_query_ratio', '(b) Within query & rank band'))
    fig, axes = plt.subplots(1, 2, figsize=(6.2, 2.35), constrained_layout=True, sharex=True, sharey=True)

    for ax, (key, title) in zip(axes, panels):
        for i, (order, _) in enumerate(orders):
            for backend, dy in (('epzero', -0.16), ('faiss_hnsw', 0.16)):
                mean = r[backend]['ratios']['cohort3_vs_cohort1'][key][order]
                lo, hi = mean['interval_95']
                ax.errorbar(mean['value'], i + dy, xerr=[[mean['value'] - lo], [hi - mean['value']]],
                            color=COLOR[backend], marker=MARKER[backend], markersize=4.5,
                            elinewidth=0.95, capsize=2.2, capthick=0.8, zorder=3)
        ax.axvline(1.0, color=MUTED, linewidth=0.8, linestyle='--', zorder=1)
        ax.set_title(title, loc='left', pad=5)
        style(ax, 'x')

    axes[0].set_yticks(range(len(orders)), [text for _, text in orders])
    axes[0].set_ylim(len(orders) - 0.5, -0.5)
    axes[0].set_xlim(0.65, 2.08)
    fig.supxlabel('Miss ratio (snapshot-3 arrivals vs snapshot-1 arrivals)', fontsize=8.5, color=INK)

    handles = [
        Line2D([0], [0], color=COLOR['epzero'], marker=MARKER['epzero'], markersize=4.5, label=NAME['epzero']),
        Line2D([0], [0], color=COLOR['faiss_hnsw'], marker=MARKER['faiss_hnsw'], markersize=4.5, label=NAME['faiss_hnsw']),
    ]
    fig.legend(handles=handles, loc='outside upper center', ncol=2, frameon=False,
               columnspacing=1.8, handlelength=2.0, borderaxespad=0.2)

    for ext in ('pdf', 'png'):
        fig.savefig(out / f'fig-insertion-order.{ext}', dpi=300, bbox_inches='tight')
    plt.close(fig)


def position(folder: Path, out: Path, stem='fig-position', first=('insertion-pilot-position.json', '(a) LongEval sample')):
    """Fig. 4: Miss ratio by insertion decile in shuffled builds across LongEval, GloVe, and SIFT."""
    panels = (
        first,
        ('insertion-pilot-public-glove.json', '(b) GloVe-100'),
        ('insertion-pilot-public-sift.json', '(c) SIFT-1M'),
    )
    fig, axes = plt.subplots(1, 3, figsize=(6.2, 2.35), constrained_layout=True)

    for ax, (name, title) in zip(axes, panels):
        (block,) = json.loads((Path(folder) / name).read_text(encoding='utf-8'))['settings'].values()
        for backend, dx in (('epzero', -0.14), ('faiss_hnsw', 0.14)):
            curve = block['backends'][backend]['widths']['200']['position_curve_shuffled']['ratio_to_first_decile']
            x = [1 + dx] + [item['decile'] + dx for item in curve]
            y = [1.0] + [item['value'] for item in curve]
            err = [[0.0] + [item['value'] - item['interval_95'][0] for item in curve],
                   [0.0] + [item['interval_95'][1] - item['value'] for item in curve]]
            ax.errorbar(x, y, yerr=err, color=COLOR[backend], marker=MARKER[backend], markersize=3.5,
                        linewidth=1.25, elinewidth=0.75, capsize=1.5, capthick=0.7, zorder=3)
        ax.axhline(1.0, color=MUTED, linewidth=0.75, linestyle='--', zorder=1)
        ax.set_xticks([1, 4, 7, 10])
        ax.set_xlim(0.35, 10.65)
        ax.set_title(title, loc='left', pad=5)
        ax.set_xlabel('Insertion decile')
        style(ax, 'y')

    axes[0].set_ylabel('Miss ratio vs first decile')
    handles = [
        Line2D([0], [0], color=COLOR['epzero'], marker=MARKER['epzero'], markersize=4.2, label=NAME['epzero']),
        Line2D([0], [0], color=COLOR['faiss_hnsw'], marker=MARKER['faiss_hnsw'], markersize=4.2, label=NAME['faiss_hnsw']),
    ]
    fig.legend(handles=handles, loc='outside upper center', ncol=2, frameon=False,
               columnspacing=1.8, handlelength=2.0, borderaxespad=0.2)

    for ext in ('pdf', 'png'):
        fig.savefig(out / f'{stem}.{ext}', dpi=300, bbox_inches='tight')
    plt.close(fig)


if __name__ == '__main__':
    build, out = Path(sys.argv[1]), Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    gap_recall(build, out)
    cohort(build, out)
    recall_gap(build, out)
    aggregates = Path(__file__).resolve().parents[1]
    insertion_pilot(aggregates / 'insertion-pilot-summary.json', out)
    position(aggregates, out)
    insertion_order(aggregates / 'insertion-strata.json', out)
    position(aggregates, out, stem='fig-position-full', first=('insertion-order-full.json', '(a) LongEval (1.66M)'))
    print('written', sorted(p.name for p in out.iterdir()))
