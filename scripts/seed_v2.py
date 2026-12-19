#!/usr/bin/env python3
"""Idempotent Version 2A development seed.

Seeds:
- company: acme-demo
- org_admin user (verified)
- one deterministic API key (hash in Postgres + apikey:{sha256} in Redis)
- 200 employee identifiers and 50 vendor identifiers (deterministic roster)

Refuses to run when ENVIRONMENT=production.
"""

import asyncio
import hashlib
import os
import sys
from pathlib import Path

API_DIR = Path(__file__).resolve().parent.parent / "services" / "api"
sys.path.insert(0, str(API_DIR))

import redis
from sqlalchemy import select

from app.config import get_settings
from app.db import get_session_factory
from app.models.api_key import ApiKey
from app.models.company import Company, CompanyLicense, CompanySettings
from app.models.user import User
from app.services.passwords import hash_password
from app.services.tokens import utcnow

EMPLOYEES = [f"E-{i:04d}" for i in range(1, 201)]
VENDORS = [f"V-{i:04d}" for i in range(1, 51)]


async def seed_v2() -> None:
    settings = get_settings()
    if settings.environment == "production":
        raise RuntimeError("seed_v2.py must not run in production!")

    seed_pw = os.environ.get("SEED_PASSWORD", "ChangeMe-Seed-Passw0rd!")
    raw_api_key = os.environ.get("SEED_API_KEY", "")
    if not raw_api_key:
        raise RuntimeError("SEED_API_KEY must be set in environment (.env) before running seed_v2.py")

    company_id = "acme-demo"
    admin_email = "asha@acme.demo"
    key_hash = hashlib.sha256(raw_api_key.encode("utf-8")).hexdigest()
    now = utcnow()

    factory = get_session_factory()
    async with factory() as session:
        comp = await session.get(Company, company_id)
        if comp is None:
            session.add(Company(company_id=company_id, name="Acme Corp (Demo)"))
            await session.flush()
            session.add(CompanySettings(company_id=company_id))
            session.add(CompanyLicense(company_id=company_id, plan_name="v2_rules", status="active"))

        admin = (await session.execute(select(User).where(User.email == admin_email))).scalar_one_or_none()
        if admin is None:
            session.add(
                User(
                    company_id=company_id,
                    department_id=None,
                    email=admin_email,
                    password_hash=hash_password(seed_pw, settings),
                    name="Asha Rao",
                    role="org_admin",
                    email_verified=True,
                    email_verified_at=now,
                    password_changed_at=now,
                )
            )

        existing_key = (await session.execute(select(ApiKey).where(ApiKey.key_hash == key_hash))).scalar_one_or_none()
        if existing_key is None:
            session.add(ApiKey(company_id=company_id, key_hash=key_hash, name="acme-demo-simulator"))

        await session.commit()

    # Sync API key mapping and deterministic roster metadata to Redis
    rds = redis.Redis.from_url(settings.redis_url, decode_responses=True)
    rds.set(f"apikey:{key_hash}", company_id)
    rds.sadd(f"roster:employees:{company_id}", *EMPLOYEES)
    rds.sadd(f"roster:vendors:{company_id}", *VENDORS)

    print("Version 2A seed complete (idempotent):")
    print(f"  Company   : {company_id}")
    print(f"  Admin     : {admin_email}")
    print(f"  Employees : {len(EMPLOYEES)}")
    print(f"  Vendors   : {len(VENDORS)}")
    print("  API key   : synced to Postgres and Redis apikey:<sha256> (value not printed)")


if __name__ == "__main__":
    asyncio.run(seed_v2())
