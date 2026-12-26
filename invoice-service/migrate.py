"""Apply idempotent additive schema files against the dedicated test database."""
from pathlib import Path
from storage import connect

if __name__=='__main__':
    root=Path(__file__).parent
    with connect() as db:
        for path in [root/'schema.sql',*sorted(root.glob('00[2-9]_*.sql'))]:
            db.execute(path.read_text()); print('Applied',path.name)
