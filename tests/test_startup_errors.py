import pytest
from fastapi.testclient import TestClient

from app.storage import MongoRepository
from app.web import create_app


def test_api_start_with_mongodb_down_explains_what_to_do():
    # Port 1 is never a MongoDB server, so the connection is refused quickly.
    repository = MongoRepository(
        "mongodb://127.0.0.1:1", "chronosmatch_startup_check", server_selection_timeout_ms=300
    )
    application = create_app(repository=repository, supported_symbols={"DEMO"})

    with pytest.raises(RuntimeError, match="cannot reach MongoDB"):
        with TestClient(application):
            pass
