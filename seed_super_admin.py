"""
Bootstraps the very first Super Admin account.

Admin/Super Admin accounts cannot be created through the public /api/auth/register
endpoint (by design — see app/routers/auth.py). Run this script once, directly on
the server, to create the first Super Admin. After that, the Super Admin can create
further Admin accounts from the Admin Dashboard (POST /api/admin/admins).

Usage:
    cd backend
    python seed_super_admin.py
"""
import getpass
import sys

from app.database import SessionLocal, Base, engine
from app.models.models import User, UserRole
from app.core.security import hash_password

Base.metadata.create_all(bind=engine)


def main():
    db = SessionLocal()
    try:
        email = input("Super Admin email: ").strip()
        if db.query(User).filter(User.email == email).first():
            print(f"An account with '{email}' already exists. Aborting.")
            sys.exit(1)

        full_name = input("Full name: ").strip() or "Super Admin"
        password = getpass.getpass("Password (min 6 chars): ")
        if len(password) < 6:
            print("Password must be at least 6 characters. Aborting.")
            sys.exit(1)

        user = User(
            full_name=full_name,
            email=email,
            password_hash=hash_password(password),
            role=UserRole.SUPER_ADMIN,
            is_verified=True,
            is_active=True,
        )
        db.add(user)
        db.commit()
        print(f"\nSuper Admin '{email}' created. Log in from /admin/login with role 'super_admin'.")
    finally:
        db.close()


if __name__ == "__main__":
    main()
