"""Move an account to a different email address from your own computer.
    python scripts/change_email.py old@example.com new@example.com
It reads DATABASE_URL from .env (or the environment). The password, the
organization and all recipients stay exactly as they are; only the sign-in
email changes. Anyone signed in with the old address is signed out and signs in
again with the new one. Run it from the certificate_system folder.
"""
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from dotenv import load_dotenv  # noqa: E402
load_dotenv(ROOT / ".env")
from app.accounts import change_email  # noqa: E402
from app.database import SessionLocal  # noqa: E402
def main() -> int:
    if len(sys.argv) != 3:
        print(__doc__)
        return 2
    old, new = sys.argv[1], sys.argv[2]
    db = SessionLocal()
    try:
        change_email(db, old, new)
    except (ValueError, LookupError) as exc:
        print(f"Nothing was changed: {exc}")
        return 1
    finally:
        db.close()
    print(f"Done. Sign in with {new.strip().lower()} and your existing password.")
    return 0
if __name__ == "__main__":
    raise SystemExit(main())
