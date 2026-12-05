from __future__ import annotations

from collections.abc import Generator
from pathlib import Path
from typing import Any

import pytest
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from alembic import command
from app.api.deps import get_execution_backend
from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.main import create_app
from app.providers.execution.base import ExecutionBackend, TaskStatus, WorkerHealth


class FakeExecutionBackend(ExecutionBackend):
    def enqueue(
        self,
        task_name: str,
        *,
        args: tuple[Any, ...] = (),
        kwargs: dict[str, Any] | None = None,
        queue: str = "media",
    ) -> str:
        return f"fake-{queue}-{task_name}"

    def status(self, task_id: str) -> TaskStatus:
        return TaskStatus(task_id=task_id, state="SUCCESS", result={"ok": True})

    def cancel(self, task_id: str) -> None:
        return None

    def ping_workers(self, timeout_s: float = 1.5) -> WorkerHealth:
        return WorkerHealth(
            backend="fake",
            broker_reachable=True,
            workers_online=1,
            worker_names=["worker@test"],
            detail="ok",
        )


def run_alembic(db_url: str, action: str, revision: str = "head") -> None:
    alembic_ini = Path(__file__).resolve().parents[1] / "alembic.ini"
    cfg = Config(str(alembic_ini))
    cfg.set_main_option("sqlalchemy.url", db_url)
    # Override settings used in alembic/env.py via environment-like monkeypatch
    if action == "upgrade":
        command.upgrade(cfg, revision)
    elif action == "downgrade":
        command.downgrade(cfg, revision)


@pytest.fixture()
def test_db_url(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    db_file = tmp_path / "test_cvt.db"
    db_url = f"sqlite:///{db_file.as_posix()}"
    monkeypatch.setenv("DATABASE_URL", db_url)
    get_settings.cache_clear()
    run_alembic(db_url, "upgrade", "head")
    return db_url


@pytest.fixture()
def db_session(test_db_url: str) -> Generator[Session, None, None]:
    engine = create_engine(test_db_url, connect_args={"check_same_thread": False})

    @event.listens_for(engine, "connect")
    def _enable_sqlite_fk(dbapi_conn: Any, _record: Any) -> None:
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    session = factory()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


@pytest.fixture()
def test_settings(tmp_path: Path, test_db_url: str) -> Settings:
    return Settings(
        database_url=test_db_url,
        app_launch_token="test-launch-token",
        data_root_dir=tmp_path / "data_root",
        openai_api_key="sk-secret-must-never-leak",
    )


@pytest.fixture()
def client(db_session: Session, test_settings: Settings) -> Generator[TestClient, None, None]:
    app = create_app(settings=test_settings)
    app.dependency_overrides[get_db] = lambda: db_session
    app.dependency_overrides[get_settings] = lambda: test_settings
    app.dependency_overrides[get_execution_backend] = lambda: FakeExecutionBackend()

    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def auth_headers() -> dict[str, str]:
    return {"X-App-Token": "test-launch-token"}
