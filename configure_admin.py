"""Configure an ignored admin account for local debug runs of app.py."""
import argparse
import getpass
import json
import os
import secrets
from pathlib import Path

from werkzeug.security import generate_password_hash


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--id", default="admin", help="Local admin ID")
    parser.add_argument("--generate-password", action="store_true")
    args = parser.parse_args()
    if not args.id.strip():
        parser.error("Admin ID cannot be empty")
    password = secrets.token_urlsafe(15) if args.generate_password else getpass.getpass("Choose local admin password: ")
    if len(password) < 12:
        parser.error("Use at least 12 characters")
    if not args.generate_password and password != getpass.getpass("Confirm password: "):
        parser.error("Passwords do not match")
    path = Path(__file__).resolve().parent / "instance" / "local_admin.json"
    path.parent.mkdir(exist_ok=True)
    config = {
        "FAST_ADMIN_ID": args.id.strip(),
        "FAST_ADMIN_PASSWORD_HASH": generate_password_hash(password),
        "FAST_SECRET_KEY": secrets.token_urlsafe(48),
    }
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, "w") as output:
        json.dump(config, output)
    path.chmod(0o600)
    print(f"Local admin ID: {args.id.strip()}")
    if args.generate_password:
        print(f"Local admin password: {password}")
    print("Saved locally in instance/local_admin.json. Restart python3 app.py to apply.")


if __name__ == "__main__":
    main()
