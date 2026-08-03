from __future__ import annotations

import argparse
import getpass

from sqlalchemy import func, or_, select

from app.database.models import User
from app.database.session import db_session
from app.services.security import hash_password


def main() -> None:
    parser = argparse.ArgumentParser(description="Create or promote a Bayan administrator")
    parser.add_argument("--username", required=True)
    parser.add_argument("--email", required=True)
    args = parser.parse_args()
    password = getpass.getpass("Admin password (12+ characters): ")
    if len(password) < 12:
        raise SystemExit("Password must be at least 12 characters")
    confirmation = getpass.getpass("Repeat password: ")
    if password != confirmation:
        raise SystemExit("Passwords do not match")
    with db_session() as db:
        row = db.scalar(
            select(User).where(
                or_(
                    func.lower(User.username) == args.username.casefold(),
                    func.lower(User.email) == args.email.casefold(),
                )
            )
        )
        if row:
            row.role = "admin"
            row.is_active = True
            row.password_hash = hash_password(password)
            print(f"Promoted existing user: {row.username}")
        else:
            db.add(
                User(
                    username=args.username,
                    email=args.email.casefold(),
                    password_hash=hash_password(password),
                    role="admin",
                    is_active=True,
                )
            )
            print(f"Created administrator: {args.username}")


if __name__ == "__main__":
    main()
