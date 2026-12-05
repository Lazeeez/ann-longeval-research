from pathlib import Path
import sys
import xml.etree.ElementTree as ET
import json

import pytest

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
try:
    import intake_independent as intake
finally:
    sys.path.pop(0)


def manifest(folder, names):
    (folder / 'SHA256SUMS').write_text(''.join(f'{intake.digest(folder/name)}  ./{name}\n' for name in names))


def test_transport_detects_corruption_missing_extra_and_duplicate_files(tmp_path):
    (tmp_path / 'result.json').write_text('{"status":"passed"}')
    manifest(tmp_path, ['result.json'])
    assert len(intake.checksums(tmp_path, exact=True)) == 1
    original = (tmp_path / 'result.json').read_text()
    (tmp_path / 'result.json').write_text('changed')
    with pytest.raises(ValueError, match='checksum mismatch'):
        intake.checksums(tmp_path, exact=True)
    (tmp_path / 'result.json').write_text(original)
    (tmp_path / 'unexpected.txt').write_text('unlisted')
    with pytest.raises(ValueError, match='unlisted'):
        intake.checksums(tmp_path, exact=True)
    (tmp_path / 'unexpected.txt').unlink()
    text = (tmp_path / 'SHA256SUMS').read_text()
    (tmp_path / 'SHA256SUMS').write_text(text + text.replace('./result', 'result'))
    with pytest.raises(ValueError, match='duplicate'):
        intake.checksums(tmp_path)
    (tmp_path / 'SHA256SUMS').write_text(text)
    (tmp_path / 'result.json').unlink()
    with pytest.raises(ValueError, match='missing'):
        intake.checksums(tmp_path)


@pytest.mark.parametrize('name', ['../outside', '/etc/passwd', 'C:/outside', 'a\\..\\outside', ''])
def test_unsafe_paths_are_rejected(tmp_path, name):
    with pytest.raises(ValueError, match='unsafe'):
        intake.member(tmp_path, name)


def test_symlinks_are_rejected(tmp_path):
    target = tmp_path / 'target'
    target.write_text('data')
    link = tmp_path / 'link'
    try:
        link.symlink_to(target)
    except OSError:
        pytest.skip('symlink creation not permitted')
    with pytest.raises(ValueError, match='symlink'):
        intake.member(tmp_path, 'link')


def test_test_gate_rejects_missing_failed_skipped_and_duplicate_cases(tmp_path):
    path = tmp_path / 'tests.xml'
    root = ET.Element('testsuites')
    suite = ET.SubElement(root, 'testsuite', failures='0', errors='0', skipped='0')
    for i in range(251):
        ET.SubElement(suite, 'testcase', classname='synthetic.intake_fixture', name=f'test_{i}')
    save = lambda: ET.ElementTree(root).write(path)
    save()
    assert intake.test_report(path)['tests'] == 251
    for kind in ('failure', 'error', 'skipped'):
        child = ET.SubElement(suite[0], kind)
        save()
        with pytest.raises(ValueError, match='failed or skipped'):
            intake.test_report(path)
        suite[0].remove(child)
    suite[1].set('name', 'test_0')
    save()
    with pytest.raises(ValueError, match='duplicate'):
        intake.test_report(path)
    suite.remove(suite[1])
    save()
    with pytest.raises(ValueError, match='251'):
        intake.test_report(path)


def supplemental_fixture(tmp_path):
    remote = tmp_path / 'remote.xml'
    suite = ET.Element('testsuite', tests='251', skipped='1', errors='0', failures='0')
    for i in range(250):
        ET.SubElement(suite, 'testcase', classname='fixture', name=f'test_{i}')
    case = ET.SubElement(suite, 'testcase', classname='python.tests.test_ir', name='test_measures_match_trec_eval')
    ET.SubElement(case, 'skipped', message="could not import 'pytrec_eval': No module named 'pytrec_eval'")
    ET.ElementTree(suite).write(remote)
    folder = tmp_path / 'supplement'
    folder.mkdir()
    frozen = {'engine/python/epzero/ir.py': 'a'*64, 'engine/python/tests/test_ir.py': 'b'*64}
    environment = {'loaded_ir_sha256': 'a'*64, 'test_sha256': 'b'*64, 'pytrec_eval_terrier': '0.5.11',
                   'numpy': '2.4.6', 'platform': 'Linux-test-fixture'}
    (folder / 'environment.json').write_text(json.dumps(environment))
    local = ET.Element('testsuite', tests='1', skipped='0', errors='0', failures='0')
    ET.SubElement(local, 'testcase', name='test_measures_match_trec_eval')
    ET.ElementTree(local).write(folder / 'tests.xml')
    (folder / 'tests.log').write_text('synthetic fixture; not actual test evidence')
    receipt = {'status': 'passed', 'source_sha256': frozen,
               'files_sha256': {name: intake.digest(folder/name) for name in ('environment.json', 'tests.xml', 'tests.log')}}
    (folder / 'complete.json').write_text(json.dumps(receipt))
    return remote, folder, frozen


def test_optional_supplement_keeps_remote_skip_visible(tmp_path):
    remote, folder, frozen = supplemental_fixture(tmp_path)
    with pytest.raises(ValueError, match='failed or skipped'):
        intake.test_report(remote)
    result = intake.supplemented_test_report(remote, folder, frozen)
    assert result['passed'] == 250 and result['skipped'] == 1
    assert result['supplemental_tests_passed'] == 1


@pytest.mark.parametrize('change', ['different_skip', 'failure', 'two_skips', 'source', 'corrupt_supplement', 'supplement_skip', 'wrong_env'])
def test_supplement_cannot_cover_other_failures_or_changed_proof(tmp_path, change):
    remote, folder, frozen = supplemental_fixture(tmp_path)
    tree = ET.parse(remote)
    suite = tree.getroot()
    if change == 'different_skip':
        suite[-1].set('name', 'test_storage_integrity')
    elif change == 'failure':
        ET.SubElement(suite[0], 'failure')
    elif change == 'two_skips':
        ET.SubElement(suite[0], 'skipped')
    elif change == 'source':
        frozen['engine/python/epzero/ir.py'] = 'c'*64
    elif change == 'corrupt_supplement':
        (folder / 'tests.xml').write_text('changed')
    else:
        if change == 'supplement_skip':
            local = ET.parse(folder / 'tests.xml')
            ET.SubElement(next(local.getroot().iter('testcase')), 'skipped')
            local.write(folder / 'tests.xml')
        else:
            env = json.loads((folder / 'environment.json').read_text())
            env['loaded_ir_sha256'] = 'f'*64
            (folder / 'environment.json').write_text(json.dumps(env))
        receipt = json.loads((folder / 'complete.json').read_text())
        receipt['files_sha256'] = {name: intake.digest(folder/name) for name in receipt['files_sha256']}
        (folder / 'complete.json').write_text(json.dumps(receipt))
    tree.write(remote)
    with pytest.raises(ValueError):
        intake.supplemented_test_report(remote, folder, frozen)


def test_failed_job_is_rejected_even_with_consistent_transport_hashes(tmp_path):
    job, package = tmp_path / 'job', tmp_path / 'package'
    job.mkdir()
    package.mkdir()
    (package / 'input').write_text('fixture')
    manifest(package, ['input'])
    (job / 'package-SHA256SUMS').write_bytes((package / 'SHA256SUMS').read_bytes())
    (job / 'status.txt').write_text('exit_code=1 phase=budget')
    manifest(job, ['package-SHA256SUMS', 'status.txt'])
    with pytest.raises(ValueError, match='did not finish'):
        intake.validate(job, package)


def test_nonfinite_json_is_rejected(tmp_path):
    path = tmp_path / 'invalid.json'
    path.write_text('{"recall": NaN}')
    with pytest.raises(ValueError, match='nonfinite'):
        intake.read(path)
