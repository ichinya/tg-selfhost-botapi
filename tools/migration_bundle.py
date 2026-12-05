"""Build the portable migration zipapp from an explicit list of runtime files."""
import argparse
import io
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / 'assets/downloads/botapi-migrator.pyz'
MODULES = ('cli', 'contract', 'engine', 'export', 'helper', 'http', 'probe',
           'reconcile', 'store', 'compose_provider', 'evidence')
FILES = [*(f'tools/migration_{name}.py' for name in MODULES),
         'tools/observability/__init__.py', 'tools/observability/schema.py',
         'tools/migration_executor.html', 'assets/js/migration-client.mjs']


def build():
    contents = io.BytesIO()
    with zipfile.ZipFile(contents, 'w') as archive:
        def add(name, source):
            # Stored entries and fixed metadata make the result reproducible across zlib versions.
            info = zipfile.ZipInfo(name)
            info.create_system = 3
            info.external_attr = 0o644 << 16
            archive.writestr(info, (ROOT / source).read_bytes())
        add('__main__.py', 'tools/migration_bundle_main.py')
        for path in FILES:
            add(path, path)
    return contents.getvalue()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    if parser.parse_args().check:
        if not OUTPUT.is_file() or OUTPUT.read_bytes() != build():
            raise SystemExit('Rebuild with python3 tools/migration_bundle.py')
    else:
        OUTPUT.parent.mkdir(parents=True, exist_ok=True)
        OUTPUT.write_bytes(build())
