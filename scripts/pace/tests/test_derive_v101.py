import hashlib
import importlib.util
import io
import json
import subprocess
import tarfile
from pathlib import Path

import pytest

_spec = importlib.util.spec_from_file_location('derive_v101', Path(__file__).resolve().parents[1] / 'derive-v101.py')
dv = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(dv)

NAME = 'longeval-demo-01'
SCRIPT = f"""#!/usr/bin/env bash
#   sbatch {NAME}/scripts/pace/demo.sbatch SEED
#SBATCH --job-name=longeval-demo
#SBATCH --output=longeval-demo-%j.log
ROOT="$PWD"
PACKAGE="$ROOT/{NAME}"
PYTHON="$ROOT/build/pace-longeval/venv/bin/python"
BGE="$ROOT/build/pace-longeval-bge/jobs/7290861/vectors"
OUTPUT="$ROOT/build/pace-longeval-demo/jobs/${{SLURM_JOB_ID:?requires a Slurm job}}"
exec 9>"$ROOT/build/pace-longeval/setup.lock"
"$PYTHON" -m research.longeval.heldout "$PACKAGE/inputs/baselines/epzero-11.json"
"""


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def make_package(tmp_path, files):
    files = dict(files)
    files['manifest.json'] = json.dumps({'package': NAME, 'files': {n: sha(r) for n, r in files.items()}}).encode()
    files['SHA256SUMS'] = ''.join(f'{sha(r)}  {n}\n' for n, r in sorted(files.items())).encode()
    path = tmp_path / f'{NAME}.tar.gz'
    with tarfile.open(path, 'w:gz') as tar:
        for n, raw in files.items():
            info = tarfile.TarInfo(f'{NAME}/{n}')
            info.size = len(raw)
            tar.addfile(info, io.BytesIO(raw))
    return path


def read(package):
    with tarfile.open(package) as tar:
        root = {m.name.split('/')[0] for m in tar}
        assert len(root) == 1
        root = root.pop()
        return root, {m.name[len(root) + 1:]: tar.extractfile(m).read() for m in tar if m.isfile()}


def oryx_with_tag(tmp_path):
    repo = tmp_path / 'oryx'
    (repo / 'engine/src').mkdir(parents=True)
    (repo / 'engine/pyproject.toml').write_text('name = "epzero"\nversion = "1.0.1"\n')
    (repo / 'engine/src/a.cpp').write_text('// released\n')
    git = ['git', '-C', str(repo), '-c', 'user.name=t', '-c', 'user.email=t@example.org']
    subprocess.run(['git', 'init', '-q', str(repo)], check=True)
    subprocess.run(git + ['add', '-A'], check=True)
    subprocess.run(git + ['commit', '-qm', 'r'], check=True)
    subprocess.run(git + ['tag', 'v1.0.1'], check=True)
    return repo


def report(backend, seed, version, mode='incremental'):
    return {'backend': backend, 'seed': seed, 'mode': mode, 'status': 'completed', 'evaluation_role': 'evaluation',
            'provenance': {'packages': {'epzero': version}, 'epzero_binary_sha256': 'x'}}


def test_stage1_rewrites_only_environment_output_names_and_engine(tmp_path):
    package = make_package(tmp_path, {'scripts/pace/demo.sbatch': SCRIPT.encode(), 'research/a.py': b'x = 1\n',
                                      'engine/old.cpp': b'// dev snapshot\n'})
    out = tmp_path / 'out'
    out.mkdir()
    receipt = dv.derive(package, oryx_with_tag(tmp_path), out)
    root, files = read(out / receipt['archive'])
    assert root == NAME + '-v101'
    s = files['scripts/pace/demo.sbatch'].decode()
    assert 'PYTHON="$ROOT/build/pace-longeval/venv-v101/bin/python"' in s
    assert 'OUTPUT="$ROOT/build/pace-longeval-demo-v101/jobs/' in s
    assert 'BGE="$ROOT/build/pace-longeval-bge/jobs/7290861/vectors"' in s          # an input: unchanged
    assert 'build/pace-longeval/setup.lock' in s                                     # shared staging: unchanged
    assert f'PACKAGE="$ROOT/{NAME}-v101"' in s and f'sbatch {NAME}-v101/' in s
    assert '--job-name=longeval-demo-v101' in s and '--output=longeval-demo-v101-%j.log' in s
    assert files['research/a.py'] == b'x = 1\n'
    assert 'engine/old.cpp' not in files and files['engine/src/a.cpp'] == b'// released\n'
    manifest = json.loads(files['manifest.json'])
    assert manifest['package'] == NAME + '-v101' and manifest['derived_v101']['engine_tag'] == 'v1.0.1'
    assert all(sha(files[n]) == h for n, h in manifest['files'].items())          # the table describes this package
    sums = dict(reversed(l.split('  ', 1)) for l in files['SHA256SUMS'].decode().splitlines())
    assert all(sha(files[n]) == h for n, h in sums.items()) and set(sums) == set(files) - {'SHA256SUMS'}


def stage2_package(tmp_path):
    base = json.dumps(report('epzero', 11, '0.5.0')).encode()
    return make_package(tmp_path, {'scripts/pace/demo.sbatch': SCRIPT.encode(), 'inputs/baselines/epzero-11.json': base})


def heldout_jobs(tmp_path, version):
    jobs = tmp_path / f'jobs-{version}'
    for job, rep in (('900', report('epzero', 11, version)), ('901', report('epzero', 11, version, mode='replay'))):
        (jobs / job / 'trajectory').mkdir(parents=True)
        (jobs / job / 'trajectory/report.json').write_text(json.dumps(rep))
    return jobs


def test_stage2_needs_the_v101_run_and_refuses_an_older_one(tmp_path):
    package, out = stage2_package(tmp_path), tmp_path / 'out'
    out.mkdir()
    with pytest.raises(SystemExit, match='stage 2'):
        dv.derive(package, tmp_path, out)
    with pytest.raises(SystemExit, match='not 1.0.1'):
        dv.derive(package, tmp_path, out, heldout_jobs(tmp_path, '0.5.0'))


def test_stage2_replaces_baselines_and_keeps_the_package_name(tmp_path):
    package, out = stage2_package(tmp_path), tmp_path / 'out'
    out.mkdir()
    receipt = dv.derive(package, tmp_path, out, heldout_jobs(tmp_path, '1.0.1'))
    root, files = read(out / receipt['archive'])
    assert root == NAME + '-v101' and receipt['archive'] == NAME + '-v101.tar.gz'     # not a baseline's name
    assert json.loads(files['inputs/baselines/epzero-11.json'])['provenance']['packages']['epzero'] == '1.0.1'
    assert receipt['baselines_from_v101_jobs'] == {'epzero-11.json': '900'}
    assert json.loads(files['manifest.json'])['package'] == NAME + '-v101'


def test_a_package_without_the_shared_environment_is_refused(tmp_path):
    package = make_package(tmp_path, {'scripts/pace/demo.sbatch': b'#!/usr/bin/env bash\necho nothing\n'})
    (tmp_path / 'out').mkdir()
    with pytest.raises(SystemExit, match='nothing to move'):
        dv.derive(package, tmp_path, tmp_path / 'out')
