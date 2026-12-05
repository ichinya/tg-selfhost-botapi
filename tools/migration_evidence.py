"""Refresh a portable helper's deployment.json on the selected Docker host."""
import argparse
import json
import os
from pathlib import Path
import tempfile

from migration_contract import normalize_endpoint
from migration_helper import load_config
from migration_probe import DockerEvidence
from migration_store import StateStore


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', required=True)
    parser.add_argument('--container', required=True)
    parser.add_argument('--image-id', required=True, help='Expected local image ID')
    args = parser.parse_args()
    config = load_config(args.config)
    target = normalize_endpoint(config['form_defaults']['target'])
    if config['fixture'] or target == 'https://api.telegram.org' or target not in config['allowed_endpoints']:
        parser.error('select a real local target in the helper configuration')
    # Discover the mounted roots before opening the journal, as in the managed CLI.
    inspected = json.loads(DockerEvidence.run('inspect', '--type', 'container', '--', args.container))[0]
    roots = [m['Source'] for m in inspected['Mounts']] + config.get('forbidden_state_roots', [])
    store = StateStore(config['state_dir'], data_dirs=roots)
    try:
        record = DockerEvidence(inspected['Id'], target, args.image_id, store.binding_key())()
    finally:
        store.close()
    dest = Path(config['evidence_file'])
    with tempfile.NamedTemporaryFile(mode='w', dir=dest.parent, delete=False) as out:
        try:
            json.dump(record, out)
            out.flush()
            os.fsync(out.fileno())
            os.replace(out.name, dest)
        finally:
            Path(out.name).unlink(missing_ok=True)
    print('Deployment evidence refreshed.')


if __name__ == '__main__':
    main()
