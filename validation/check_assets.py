"""Check public asset/source hashes and completed per-case result counts."""
from pathlib import Path
import gzip,hashlib,json
ROOT=Path(__file__).resolve().parent
def main():
    manifest=json.loads((ROOT/'sha256.json').read_text(encoding='utf-8'))
    for name,digest in manifest.items():
        file=ROOT/name
        assert file.is_file(),name
        assert hashlib.sha256(file.read_bytes()).hexdigest()==digest,name
    checks=json.loads((ROOT/'release_checks.json').read_text(encoding='utf-8'))
    for name,digest in checks['source_sha256'].items():
        assert hashlib.sha256((ROOT.parent/name).read_bytes()).hexdigest()==digest,name
    for name in ('national_validated','official_350','black_grey_pairs','spatial_release_final'):
        summary=json.loads((ROOT/'results'/f'{name}_summary.json').read_text(encoding='utf-8'))
        file=next((ROOT/'results').glob(f'{name}_*.gz'))
        content=gzip.decompress(file.read_bytes()).decode('utf-8')
        rows=json.loads(content) if file.name.endswith('results.json.gz') else [json.loads(line) for line in content.splitlines() if line]
        assert len(rows)==summary['total'] and len({r['case_id'] for r in rows})==len(rows),name
        assert all(r['passed'] and r['days']==365 for r in rows),name
    print(f'Verified {len(manifest)} public assets, source hashes and all four completed scenario batches.')
if __name__=='__main__':main()
