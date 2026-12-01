from unittest.mock import Mock

import pytest
from sqlalchemy import create_engine, event, text
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.orm import sessionmaker

from carat_backend.services.products import ProductService
from carat_backend.storage.database import create_session_factory
from carat_backend.storage.object_store import PhotoObjectStore


def test_query_errors_hide_card_values(database_url: str) -> None:
    session_factory = create_session_factory(database_url)
    private_value = "Private product name"

    with pytest.raises(ProgrammingError) as error, session_factory.begin() as session:
        session.execute(text("SELECT :value FROM missing_test_table"), {"value": private_value})

    assert private_value not in str(error.value)


def test_product_snapshot_is_consistent_during_an_edit(database_url: str) -> None:
    store = Mock(spec=PhotoObjectStore)
    writer = ProductService(create_session_factory(database_url), store)
    before = writer.create({"fullName": "Before"})

    def edit_after_first_read(*args: object) -> None:
        writer.update(before.id, {"fullName": "After"})

    engine = create_engine(database_url)
    event.listen(engine, "after_cursor_execute", edit_after_first_read, once=True)
    reader = ProductService(sessionmaker(engine, expire_on_commit=False), store)

    assert reader.get(before.id) == before
    assert writer.get(before.id).attributes["fullName"] == "After"
