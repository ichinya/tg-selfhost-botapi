"""PR42 cold-backup validation primitives; no deployment authority."""
import hashlib
import io
import tarfile
from pathlib import Path

def archive_manifest(raw):
    """Private content/owner/mode comparison; only the aggregate hash is public."""
    result = {}
    stream = io.BytesIO(raw) if isinstance(raw, bytes) else raw
    with tarfile.open(fileobj=stream, mode='r|*') as archive:
        for member in archive:
            if member.name.startswith('/') or '..' in Path(member.name).parts or member.name in result:
                raise ValueError('Unsafe or duplicate archive entry')
            if not (member.isfile() or member.isdir()):
                raise ValueError('Links and special files are not permitted in a cold backup')
            digest = hashlib.sha256()
            if member.isfile():
                with archive.extractfile(member) as contents:
                    for block in iter(lambda: contents.read(256 * 1024), b''):
                        digest.update(block)
            result[member.name] = (member.type.decode('ascii'), member.uid, member.gid, member.mode,
                                   member.size, member.linkname, digest.hexdigest())
    return result

def validate_shutdown(events, state):
    """A zero exit alone cannot establish the cold-backup precondition."""
    signals = [str(e.get('Actor', {}).get('Attributes', {}).get('signal'))
               for e in events if e.get('Action') == 'kill']
    exited = [e for e in events if e.get('Action') == 'die'
              and str(e.get('Actor', {}).get('Attributes', {}).get('exitCode')) == '0']
    if (state.get('Running') or state.get('OOMKilled') or state.get('ExitCode') != 0
            or any(e.get('Action') == 'oom' for e in events)
            or signals not in (['15'], ['SIGTERM']) or len(exited) != 1):
        raise ValueError('Unclean or unobserved shutdown; backup aborted')
