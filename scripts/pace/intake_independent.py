"""Validate returned independent-20261202 evidence against its original extracted package.

This does not contact PACE, execute returned code, load native snapshots, or alter evidence.
Checksums establish consistency with the supplied package, not authenticated remote provenance.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import xml.etree.ElementTree as ET

import audit_arrival_mechanism
import audit_stream_budget


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def member(root, name):
    relative = PurePosixPath(name)
    require(bool(relative.parts) and not relative.is_absolute() and '..' not in relative.parts
            and '\\' not in name and ':' not in name, 'unsafe evidence path: ' + name)
    path = Path(root)
    for part in relative.parts:
        path /= part
        require(not path.is_symlink(), 'symlink in evidence: ' + name)
    return path


def checksums(root, manifest='SHA256SUMS', *, exact=False):
    root = Path(root)
    entries = {}
    for line in member(root, manifest).read_text(encoding='utf-8').splitlines():
        match = re.fullmatch(r'([0-9a-f]{64}) [ *](.+)', line)
        require(match is not None, 'malformed checksum entry')
        expected, name = match.groups()
        path = member(root, name)
        normalized = path.relative_to(root).as_posix()
        require(normalized not in entries and normalized != manifest, 'duplicate or self checksum')
        require(path.is_file(), 'missing evidence: ' + name)
        require(digest(path) == expected, 'checksum mismatch: ' + name)
        entries[normalized] = expected
    require(bool(entries), 'empty checksum manifest')
    if exact:
        files = set()
        for path in root.rglob('*'):
            require(not path.is_symlink(), 'symlink in evidence')
            if path.is_file() and path.relative_to(root).as_posix() != manifest:
                files.add(path.relative_to(root).as_posix())
        require(files == set(entries), 'unlisted or missing evidence files')
    return entries


def read(path):
    def invalid(value):
        raise ValueError('nonfinite JSON value: ' + value)
    return json.loads(Path(path).read_text(encoding='utf-8'), parse_constant=invalid)


def test_report(path):
    root = ET.parse(path).getroot()
    cases = list(root.iter('testcase'))
    require(len(cases) == 251, 'expected the submitted package\'s 251 tests')
    require(not any(list(case) and any(child.tag in ('failure', 'error', 'skipped') for child in case)
                    for case in cases), 'failed or skipped test')
    identities = [(c.get('classname'), c.get('name')) for c in cases]
    require(len(set(identities)) == len(cases), 'duplicate test identity')
    for suite in root.iter('testsuite'):
        require(all(int(suite.get(k, '0')) == 0 for k in ('failures', 'errors', 'skipped')), 'failed test suite')
    return {'tests': len(cases), 'failures': 0, 'skipped': 0}


def supplemented_test_report(path, supplement, frozen):
    """Narrow, explicit qualification; never turn the remote skip into a remote pass."""
    root = ET.parse(path).getroot()
    cases = list(root.iter('testcase'))
    require(len(cases) == 251 and len({(c.get('classname'), c.get('name')) for c in cases}) == 251,
            'invalid remote test identities or count')
    require(not list(root.iter('failure')) and not list(root.iter('error')), 'remote test failed')
    skipped = [(c, s) for c in cases for s in c if s.tag == 'skipped']
    require(len(skipped) == 1 and skipped[0][0].get('name') == 'test_measures_match_trec_eval'
            and skipped[0][0].get('classname') == 'python.tests.test_ir'
            and skipped[0][1].get('message') == "could not import 'pytrec_eval': No module named 'pytrec_eval'",
            'only the documented missing optional TREC dependency can be supplemented')
    suites = list(root.iter('testsuite'))
    require(all(int(s.get(k, '0')) == 0 for s in suites for k in ('failures', 'errors'))
            and sum(int(s.get('skipped', '0')) for s in suites) == 1, 'invalid remote suite status')
    supplement = Path(supplement)
    receipt = read(supplement / 'complete.json')
    require(receipt.get('status') == 'passed', 'supplement incomplete')
    sources = ('engine/python/epzero/ir.py', 'engine/python/tests/test_ir.py')
    require(receipt.get('source_sha256') == {name: frozen[name] for name in sources}, 'supplement source mismatch')
    require(set(receipt.get('files_sha256', {})) == {'environment.json', 'tests.xml', 'tests.log'}, 'supplement files missing')
    for name, expected in receipt['files_sha256'].items():
        require(digest(member(supplement, name)) == expected, 'supplement file changed')
    environment = read(supplement / 'environment.json')
    require(environment.get('loaded_ir_sha256') == frozen[sources[0]]
            and environment.get('test_sha256') == frozen[sources[1]]
            and environment.get('pytrec_eval_terrier') == '0.5.11'
            and environment.get('numpy') == '2.4.6'
            and environment.get('platform', '').startswith('Linux'), 'supplement environment/source mismatch')
    local = ET.parse(supplement / 'tests.xml').getroot()
    local_cases = list(local.iter('testcase'))
    require(len(local_cases) == 1 and local_cases[0].get('name') == 'test_measures_match_trec_eval'
            and not any(list(local.iter(kind)) for kind in ('failure', 'error', 'skipped')),
            'supplement test did not pass')
    require(all(int(s.get(k, '0')) == 0 for s in local.iter('testsuite') for k in ('failures', 'errors', 'skipped')),
            'supplement suite failed')
    return {'tests': 251, 'passed': 250, 'failures': 0, 'skipped': 1,
            'supplemental_tests_passed': 1, 'supplement_receipt_sha256': digest(supplement / 'complete.json'),
            'qualification': 'PACE optional TREC test was skipped; identical submitted Python source passed a separate local Linux cross-check'}


def completion(folder):
    result = read(folder / 'complete.json')
    require(result.get('status') == 'passed', 'incomplete workload: ' + folder.name)
    for name, expected in result.get('evidence_sha256', {}).items():
        require(digest(member(folder, name)) == expected, 'workload evidence mismatch: ' + name)
    return result


def validate(job, package, *, trec_supplement=None):
    job, package = Path(job).resolve(), Path(package).resolve()
    transport = checksums(job, exact=True)
    frozen = checksums(package)
    require((job / 'package-SHA256SUMS').read_bytes() == (package / 'SHA256SUMS').read_bytes(),
            'returned results refer to a different package')
    require((job / 'status.txt').read_text().strip() == 'exit_code=0 phase=done', 'job did not finish successfully')
    tests = (test_report(job / 'tests.xml') if trec_supplement is None else
             supplemented_test_report(job / 'tests.xml', trec_supplement, frozen))
    packages = (job / 'packages.txt').read_text().splitlines()
    require(all(p in packages for p in ('numpy==2.4.6', 'pytest==8.3.5')) and
            any(p == 'epzero==0.7.0.dev0' or p.startswith('epzero @ file://') for p in packages),
            'unexpected package versions')
    require(bool((job / 'hardware.txt').read_text().strip()), 'missing hardware record')

    plans = {name: read(job / name / 'plan.json') for name in ('budget', 'mechanism', 'sustained', 'recovery')}
    native = {plan['native_sha256'] for plan in plans.values()}
    require(len(native) == 1 and re.fullmatch('[0-9a-f]{64}', next(iter(native))) is not None,
            'workloads used different or invalid native binaries')
    for name, source in [('mechanism', 'arrival_mechanism.py'), ('sustained', 'collection_sustained.py'),
                         ('recovery', 'collection_recovery.py')]:
        require(plans[name]['runner_sha256'] == frozen['scripts/pace/' + source], 'runner changed: ' + name)
    for name in ('stream_budget.py', 'stream_controls.py', 'stream_churn.py'):
        require(plans['budget']['sources'][name] == frozen['scripts/pace/' + name], 'budget source changed: ' + name)
    require(plans['sustained']['python_sha256'] == frozen['engine/python/epzero/ir.py'], 'sustained wrapper changed')
    for name in ('ir.py', 'snapshots.py', 'collection_ids.py'):
        require(plans['recovery']['python_sha256'][name] == frozen['engine/python/epzero/' + name], 'recovery wrapper changed')
    require(plans['budget']['version'] == plans['recovery']['epzero_version'] == '0.7.0.dev0', 'workload version mismatch')

    expected = {
        'budget': {'count': 8192, 'queries': 64, 'metric': 'l2', 'fraction': .3, 'seeds': [17, 29, 43],
            'orders': ['chronological', 'reverse-within-batch', 'shuffle-within-batch'],
            'arms': ['base', 'more-links', 'repair', 'compact', 'compact-repair', 'rebuild', 'exact-buffer'],
            'efs': [10, 16, 32, 64, 128], 'k': 10, 'repetitions': 3, 'warmup_passes': 1,
            'workload_seed': 20261202, 'targets': [.9, .95, .99]},
        'mechanism': {'count': 2048, 'queries': 64, 'metric': 'l2', 'seeds': [17, 29, 43],
            'degrees': [8, 16, 32], 'orders': ['forward', 'reverse', 'shuffle'], 'ef': 16, 'k': 10},
        'sustained': {'documents': 2048, 'cycles': 200, 'batch': 64, 'readers': 2, 'compact_every': 10, 'seed': 20261202},
        'recovery': {'cycles': 48, 'readers': 2, 'compact_every': 8, 'initial_documents': 34, 'metric': 'l2'},
    }
    for name, fields in expected.items():
        for key, value in fields.items():
            require(plans[name].get(key) == value, 'submitted protocol changed: ' + name + '.' + key)

    budget = audit_stream_budget.audit(package / 'data/fashion-budget.npz', job / 'budget')
    mechanism = audit_arrival_mechanism.audit(package / 'data/fashion-mechanism.npz', job / 'mechanism')
    require(read(job / 'budget-audit.json') == budget, 'saved budget audit differs from recomputation')
    require(read(job / 'mechanism-audit.json') == mechanism, 'saved mechanism audit differs from recomputation')
    sustained, recovery = completion(job / 'sustained'), completion(job / 'recovery')
    require(sustained['cycles'] == 200 and sustained['replacements'] == 12800 and sustained['reader_checks'] > 0,
            'incomplete sustained workload')
    require(sustained['final_capacity'] == 2048 and sustained['final_text']['documents'] == 2048
            and sustained['final_text']['terms'] == sustained['final_text']['live_terms'], 'sustained reclamation mismatch')
    require(recovery['cycles'] == 48 and recovery['crashes_before'] == recovery['crashes_after'] == 8
            and recovery['committed_compactions'] == 4 and recovery['reader_checks'] > 0, 'incomplete recovery workload')
    return {'status': 'passed' if trec_supplement is None else 'passed_with_supplemental_validation',
        'evidence_files': len(transport), 'package_files': len(frozen), 'tests': tests,
        'package_manifest_sha256': digest(package / 'SHA256SUMS'), 'evidence_manifest_sha256': digest(job / 'SHA256SUMS'),
        'native_sha256': next(iter(native)), 'budget': {k: budget[k] for k in ('rows', 'query_records', 'plan_sha256')},
        'mechanism': mechanism, 'sustained': sustained, 'recovery': recovery,
        'limits': ['supplied checksums are not authenticated remote provenance',
            'timing, scheduler isolation and hardware claims are not independently remeasured',
            'recovery/sustained checks validate reported completion and file integrity, not native snapshot replay',
            'static development data do not establish paper-scale efficacy or final CleanANN reproduction']}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('job', type=Path)
    parser.add_argument('package', type=Path, help='original extracted independent-20261202 package')
    parser.add_argument('output', type=Path, help='new report outside the evidence/package directories')
    parser.add_argument('--trec-supplement', type=Path, help='explicit separate proof for the one known missing optional TREC test; reports qualified status')
    args = parser.parse_args()
    output = args.output.resolve()
    require(not any(output.is_relative_to(p.resolve()) for p in (args.job, args.package)), 'write the report outside immutable evidence')
    require(not output.exists(), 'output already exists')
    report = validate(args.job, args.package, trec_supplement=args.trec_supplement)
    with output.open('x', encoding='utf-8') as stream:
        json.dump(report, stream, indent=2, allow_nan=False)
        stream.write('\n')
    print(json.dumps({k: report[k] for k in ('status', 'evidence_files', 'tests')}))
