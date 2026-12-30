import os

import pytest
from sqlalchemy.ext.asyncio import create_async_engine

from tests.platform_client import Person


def pytest_collection_modifyitems(items):
    # The isolation tests need records of every kind, which the workflow tests create.
    items.sort(key=lambda item: "test_isolation" in str(item.fspath))
    for item in items:
        if "integration" in str(item.fspath):
            item.add_marker(pytest.mark.integration)


def person(name):
    @pytest.fixture(scope="session", name=name)
    def make():
        return Person(name)

    return make


maya, daniel, rosa, omar, ines, chris = (person(n) for n in ("maya", "daniel", "rosa", "omar", "ines", "chris"))

POLICY_REQUEST = "Design an authorization framework for enterprise APIs using RBAC, ABAC, least privilege and separation of duties."


@pytest.fixture(scope="session")
def waiting(maya):
    """One request that has reached the approval gate."""
    request_id = maya.submit(POLICY_REQUEST)
    maya.wait(request_id, "awaiting_approval")
    return request_id


@pytest.fixture(scope="session")
async def databases():
    engines = {name: create_async_engine(os.environ[f"{name}DATABASE_URL"]) for name in ("", "API_", "WORKER_", "MAINTENANCE_")}
    yield engines
    for engine in engines.values():
        await engine.dispose()
