"""Verify and unpack the 27B evidence. Existing files must agree byte for byte."""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[1] / 'AfterClick'

def digest(stream):
    return hashlib.file_digest(stream, 'sha256').digest()

def check_pair(first, second):
    with first.open('rb') as a, second.open('rb') as b:
        if digest(a) != digest(b):
            raise ValueError(f'Conflicting files: {first} and {second}')

def contained(root, name):
    path = root / name
    if Path(name).is_absolute() or '..' in Path(name).parts or path.resolve() != path or not path.is_relative_to(root):
        raise ValueError(f'Unexpected archive path: {name}')
    return path

def restore(root, verify):
    manifests = sorted((ROOT/'SHA256SUMS').read_text().splitlines())
    count = 0
    for line in manifests:
        expected, name = line.split('  ', 1)
        archive = contained(ROOT, name)
        with archive.open('rb') as f:
            if digest(f).hex() != expected:
                raise ValueError(f'Checksum mismatch: {archive}')
        with tarfile.open(archive, 'r|gz') as tar:
            for member in tar:
                dest = contained(root, member.name)
                if member.isdir():
                    continue
                if not member.isfile():
                    raise ValueError(f'Unexpected member: {member.name}')
                with tar.extractfile(member) as data:
                    if dest.exists() or verify:
                        with dest.open('rb') as existing:
                            if digest(existing) != digest(data):
                                raise ValueError(f'Contents differ: {dest}')
                    else:
                        dest.parent.mkdir(parents=True,exist_ok=True)
                        with tempfile.NamedTemporaryFile(dir=dest.parent) as temp:
                            shutil.copyfileobj(data,temp)
                            temp.flush()
                            os.link(temp.name,dest)
                count += 1
    videos = (ROOT/'VIDEO-SHA256SUMS').read_text().splitlines()
    for line in videos:
        expected, name = line.split('  ', 1)
        source = contained(ROOT, name)
        with source.open('rb') as stream:
            if digest(stream).hex() != expected:
                raise ValueError(f'Checksum mismatch: {source}')
        dest = contained(root, str(Path('workflow-final-27b') / Path(name).relative_to('videos-27b')))
        if dest.exists() or verify:
            check_pair(source, dest)
        else:
            dest.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=dest.parent) as temp:
                with source.open('rb') as stream:
                    shutil.copyfileobj(stream, temp)
                temp.flush()
                os.link(temp.name, dest)
    # The runner copied the same canonical qualification cells into each batch.
    for batch_manifest in sorted((root/'workflow-final-27b').glob('*/*/manifest.json')):
        batch = batch_manifest.parent
        for cell in (root/'workflow-study-calibrated/qualification').glob(batch.parent.name+'-*'):
            for source in cell.rglob('*'):
                if not source.is_file() or source.name=='.DS_Store': continue
                dest = contained(root,str((batch/'qualification'/source.relative_to(cell.parent)).relative_to(root)))
                if dest.exists() or verify:
                    check_pair(source,dest)
                else:
                    dest.parent.mkdir(parents=True,exist_ok=True)
                    os.link(source,dest)
    print(f'Checked {len(manifests)} archives and {count} files, {len(videos)} original videos, plus per-batch qualification copies.')

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dest',type=Path,default=ROOT)
    parser.add_argument('--verify-only',action='store_true',help='Compare archives to an already expanded dataset')
    args=parser.parse_args()
    restore(args.dest.resolve(),args.verify_only)
