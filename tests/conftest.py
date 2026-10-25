from uuid import uuid4

import mongomock
import pytest

from app.storage import MongoRepository


@pytest.fixture
def mongo_repository():
    client = mongomock.MongoClient(tz_aware=True)
    database_name = f"chronosmatch_test_{uuid4().hex}"
    repository = MongoRepository(
        "mongodb://127.0.0.1:27017",
        database_name,
        client=client,
    )
    repository.initialize()
    yield repository
    if database_name.startswith("chronosmatch_test_"):
        client.drop_database(database_name)
    client.close()
