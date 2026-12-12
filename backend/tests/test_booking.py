"""Booking through the staff API: no double booking, and tenant isolation.

mongomock cannot prove the unique-index race protection; check that against real MongoDB.
"""
from datetime import date, timedelta

from tests.helpers import auth_header, configure_business, register_user


async def test_booking_is_exclusive_and_isolated(client, db):
    tokens = await register_user(client, "owner@acme.com")
    await configure_business(client, tokens)
    business = await db.businesses.find_one()
    day = date.today() + timedelta(days=3)
    if day.weekday() == 6:  # closed on Sunday
        day += timedelta(days=1)
    body = {"service_id": business["services"][0]["id"], "date": day.isoformat(),
            "time": "10:00", "name": "Ravi", "phone": "+919876543210"}
    headers = auth_header(tokens)

    first = await client.post("/appointments", headers=headers, json=body)
    assert first.status_code == 201, first.text
    again = await client.post("/appointments", headers=headers, json=body)
    assert again.status_code == 409

    other = auth_header(await register_user(client, "x@other.com"))
    url = f"/appointments/{first.json()['id']}/cancel"
    assert (await client.post(url, headers=other)).status_code == 404
    assert (await client.post(url, headers=headers)).status_code == 204
    assert (await client.post("/appointments", headers=headers, json=body)).status_code == 201
