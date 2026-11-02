"""One-shot static research collector; no external imports/builds/services.

External checkouts live only in a temporary Actions runner directory. Artifacts
contain selected text evidence, not Git databases. Required sources.lock.json
replays the recorded full SHAs instead of resolving remote HEAD again.
"""
import ast
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import tempfile
import urllib.request
from datetime import datetime, timezone

REPOS = ['openaleph/openaleph', 'openaleph/openaleph-search',
         'openaleph/ingest-file', 'alephdata/followthemoney',
         'openaleph/openaleph.org', 'opensanctions/followthemoney',
         'dataresearchcenter/ftmq', 'openaleph/ftm-lakehouse',
         'opensanctions/rigour']
OUT = Path('work/openaleph-evidence')


def git(*args, cwd=None):
    return subprocess.check_output(['git', *args], cwd=cwd, text=True, timeout=120).strip()


def main():
    if os.getenv('GITHUB_ACTIONS') != 'true':
        raise SystemExit('External downloads are restricted to GitHub Actions')
    OUT.mkdir(parents=True, exist_ok=True)
    lockpath = Path('docs/research/openaleph/sources.lock.json')
    lock = json.loads(lockpath.read_text())
    manifest = {'retrieved_at': datetime.now(timezone.utc).isoformat(),
                'run_id': os.getenv('GITHUB_RUN_ID'), 'run_attempt': os.getenv('GITHUB_RUN_ATTEMPT'),
                'study_commit': git('rev-parse', 'HEAD'), 'python': platform.python_version(),
                'git': git('--version'), 'platform': platform.platform(), 'repositories': [], 'errors': []}
    with tempfile.TemporaryDirectory(prefix='openaleph-study-') as temp:
        for repo in REPOS:
            try:
                sha = lock[repo]
                if not re.fullmatch('[0-9a-f]{40}', sha):
                    raise ValueError('not a full commit SHA')
                dest = Path(temp) / repo.replace('/', '--')
                dest.mkdir()
                git('init', '-q', cwd=dest)
                git('fetch', '--depth=1', 'https://github.com/' + repo + '.git', sha, cwd=dest)
                git('checkout', '--detach', 'FETCH_HEAD', cwd=dest)
                assert git('rev-parse', 'HEAD', cwd=dest) == sha
                record = {'repository': repo, 'sha': sha,
                          'commit_date': git('show', '-s', '--format=%cI', cwd=dest),
                          'describe': git('describe', '--always', '--tags', cwd=dest), 'files': []}
                target = OUT / repo.replace('/', '--')
                target.mkdir(exist_ok=True)
                symbols = []
                for path in sorted(dest.rglob('*')):
                    rel = path.relative_to(dest)
                    if not path.is_file() or path.is_symlink() or any(p.startswith('.') for p in rel.parts):
                        continue
                    if path.stat().st_size > 500_000 or any(p in {'node_modules', 'fixtures', 'testdata'} for p in rel.parts):
                        continue
                    if path.suffix not in {'.py', '.yml', '.yaml', '.toml', '.txt', '.md', '.json', '.cfg', '.in', '.lock'} and not path.name.startswith(('LICENSE', 'COPYING', 'Dockerfile', 'Makefile')):
                        continue
                    raw = path.read_bytes()
                    try:
                        body = raw.decode('utf-8')
                    except UnicodeDecodeError:
                        continue
                    record['files'].append({'path': str(rel), 'sha256': hashlib.sha256(raw).hexdigest(), 'bytes': len(raw), 'lines': len(body.splitlines())})
                    output = target / rel
                    output.parent.mkdir(parents=True, exist_ok=True)
                    output.write_bytes(raw)
                    if path.suffix == '.py':
                        try:
                            tree = ast.parse(body)
                            symbols.extend({'path': str(rel), 'name': node.name, 'line': node.lineno, 'end': node.end_lineno}
                                           for node in ast.walk(tree) if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)))
                        except SyntaxError:
                            pass
                (target / '_symbols.json').write_text(json.dumps(symbols, indent=2))
                manifest['repositories'].append(record)
                print(json.dumps({k: v for k, v in record.items() if k != 'files'}), flush=True)
            except Exception as exc:
                manifest['errors'].append({'repository': repo, 'error': str(exc)})
        try:
            with urllib.request.urlopen('https://openaleph.org/docs/', timeout=45) as response:
                raw = response.read(2_000_000)
                (OUT / 'official-docs.html').write_bytes(raw)
                manifest['documentation'] = {'url': response.url, 'sha256': hashlib.sha256(raw).hexdigest(), 'bytes': len(raw)}
        except Exception as exc:
            manifest['errors'].append({'url': 'https://openaleph.org/docs/', 'error': str(exc)})
    engine_licenses = []
    for repo, tag in [('opensearch-project/OpenSearch', '3.9.0'), ('elastic/elasticsearch', 'v9.5.5')]:
        try:
            commit = lock[repo]
            if not re.fullmatch('[0-9a-f]{40}', commit):
                raise ValueError('unresolved engine release')
            for filename in ['LICENSE.txt', 'LICENSE', 'NOTICE.txt']:
                url = f'https://raw.githubusercontent.com/{repo}/{commit}/{filename}'
                try:
                    with urllib.request.urlopen(url, timeout=30) as response:
                        raw = response.read(500_000)
                    name = repo.replace('/', '--') + '--' + filename
                    (OUT / name).write_bytes(raw)
                    engine_licenses.append({'repository': repo, 'tag': tag, 'sha': commit, 'path': filename, 'sha256': hashlib.sha256(raw).hexdigest()})
                except Exception:
                    pass
        except Exception as exc:
            engine_licenses.append({'repository': repo, 'tag': tag, 'error': str(exc)})
    (OUT / 'engine-licenses.json').write_text(json.dumps(engine_licenses, indent=2) + '\n')
    metadata = []
    for package, version in [('followthemoney','4.11.2'), ('ftmq','5.3.1'), ('ftm-lakehouse','0.10.0'), ('rigour','2.6.1'), ('elasticsearch','9.5.0'), ('pymupdf','1.26.5'), ('tesserocr','2.11.0'), ('tika','3.3.2'), ('openaleph-servicelayer','1.26.0')]:
        url = f'https://pypi.org/pypi/{package}/{version}/json'
        try:
            with urllib.request.urlopen(url, timeout=30) as response:
                info = json.load(response)['info']
            metadata.append({'url': url, **{k: info.get(k) for k in ('name','version','license','license_expression','classifiers','project_urls','requires_dist')}})
        except Exception as exc:
            metadata.append({'url': url, 'error': str(exc)})
    (OUT / 'package-metadata.json').write_text(json.dumps(metadata, indent=2) + '\n')
    (OUT / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
    checksums = []
    for path in sorted(OUT.rglob('*')):
        if path.is_file():
            checksums.append(hashlib.sha256(path.read_bytes()).hexdigest() + '  ' + str(path.relative_to(OUT)))
    (OUT / 'SHA256SUMS').write_text('\n'.join(checksums) + '\n')
    print(json.dumps({'errors': manifest['errors'], 'files': len(checksums)}), flush=True)
    if (manifest['errors'] or len(manifest['repositories']) != len(REPOS)
            or any('error' in row for row in metadata + engine_licenses)
            or len(engine_licenses) != 4):
        raise SystemExit('required evidence incomplete; inspect artifact errors')


if __name__ == '__main__':
    main()
