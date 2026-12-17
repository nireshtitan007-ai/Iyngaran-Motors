"""Pytest configuration and isolated async database fixture (real MongoDB if TEST_MONGODB_URI is set, else in-memory async test double)."""

import copy
import os
import re
from typing import Any

import pytest
import pytest_asyncio
from bson import ObjectId
from httpx import ASGITransport, AsyncClient
from pymongo.errors import DuplicateKeyError

os.environ.setdefault("APP_ENV", "test")

from app.core.database import set_database_override  # noqa: E402
from app.main import create_app  # noqa: E402


def _get_nested(doc: dict[str, Any], dotted_key: str) -> Any:
    cur: Any = doc
    for part in dotted_key.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return None
        cur = cur[part]
    return cur


def _matches(doc: dict[str, Any], query: dict[str, Any]) -> bool:
    for key, expected in query.items():
        if key == "$and":
            if not all(_matches(doc, sub) for sub in expected):
                return False
            continue
        if key == "$or":
            if not any(_matches(doc, sub) for sub in expected):
                return False
            continue
        actual = _get_nested(doc, key)
        if isinstance(expected, dict):
            for op, val in expected.items():
                if op == "$in":
                    if isinstance(actual, list):
                        if not any(item in val for item in actual):
                            return False
                    elif actual not in val:
                        return False
                elif op == "$ne":
                    if actual == val:
                        return False
                elif op == "$gte":
                    if actual is None or actual < val:
                        return False
                elif op == "$lte":
                    if actual is None or actual > val:
                        return False
                elif op == "$type":
                    if val == "string" and not isinstance(actual, str):
                        return False
                elif op == "$regex":
                    flags = re.IGNORECASE if "i" in expected.get("$options", "") else 0
                    if not isinstance(actual, str) or not re.search(val, actual, flags):
                        return False
        else:
            if isinstance(actual, list) and not isinstance(expected, list):
                if expected not in actual:
                    return False
            elif actual != expected:
                return False
    return True


class _InsertOneResult:
    def __init__(self, inserted_id: ObjectId) -> None:
        self.inserted_id = inserted_id


class _InsertManyResult:
    def __init__(self, inserted_ids: list[ObjectId]) -> None:
        self.inserted_ids = inserted_ids


class _InMemoryCursor:
    def __init__(self, docs: list[dict[str, Any]]) -> None:
        self._docs = docs

    def sort(self, field: str, direction: int) -> "_InMemoryCursor":
        self._docs.sort(
            key=lambda d: (d.get(field) is None, d.get(field), str(d.get("_id", ""))),
            reverse=(direction == -1),
        )
        return self

    def limit(self, n: int) -> "_InMemoryCursor":
        self._docs = self._docs[:n]
        return self

    async def to_list(self, length: int | None = None) -> list[dict[str, Any]]:
        if length is None:
            return [copy.deepcopy(d) for d in self._docs]
        return [copy.deepcopy(d) for d in self._docs[:length]]


class InMemoryAsyncCollection:
    def __init__(self, name: str) -> None:
        self.name = name
        self._docs: list[dict[str, Any]] = []
        self._unique_specs: list[tuple[list[str], dict[str, Any] | None]] = []

    async def create_index(self, keys: list[tuple[str, int]], **kwargs: Any) -> str:
        if kwargs.get("unique"):
            fields = [k for k, _ in keys]
            self._unique_specs.append((fields, kwargs.get("partialFilterExpression")))
        return kwargs.get("name", "idx")

    def _check_uniques(self, candidate: dict[str, Any], exclude_id: ObjectId | None = None) -> None:
        for fields, partial in self._unique_specs:
            if partial and not _matches(candidate, partial):
                continue
            key_vals = tuple(_get_nested(candidate, f) for f in fields)
            for existing in self._docs:
                if exclude_id is not None and existing["_id"] == exclude_id:
                    continue
                if partial and not _matches(existing, partial):
                    continue
                if tuple(_get_nested(existing, f) for f in fields) == key_vals:
                    raise DuplicateKeyError(f"Duplicate key on {fields}")

    async def find_one(self, query: dict[str, Any], session: Any = None) -> dict[str, Any] | None:
        for doc in self._docs:
            if _matches(doc, query):
                return copy.deepcopy(doc)
        return None

    def find(self, query: dict[str, Any], session: Any = None) -> _InMemoryCursor:
        matched = [copy.deepcopy(d) for d in self._docs if _matches(d, query)]
        return _InMemoryCursor(matched)

    async def count_documents(self, query: dict[str, Any], session: Any = None) -> int:
        return sum(1 for d in self._docs if _matches(d, query))

    async def insert_one(self, doc: dict[str, Any], session: Any = None) -> _InsertOneResult:
        item = copy.deepcopy(doc)
        if "_id" not in item or item["_id"] is None:
            item["_id"] = ObjectId()
        self._check_uniques(item)
        self._docs.append(item)
        return _InsertOneResult(item["_id"])

    async def insert_many(self, docs: list[dict[str, Any]], session: Any = None) -> _InsertManyResult:
        ids: list[ObjectId] = []
        for d in docs:
            res = await self.insert_one(d, session=session)
            ids.append(res.inserted_id)
        return _InsertManyResult(ids)

    async def update_one(
        self, query: dict[str, Any], update: dict[str, Any], session: Any = None
    ) -> None:
        for doc in self._docs:
            if _matches(doc, query):
                if "$set" in update:
                    candidate = copy.deepcopy(doc)
                    candidate.update(copy.deepcopy(update["$set"]))
                    self._check_uniques(candidate, exclude_id=doc["_id"])
                    doc.update(copy.deepcopy(update["$set"]))
                return

    async def update_many(
        self, query: dict[str, Any], update: dict[str, Any], session: Any = None
    ) -> None:
        for doc in self._docs:
            if _matches(doc, query) and "$set" in update:
                doc.update(copy.deepcopy(update["$set"]))

    async def find_one_and_update(
        self,
        query: dict[str, Any],
        update: dict[str, Any],
        return_document: bool = False,
        session: Any = None,
    ) -> dict[str, Any] | None:
        for doc in self._docs:
            if _matches(doc, query):
                before = copy.deepcopy(doc)
                if "$set" in update:
                    candidate = copy.deepcopy(doc)
                    candidate.update(copy.deepcopy(update["$set"]))
                    self._check_uniques(candidate, exclude_id=doc["_id"])
                    doc.update(copy.deepcopy(update["$set"]))
                return copy.deepcopy(doc) if return_document else before
        return None


class InMemoryAsyncDatabase:
    def __init__(self) -> None:
        self._collections: dict[str, InMemoryAsyncCollection] = {}

    def __getitem__(self, name: str) -> InMemoryAsyncCollection:
        if name not in self._collections:
            self._collections[name] = InMemoryAsyncCollection(name)
        return self._collections[name]


@pytest_asyncio.fixture
async def test_db() -> Any:
    from app.core.rate_limit import limiter

    limiter.reset()
    test_uri = os.environ.get("TEST_MONGODB_URI")
    if test_uri:
        from pymongo import AsyncMongoClient

        from app.core.database import (
            ensure_phase1_indexes,
            ensure_phase2_and_audit_indexes,
            ensure_phase3_indexes,
            ensure_phase4_indexes,
            ensure_phase5_6_indexes,
        )

        client = AsyncMongoClient(test_uri)
        db = client["iyngaran_motors_test"]
        for name in await db.list_collection_names():
            await db[name].drop()
        await ensure_phase1_indexes(db)
        await ensure_phase2_and_audit_indexes(db)
        await ensure_phase3_indexes(db)
        await ensure_phase4_indexes(db)
        await ensure_phase5_6_indexes(db)
        set_database_override(db)
        yield db
        for name in await db.list_collection_names():
            await db[name].drop()
        await client.close()
    else:
        from app.core.database import (
            ensure_phase1_indexes,
            ensure_phase2_and_audit_indexes,
            ensure_phase3_indexes,
            ensure_phase4_indexes,
            ensure_phase5_6_indexes,
        )

        db = InMemoryAsyncDatabase()
        await ensure_phase1_indexes(db)  # type: ignore[arg-type]
        await ensure_phase2_and_audit_indexes(db)  # type: ignore[arg-type]
        await ensure_phase3_indexes(db)  # type: ignore[arg-type]
        await ensure_phase4_indexes(db)  # type: ignore[arg-type]
        await ensure_phase5_6_indexes(db)  # type: ignore[arg-type]
        set_database_override(db)
        yield db


@pytest_asyncio.fixture
async def client(test_db: Any) -> AsyncClient:
    app = create_app()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
        yield ac
