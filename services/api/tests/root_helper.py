import os
from pathlib import Path


def find_repo_root(start: str | Path) -> Path:
    configured = os.environ.get("TRANSACTIQ_REPO_ROOT")
    if configured:
        candidate = Path(configured).resolve()
        if (
            (candidate / "docker-compose.yml").is_file()
            and (candidate / "services" / "api" / "pyproject.toml").is_file()
        ):
            return candidate

    current = Path(start).resolve()
    for candidate in (current, *current.parents):
        if (
            (candidate / "docker-compose.yml").is_file()
            and (candidate / "services" / "api" / "pyproject.toml").is_file()
        ):
            return candidate

    raise RuntimeError(
        "Unable to locate the TransactIQ repository root "
        "(expected docker-compose.yml and services/api/pyproject.toml)"
    )
