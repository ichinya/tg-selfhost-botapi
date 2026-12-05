"""Entry point inside botapi-migrator.pyz."""
from pathlib import Path
import sys

if sys.version_info < (3, 11):
    sys.exit('Python 3.11+ required')
sys.path.insert(0, str(Path(sys.argv[0]).resolve() / 'tools'))
if sys.argv[1:2] == ['cli']:
    del sys.argv[1]
    from migration_cli import main
elif sys.argv[1:2] == ['evidence']:
    del sys.argv[1]
    from migration_evidence import main
elif sys.argv[1:2] == ['provider']:
    del sys.argv[1]
    from migration_compose_provider import main
else:
    from migration_helper import main
raise SystemExit(main())
