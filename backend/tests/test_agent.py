"""Agent and tool tests with a scripted model (no Ollama needed)."""
import pytest
from langchain_core.messages import AIMessage

from app.main import app
from app.modules.agents.graph import get_llm
from tests.helpers import auth_header, configure_business, register_user

pytestmark = pytest.mark.asyncio


class ScriptedModel:
    def __init__(self, *replies):
        self.replies = list(replies)

    def bind_tools(self, tools):
        return self

    async def ainvoke(self, messages):
        return self.replies.pop(0)


def call(tool_name, /, **args):
    return AIMessage(content="", tool_calls=[{"name": tool_name, "args": args, "id": tool_name}])


async def setup(client, email):
    tokens = await register_user(client, email)
    await configure_business(client, tokens)
    headers = auth_header(tokens)
    await client.post("/receptionist", headers=headers, json={"name": "Asha"})
    started = await client.post("/agent/test/sessions", headers=headers)
    assert started.status_code == 201, started.text
    return headers, f"/agent/test/sessions/{started.json()['session_id']}/messages"


async def test_lead_is_saved_and_isolated(client):
    headers, url = await setup(client, "a@acme.com")
    model = ScriptedModel(
        call("collect_customer_details", name="Ravi", phone="98765 43210"),
        call("create_lead", interest="Wants a consultation"),
        AIMessage(content="Our staff will call you."),
    )
    app.dependency_overrides[get_llm] = lambda: model
    resp = await client.post(url, headers=headers, json={"text": "I am Ravi, 9876543210"})
    assert resp.status_code == 200, resp.text
    leads = (await client.get("/leads", headers=headers)).json()
    assert [lead["phone"] for lead in leads] == ["+919876543210"]

    other_headers, _ = await setup(client, "b@other.com")
    assert (await client.get("/leads", headers=other_headers)).json() == []
    stolen = await client.post(url, headers=other_headers, json={"text": "hi"})
    assert stolen.status_code == 404


async def test_end_call_closes_session(client):
    headers, url = await setup(client, "c@acme.com")
    model = ScriptedModel(call("end_call"), AIMessage(content="Goodbye."))
    app.dependency_overrides[get_llm] = lambda: model
    resp = await client.post(url, headers=headers, json={"text": "bye"})
    assert resp.json()["ended"] is True
    assert (await client.post(url, headers=headers, json={"text": "hi"})).status_code == 409


async def test_tool_loop_is_limited(client):
    headers, url = await setup(client, "d@acme.com")
    model = ScriptedModel(*[call("get_services") for _ in range(10)])
    app.dependency_overrides[get_llm] = lambda: model
    resp = await client.post(url, headers=headers, json={"text": "services?"})
    assert resp.status_code == 200
    assert resp.json()["reply"]
    assert len(model.replies) == 3  # 6 tool rounds + 1 final model call used
