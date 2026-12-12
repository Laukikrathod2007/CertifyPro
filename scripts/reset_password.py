"""Reset an account's password from your own computer.

    python scripts/reset_password.py you@example.com

It reads DATABASE_URL from .env (or the environment) and asks for the new
password with hidden input, so the password never appears on screen, in shell
history or in chat. Run it from the certificate_system folder.
"""
import getpass
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(ROOT / ".env")

from app.accounts import set_password  # noqa: E402
from app.database import SessionLocal  # noqa: E402


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    email = sys.argv[1]
    password = getpass.getpass(f"New password for {email}: ")
    if password != getpass.getpass("Type it again: "):
        print("The two passwords do not match. Nothing was changed.")
        return 1
    db = SessionLocal()
    try:
        set_password(db, email, password)
    except (ValueError, LookupError) as exc:
        print(f"Nothing was changed: {exc}")
        return 1
    finally:
        db.close()
    print(f"Password updated for {email.strip().lower()}. You can sign in now.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
