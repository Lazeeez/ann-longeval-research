import importlib.util
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location('package_artifact', HERE / 'package_artifact.py')
pa = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(pa)


def test_selection_keeps_paper_a_and_leaves_out_paper_b_and_product_receipts():
    paths = ['LICENSE', 'TESTING.md', 'research/arxiv_stream/stream.py', 'research/longeval/runner.py',
             'research/longeval/paper/paper_body.tex', 'research/longeval/paper/sigir2027.pdf',
             'research/longeval/release-validation-20261202.json', 'research/longeval/stable-wheel-run-20261203.json',
             'reports/longeval-research-statement.md', 'research_notes/x/y.md', 'docs/venue-plan.md',
             'scripts/pace/arxiv-replicate.sbatch', 'paper-a/manuscript.md', 'paper-a/venues/pvldb/main.tex',
             'paper-a/venues/pvldb/acmart.cls', 'build/anything.json']
    kept = pa.select(paths)
    assert kept == ['LICENSE', 'TESTING.md', 'research/arxiv_stream/stream.py', 'research/longeval/runner.py',
                    'docs/venue-plan.md', 'scripts/pace/arxiv-replicate.sbatch', 'paper-a/manuscript.md',
                    'paper-a/venues/pvldb/main.tex']
    assert pa.select(['paper-a/tests/test_package_artifact.py']) == ['paper-a/tests/test_package_artifact.py']


@pytest.mark.parametrize('name,content,reason', [
    ('vectors.npy', b'x', 'forbidden file type'),
    ('docs/a.md', ('see /storage/' + 'ice1/1/x').encode(), 'storage'),
    ('docs/b.md', ('node atl1-' + '1-03-018-2-0').encode(), 'atl1'),
    ('docs/c.md', ('user lmane' + 'kar3 here').encode(), 'manekar'),
    ('docs/d.md', ('C:' + '\\Users\\someone').encode(), 'users'),
])
def test_audit_refuses_data_identity_and_local_paths(tmp_path, monkeypatch, name, content, reason):
    monkeypatch.setattr(pa, 'ROOT', tmp_path)
    (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
    (tmp_path / name).write_bytes(content)
    problems = pa.audit([name])
    assert problems and reason in ' '.join(problems)


def test_audit_accepts_clean_text_and_its_own_source(tmp_path, monkeypatch):
    monkeypatch.setattr(pa, 'ROOT', tmp_path)
    (tmp_path / 'docs').mkdir()
    (tmp_path / 'docs/ok.md').write_text('Lajat Manekar, Georgia Institute of Technology (single-blind venue).\n')
    (tmp_path / 'package_artifact.py').write_bytes((HERE / 'package_artifact.py').read_bytes())
    assert pa.audit(['docs/ok.md', 'package_artifact.py']) == []


def test_audit_refuses_oversized_files(tmp_path, monkeypatch):
    monkeypatch.setattr(pa, 'ROOT', tmp_path)
    (tmp_path / 'big.json').write_bytes(b' ' * (pa.MAX_FILE_BYTES + 1))
    assert any('over the cap' in p for p in pa.audit(['big.json']))
