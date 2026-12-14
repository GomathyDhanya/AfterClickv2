"""Download and verify only the frozen decision export, manifest and result records."""
import csv
import gzip
import hashlib
import json
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

D = Path(__file__).resolve().parent
CACHE = D / 'cache'
CACHE.mkdir(exist_ok=True)
REV = '064b16ab13d71ecd012383fa3dae5b5c0df2f921'
BASE = f'https://huggingface.co/datasets/yaygomii/AfterClick-Qwen38-640/resolve/{REV}/'
DECISION_HASH = 'f1180f06675563d4935947939211f7c744648989ae8c49aba1c9280d0de74e1c'


def get(path, out, valid):
    if out.exists():
        try:
            if valid(out.read_bytes()):
                return out.read_bytes()
        except (OSError, ValueError, KeyError):
            pass
    out.parent.mkdir(parents=True, exist_ok=True)
    for i in range(4):
        try:
            with urllib.request.urlopen(BASE + path, timeout=90) as response:
                raw = response.read()
            if not valid(raw):
                raise ValueError(f'Validation failed: {path}')
            tmp = out.with_suffix(out.suffix + '.tmp')
            tmp.write_bytes(raw)
            tmp.replace(out)
            return raw
        except Exception:
            if i == 3:
                raise
            time.sleep(2 ** i)


def main():
    with (D / 'published/result_hashes.csv').open() as f:
        hashes = {r['episode']: r['raw_result_sha256'] for r in csv.DictReader(f)}
    assert len(hashes) == 640

    def manifest_ok(raw):
        m = json.loads(raw)
        return (m['decisions_sha256'] == DECISION_HASH and
                set(m['episode_sources']) == set(hashes) and
                m['episodes'] == 640 and m['decisions'] == 16480)

    get('metadata/baseline-manifest.json', CACHE / 'manifest.json', manifest_ok)
    get('interpretability/decisions.jsonl.gz', CACHE / 'decisions.jsonl.gz',
        lambda b: hashlib.sha256(gzip.decompress(b)).hexdigest() == DECISION_HASH)

    def download(item):
        ep, digest = item
        rel = ep + '/result.json'
        get(rel, CACHE / 'raw' / rel,
            lambda b: hashlib.sha256(b).hexdigest() == digest)

    with ThreadPoolExecutor(max_workers=16) as pool:
        for i, _ in enumerate(pool.map(download, sorted(hashes.items())), 1):
            if i % 80 == 0:
                print(f'Verified {i}/640 result records', flush=True)
    print('Verified pinned manifest, decision export and all 640 result hashes.')


if __name__ == '__main__':
    main()
