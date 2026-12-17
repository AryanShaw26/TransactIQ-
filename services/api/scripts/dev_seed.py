import asyncio
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import select

from app.config import get_settings
from app.db import get_session_factory
from app.models.company import Company, CompanyLicense, CompanySettings, Department
from app.models.user import User
from app.services.passwords import hash_password
from app.services.tokens import utcnow


async def seed() -> None:
    settings = get_settings()
    if settings.environment == "production":
        raise RuntimeError("dev_seed.py must not run in production!")

    seed_pw = os.environ.get("SEED_PASSWORD", "ChangeMe-Seed-Passw0rd!")
    owner_email = os.environ.get("PLATFORM_OWNER_EMAIL", "owner@transactiq.local").strip().lower()
    owner_pw = os.environ.get("PLATFORM_OWNER_PASSWORD", "ChangeMe-Owner-Passw0rd!")
    owner_name = os.environ.get("PLATFORM_OWNER_NAME", "Platform Owner")

    now = utcnow()
    factory = get_session_factory()
    async with factory() as session:
        # 1. Platform Owner
        owner = (await session.execute(select(User).where(User.email == owner_email))).scalar_one_or_none()
        if owner is None:
            session.add(
                User(
                    company_id=None,
                    department_id=None,
                    email=owner_email,
                    password_hash=hash_password(owner_pw, settings),
                    name=owner_name,
                    role="platform_owner",
                    email_verified=True,
                    email_verified_at=now,
                    password_changed_at=now,
                )
            )

        # 2. Companies
        for cid, cname in [("acme-demo", "Acme Corp (Demo)"), ("globex-demo", "Globex Industries (Demo)")]:
            comp = await session.get(Company, cid)
            if comp is None:
                session.add(Company(company_id=cid, name=cname))
                await session.flush()
                session.add(CompanySettings(company_id=cid))
                session.add(CompanyLicense(company_id=cid, plan_name="v1_foundation", status="active"))

        await session.flush()

        # Department for acme-demo
        dept = (
            await session.execute(
                select(Department).where(
                    Department.company_id == "acme-demo", Department.name == "Engineering"
                )
            )
        ).scalar_one_or_none()
        if dept is None:
            dept = Department(company_id="acme-demo", name="Engineering")
            session.add(dept)
            await session.flush()

        demo_users = [
            ("asha@acme.demo", "Asha Rao", "org_admin", "acme-demo", None),
            ("maya@acme.demo", "Maya Nair", "finance_user", "acme-demo", None),
            ("rohan@acme.demo", "Rohan Verma", "department_manager", "acme-demo", dept.department_id),
            ("kiran@acme.demo", "Kiran Das", "employee", "acme-demo", dept.department_id),
            ("admin@globex.demo", "Vikram Sen", "org_admin", "globex-demo", None),
        ]
        pw_hash = hash_password(seed_pw, settings)
        for email, name, role, cid, did in demo_users:
            existing = (await session.execute(select(User).where(User.email == email))).scalar_one_or_none()
            if existing is None:
                session.add(
                    User(
                        company_id=cid,
                        department_id=did,
                        email=email,
                        password_hash=pw_hash,
                        name=name,
                        role=role,
                        email_verified=True,
                        email_verified_at=now,
                        password_changed_at=now,
                    )
                )

        await session.commit()

    print("Seeded development accounts:")
    print(f"  Platform Owner : {owner_email}")
    print("  Acme Org Admin : asha@acme.demo")
    print("  Acme Finance   : maya@acme.demo")
    print("  Acme Dept Mgr  : rohan@acme.demo")
    print("  Acme Employee  : kiran@acme.demo")
    print("  Globex Admin   : admin@globex.demo")


if __name__ == "__main__":
    asyncio.run(seed())
