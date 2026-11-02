"""Publish a new digest-checked release and atomically append E9a results only."""
import base64
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tarfile

from prepare import ROOT, METHOD, load, write, sha


def api(method, path, data=None):
    cmd = ['gh', 'api', '--method', method, 'repos/' + os.environ['GITHUB_REPOSITORY'] + path]
    if data is not None:
        cmd += ['--input', '-']
    r = subprocess.run(cmd, input=json.dumps(data) if data is not None else None, text=True, capture_output=True, check=True)
    return json.loads(r.stdout)


def main():
    assert os.environ.get('GITHUB_ACTIONS') == 'true'
    out = ROOT / 'output'
    assert load(out / 'oracle.json')['status'] == 'COMPLETE'
    assert load(out / 'reproduction.json')['status'] == 'EXACT_MATCH'
    head = os.environ['E9A_HEAD_SHA']
    branch = os.environ['E9A_BRANCH']
    assert branch == 'experiment/e9a-oracle-coverage'
    assert api('GET', '/git/ref/heads/' + branch)['object']['sha'] == head, 'Branch advanced; do not overwrite it'
    tag = 'e9a-oracle-' + head[:12] + '-' + os.environ['GITHUB_RUN_ID'] + '-' + os.environ['GITHUB_RUN_ATTEMPT']
    url = 'https://github.com/' + os.environ['GITHUB_REPOSITORY'] + '/releases/tag/' + tag
    with (out / 'RESULTS.md').open('a') as f:
        f.write('\nDauerhaftes Release: ' + url + '\n')
    sums = out / 'SHA256SUMS'
    paths = [p for p in sorted(out.rglob('*')) if p.is_file() and p != sums]
    sums.write_text(''.join(sha(p) + '  ' + str(p.relative_to(out)) + '\n' for p in paths))
    for line in sums.read_text().splitlines():
        digest, name = line.split('  ', 1)
        assert sha(out / name) == digest
    archive = ROOT / 'e9a-evidence.tar.gz'
    with tarfile.open(archive, 'w:gz') as t:
        t.add(out, arcname='output')
        t.add(ROOT / 'assets', arcname='e8a-release-assets')
        t.add(ROOT / 'reference', arcname='reference', filter=lambda m: None if '__pycache__' in m.name else m)
        t.add('experiments/opensearch/e9a', arcname='implementation', filter=lambda m: None if '__pycache__' in m.name else m)
        t.add('.github/workflows/e9a-oracle.yml', arcname='workflow/e9a-oracle.yml')
    manifest = {'tag': tag, 'url': url, 'source_commit': head, 'method_commit': METHOD,
        'run_url': load(out / 'run-context.json')['run_url'],
        'files_sha256': {archive.name: sha(archive), 'RESULTS.md': sha(out / 'RESULTS.md'), 'oracle.json': sha(out / 'oracle.json')},
        'inputs': load(out / 'input-integrity.json'),
        'notice': 'Post-hoc gold oracle only; no retrieval variant or product change. PDF originals are not re-extracted.',
        'attribution': 'Deutscher Bundestag/Bundesrat – DIP; machine-produced Poppler derivatives of the eight anchored E8a documents.'}
    write(ROOT / 'release-manifest.json', manifest)
    release_sums = ROOT / 'RELEASE-SHA256SUMS'
    uploads = [archive, ROOT / 'release-manifest.json', out / 'RESULTS.md', out / 'oracle.json']
    release_sums.write_text(''.join(sha(p) + '  ' + p.name + '\n' for p in uploads))
    subprocess.run(['python3', 'scripts/gold_eval_ci.py', 'scan', str(out), str(ROOT / 'release-manifest.json'), '--secret-env', 'GH_TOKEN'], check=True)
    subprocess.run(['gh', 'release', 'create', tag, '--repo', os.environ['GITHUB_REPOSITORY'], '--prerelease',
                    '--target', head, '--title', 'E9a exact oracle coverage ' + os.environ['GITHUB_RUN_ID'],
                    '--notes-file', str(out / 'RESULTS.md'), '--', *map(str, uploads), str(release_sums)], check=True)
    actual = api('GET', '/releases/tags/' + tag)
    expected_hashes = {p.name: sha(p) for p in uploads + [release_sums]}
    for a in actual['assets']:
        assert a['digest'] == 'sha256:' + expected_hashes[a['name']], a['name']
    # Verify the persisted bytes through a fresh Actions download, not just upload metadata.
    check = ROOT / 'release-check'
    check.mkdir()
    subprocess.run(['gh', 'release', 'download', tag, '--repo', os.environ['GITHUB_REPOSITORY'], '-D', str(check)], check=True)
    for name, digest in expected_hashes.items():
        assert sha(check / name) == digest, name
    manifest['download_verified'] = True
    manifest['asset_metadata'] = [{k: a.get(k) for k in ('id', 'name', 'size', 'digest', 'browser_download_url')} for a in actual['assets']]
    write(out / 'release.json', manifest)
    # Results only; frozen method, implementation, E8a and production are never modified here.
    names = ['RESULTS.md', 'oracle.json', 'input-integrity.json', 'reproduction.json', 'run-context.json', 'release.json', 'SHA256SUMS', 'deduplication-conflicts.json']
    entries = []
    for name in names:
        p = out / name
        blob = api('POST', '/git/blobs', {'encoding': 'base64', 'content': base64.b64encode(p.read_bytes()).decode()})['sha']
        entries.append({'path': 'experiments/opensearch/e9a/' + name, 'mode': '100644', 'type': 'blob', 'sha': blob})
    assert api('GET', '/git/ref/heads/' + branch)['object']['sha'] == head
    tree = api('POST', '/git/trees', {'base_tree': api('GET', '/git/commits/' + head)['tree']['sha'], 'tree': entries})['sha']
    commit = api('POST', '/git/commits', {'message': 'E9a: preserve verified oracle results and durable evidence', 'parents': [head], 'tree': tree})['sha']
    api('PATCH', '/git/refs/heads/' + branch, {'sha': commit, 'force': False})
    print('E9a result commit:', commit, 'release:', url, 'archive SHA-256:', sha(archive))


if __name__ == '__main__':
    main()
