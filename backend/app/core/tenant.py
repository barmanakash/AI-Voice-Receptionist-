"""Tenant-scoped collection wrapper.

Purpose: enforce tenant isolation at the data layer. Every future tenant module
(appointments, leads, calls, ...) must go through this wrapper so a query can never
forget the organization filter.

- organization_id is ALWAYS forced to the authenticated organization, even if the
  caller passes a different one in the filter.
- Updates that try to change organization_id are rejected.
"""
from typing import Any

from bson import ObjectId


class TenantCollection:
    def __init__(self, collection: Any, organization_id: ObjectId):
        self._collection = collection
        self._org = organization_id

    def _scope(self, filt: dict | None) -> dict:
        scoped = dict(filt or {})
        scoped["organization_id"] = self._org
        return scoped

    async def find_one(self, filt: dict | None = None) -> dict | None:
        return await self._collection.find_one(self._scope(filt))

    async def find_many(
        self, filt: dict | None = None, *, limit: int = 100, sort: list | None = None,
        skip: int = 0, projection: dict | None = None,
    ) -> list[dict]:
        """skip/projection are optional (pagination, leaving out big fields like transcripts)."""
        cursor = self._collection.find(self._scope(filt), projection)
        if sort:
            cursor = cursor.sort(sort)
        if skip:
            cursor = cursor.skip(skip)
        return await cursor.limit(limit).to_list(length=limit)

    async def count(self, filt: dict | None = None) -> int:
        return await self._collection.count_documents(self._scope(filt))

    async def insert_one(self, document: dict) -> ObjectId:
        doc = dict(document)
        doc["organization_id"] = self._org
        result = await self._collection.insert_one(doc)
        return result.inserted_id

    async def update_one(self, filt: dict, update: dict) -> int:
        for operator_body in update.values():
            if isinstance(operator_body, dict) and "organization_id" in operator_body:
                raise ValueError("organization_id cannot be modified")
        result = await self._collection.update_one(self._scope(filt), update)
        return result.modified_count

    async def delete_one(self, filt: dict) -> int:
        result = await self._collection.delete_one(self._scope(filt))
        return result.deleted_count
