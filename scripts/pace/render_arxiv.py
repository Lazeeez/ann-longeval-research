"""Render the audited aggregate receipt; does not recompute query-level inference."""
import argparse
import csv
import json
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('receipt', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    receipt = json.loads(args.receipt.read_text(encoding='utf-8'))
    if receipt['status'] != 'passed_aggregate_consistency_with_qualifications':
        raise ValueError('expected qualified aggregate intake receipt')
    rows = receipt['result']['summaries']
    args.output.mkdir(parents=True, exist_ok=True)
    with (args.output / 'primary-contrasts.csv').open('w', newline='', encoding='utf-8') as stream:
        writer = csv.writer(stream)
        writer.writerow(['query_set', 'backend', 'contrast', 'value_pp', 'reported_ci95_low', 'reported_ci95_high'])
        for row in rows:
            for name in ('appended_excess_pp', 'reversal_change_pp', 'repaired_excess_pp'):
                if name in row:
                    value = row[name]
                    writer.writerow([row['query_set'], row['backend'], name, value['value'], *value['interval_95']])
    fig, axes = plt.subplots(1, 2, figsize=(10, 4.2), sharey=True)
    labels = [f"{r['query_set']} / {'Epzero' if r['backend'] == 'epzero' else 'FAISS HNSW'}" for r in rows]
    for ax, key, title in zip(axes, ('appended_excess_pp', 'reversal_change_pp'),
                              ('As-arrived cohort gap', 'Change after reversing insertion order')):
        for i, row in enumerate(rows):
            value = row[key]
            point, (lo, hi) = value['value'], value['interval_95']
            ax.errorbar(point, i, xerr=[[point - lo], [hi - point]], fmt='o', color='#2463a2', capsize=4)
        ax.axvline(0, color='gray', linewidth=.8)
        ax.set_title(title, fontsize=11)
        ax.set_xlabel('Percentage points')
        ax.grid(axis='x', alpha=.2)
    axes[0].set_yticks(range(len(rows)), labels)
    axes[0].invert_yaxis()
    fig.suptitle('arXiv A1: 3.26M vectors, recall@100 at ef=200', fontsize=13)
    fig.text(.5, .02, 'Reported 95% query-bootstrap intervals; three fixed seeds. Aggregate audit only; query arrays not returned.',
             ha='center', fontsize=8)
    fig.tight_layout(rect=(0, .08, 1, .94))
    for extension in ('png', 'svg'):
        fig.savefig(args.output / f'primary-contrasts.{extension}', dpi=180)
    plt.close(fig)


if __name__ == '__main__':
    main()
