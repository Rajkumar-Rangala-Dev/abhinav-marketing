"""Set an admin's password directly, for when nobody can sign in any more.

The app has no page for changing a password, and the reset-by-email route needs
working outbound mail, which the free hosting tiers block. Without this, a
forgotten admin password means a locked shop and no way back in.

    python -m app.set_admin_password
    python -m app.set_admin_password --email owner@example.com
    python -m app.set_admin_password --list

Run it against whichever database you mean to change:

    $env:DATABASE_URL = "postgresql+psycopg://...@...neon.tech/neondb?sslmode=require"
    python -m app.set_admin_password

The password is typed at a prompt, never passed as an argument. Arguments end up
in shell history and in the process list, where other users on the machine can
read them.

With no terminal attached it reads one line from stdin instead, so it can be
driven from a script:

    "correct horse battery staple" | python -m app.set_admin_password
"""

from __future__ import annotations

import argparse
import getpass
import sys

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.db import SessionLocal
from app.core.security import hash_password
from app.models import RefreshToken, User, UserRole

#: Matches the API's own rule for a new password. Deliberately not stricter: a
#: refusal here would leave someone locked out with no other way in.
MIN_LENGTH = 8

#: What we actually want for an account that can read every order and change
#: every price. Advised, not enforced.
ADVISED_LENGTH = 12


def admins(db: Session) -> list[User]:
    return list(db.scalars(select(User).where(User.role == UserRole.ADMIN).order_by(User.id)))


def read_password() -> str | None:
    """Read the new password, twice when there is a human to ask.

    With no terminal — piped input, a CI step, `docker exec` without -t — take a
    single line from stdin instead. getpass reads the console directly on
    Windows and ignores a pipe entirely, so without this the command appears to
    receive an empty password and refuses, which looks like a bug in the tool
    rather than a missing terminal.
    """
    if not sys.stdin.isatty():
        first = sys.stdin.readline().rstrip("\n").rstrip("\r")
        if len(first) < MIN_LENGTH:
            print(f"Too short: {MIN_LENGTH} characters minimum.")
            return None
        return first

    first = getpass.getpass("New password: ")
    if len(first) < MIN_LENGTH:
        print(f"Too short: {MIN_LENGTH} characters minimum.")
        return None
    if first != getpass.getpass("Repeat it: "):
        print("They do not match. Nothing changed.")
        return None
    if len(first) < ADVISED_LENGTH:
        print(
            f"Note: accepted, but {ADVISED_LENGTH}+ characters is advised for an "
            "account that can see every order and change every price."
        )
    return first


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--email",
        help="target one account. Without it, every admin account is updated.",
    )
    parser.add_argument(
        "--list", action="store_true", help="show admin accounts and change nothing"
    )
    args = parser.parse_args()

    with SessionLocal() as db:
        found = admins(db)
        if not found:
            print("No admin accounts exist. Seed one with: python -m app.seed")
            return 1

        if args.email:
            wanted = args.email.strip().lower()
            # Emails are stored lower-cased, so compare that way or a capital
            # letter in the argument silently matches nothing.
            targets = [u for u in found if u.email == wanted]
            if not targets:
                print(f"No admin with email {wanted!r}. Admin accounts are:")
                for user in found:
                    print(f"  {user.email}")
                return 1
        else:
            targets = found

        print("admin accounts:")
        for user in found:
            marker = "->" if user in targets else "  "
            state = "active" if user.is_active else "INACTIVE"
            print(f"  {marker} id={user.id} {user.email} ({state})")

        if args.list:
            return 0

        print()
        password = read_password()
        if password is None:
            return 1

        digest = hash_password(password)
        for user in targets:
            user.password_hash = digest
            # An account nobody could sign in to may also have been disabled.
            # Leaving it inactive would make this look like it silently failed.
            user.is_active = True
            # Match the API's change-password behaviour: end every other session,
            # since a password is usually reset because it may be known to
            # someone else.
            db.execute(delete(RefreshToken).where(RefreshToken.user_id == user.id))

        db.commit()

        print(f"\nUpdated {len(targets)} account(s). Other sessions were signed out.")
        for user in targets:
            print(f"  {user.email}")
        return 0


if __name__ == "__main__":
    sys.exit(main())
