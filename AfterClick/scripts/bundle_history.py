"""Bundle original evidence and exact release sources once. Run from AfterClick."""
import csv,json,sys,zipfile
from pathlib import Path
archive=Path(sys.argv[1]).resolve()
with zipfile.ZipFile('evidence/originals.zip','w',compression=zipfile.ZIP_DEFLATED,compresslevel=3,allowZip64=True) as z:
    for row in csv.DictReader(open('evidence/history/index.csv')):
        loc=json.loads(row['sources'])[0]
        if '!/' in loc: raise RuntimeError('ZIP-only trial requires materialization: '+loc)
        base=archive/loc
        for f in sorted(base.rglob('*')):
            if f.is_file() and f.name!='.DS_Store':
                z.write(f,'trials/'+row['trial']+'/'+f.relative_to(base).as_posix())
    for release in sorted(archive.glob('relay_v*')):
        for folder in ('relay','docs','tests','scripts','evidence'):
            for f in sorted((release/folder).rglob('*')):
                if f.is_file() and '__pycache__' not in f.parts and f.name!='.DS_Store':
                    z.write(f,'releases/'+str(f.relative_to(archive)))
        for f in [*release.glob('README*.md'),release/'requirements.txt',*release.glob('runs*/**/summary.*')]:
            z.write(f,'releases/'+str(f.relative_to(archive)))
