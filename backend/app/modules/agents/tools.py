"""Business tools the agent may call.

The model only chooses a tool and its arguments. Arguments are validated with Pydantic,
and the organization and session come from the server, never from the model.
"""
from pydantic import BaseModel, EmailStr, Field, ValidationError, field_validator

from app.core.security import utcnow
from app.core.tenant import TenantCollection
from app.core.text import MIN_RELEVANCE, keywords, relevance
from app.core.validators import normalize_phone
from app.modules.agents.booking_tools import BOOKING_TOOLS
from app.modules.notifications import service as notifications
from app.modules.knowledge_base import store as knowledge

DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


class NoArgs(BaseModel):
    pass


class SearchArgs(BaseModel):
    query: str = Field(min_length=2, max_length=300)


class DetailsArgs(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=100)
    phone: str | None = Field(None, max_length=30)
    email: EmailStr | None = None
    whatsapp_opt_in: bool | None = Field(
        None, description="True only if the caller explicitly agreed to WhatsApp messages.")

    @field_validator("phone")
    @classmethod
    def valid_phone(cls, value):
        return normalize_phone(value) if value else None


class LeadArgs(BaseModel):
    interest: str = Field(min_length=2, max_length=500)
    service: str = Field("", max_length=100)


class ReasonArgs(BaseModel):
    reason: str = Field(min_length=2, max_length=300)


class ToolContext:
    def __init__(self, db, org_id, session_id, business, receptionist, state):
        self.db, self.org_id, self.session_id = db, org_id, session_id
        self.business, self.receptionist = business, receptionist
        self.state = state  # {"details": {}, "ended": bool, "escalated": bool}
        self.actions: list[str] = []  # tools that succeeded this turn (for call records)


def _search(passages: list[str], query: str) -> dict:
    words = keywords(query)
    scored = sorted(((relevance(words, p), p) for p in passages), reverse=True)
    found = [p for score, p in scored if score >= MIN_RELEVANCE][:3]
    return {"found": bool(found), "results": found}


def _faq_passages(ctx) -> list[str]:
    return [f"Q: {f['question']} A: {f['answer']}" for f in ctx.receptionist.get("faqs", [])]


def _service_list(ctx) -> list[dict]:
    keys = ("name", "description", "duration_minutes", "price", "currency")
    return [{k: s.get(k) for k in keys} for s in ctx.business.get("services", [])]


async def search_faq(ctx, args: SearchArgs):
    return _search(_faq_passages(ctx), args.query)


async def search_business_information(ctx, args: SearchArgs):
    b = ctx.business
    address = ", ".join(v for v in b.get("address", {}).values() if v)
    contact = ", ".join(f"{k}: {v}" for k, v in b.get("contact", {}).items() if v)
    passages = [b.get("description", ""), f"Address location: {address}", f"Contact: {contact}"]
    passages += [f"Service: {s['name']}. {s['description'] or ''} price: {s['price']}" for s in _service_list(ctx)]
    result = _search([p for p in passages if p] + _faq_passages(ctx), args.query)
    documents = await knowledge.search(str(ctx.org_id), args.query)
    return {"found": result["found"] or bool(documents), "results": result["results"],
            "documents": documents}


async def get_business_hours(ctx, args: NoArgs):
    rules = ctx.business.get("booking_rules", {})
    hours = {
        DAYS[d["day"]]: [f"{i['start']}-{i['end']}" for i in d["intervals"]] or "closed"
        for d in ctx.business.get("operating_hours", [])
    }
    return {"timezone": ctx.business.get("timezone"), "hours": hours,
            "holidays": rules.get("holidays", [])}


async def get_services(ctx, args: NoArgs):
    return {"services": _service_list(ctx)}


async def collect_customer_details(ctx, args: DetailsArgs):
    ctx.state["details"].update(args.model_dump(exclude_none=True))
    return {"saved": ctx.state["details"]}


async def create_lead(ctx, args: LeadArgs):
    details = ctx.state["details"]
    missing = [k for k in ("name", "phone") if not details.get(k)]
    if missing:
        return {"created": False, "missing": missing}
    col = TenantCollection(ctx.db.leads, ctx.org_id)
    fields = {"name": details["name"], "phone": details["phone"], "email": details.get("email"),
              "interest": args.interest, "service_requested": args.service, "updated_at": utcnow()}
    # One lead per conversation, so a repeated call or retry cannot duplicate it.
    if await col.find_one({"session_id": ctx.session_id}):
        await col.update_one({"session_id": ctx.session_id}, {"$set": fields})
    else:
        await col.insert_one({**fields, "session_id": ctx.session_id, "source": "test_chat",
                              "status": "new", "created_at": utcnow()})
    await notifications.owner_alert(
        ctx.db, ctx.org_id, "lead_alerts", str(ctx.session_id), "New lead",
        f"{details['name']} ({details['phone']}): {args.interest}")
    return {"created": await col.find_one({"session_id": ctx.session_id}) is not None}


async def transfer_to_human(ctx, args: ReasonArgs):
    ctx.state["escalated"] = True
    return {"transferred": False, "flagged_for_staff": True,
            "note": "Live transfer is not available. Offer to take details for a callback."}


async def end_call(ctx, args: NoArgs):
    ctx.state["ended"] = True
    return {"ended": True}


async def send_confirmation(ctx, args: NoArgs):
    queued = await TenantCollection(ctx.db.appointments, ctx.org_id).find_one(
        {"session_id": ctx.session_id, "status": "booked"})
    return {"sent": False, "booking_exists": queued is not None,
            "note": "Confirmations are queued automatically if the caller gave an email or "
                    "agreed to WhatsApp. Do not say one was sent."}


TOOLS = {
    "search_business_information": (search_business_information, SearchArgs, "Search the business profile, services, FAQs and uploaded documents."),
    "search_faq": (search_faq, SearchArgs, "Search the owner's FAQs."),
    "get_business_hours": (get_business_hours, NoArgs, "Get opening hours and holidays."),
    "get_services": (get_services, NoArgs, "List services with prices and durations."),
    "collect_customer_details": (collect_customer_details, DetailsArgs, "Save the caller's name, phone or email as soon as they give it."),
    "create_lead": (create_lead, LeadArgs, "Record the caller's interest for staff follow-up. Needs saved name and phone."),
    "transfer_to_human": (transfer_to_human, ReasonArgs, "Use when the caller asks for a person or you cannot help."),
    "end_call": (end_call, NoArgs, "End the conversation after the caller says goodbye."),
    "send_confirmation": (send_confirmation, NoArgs, "Explain how booking confirmations are delivered."),
    **BOOKING_TOOLS,
}


def tool_schemas() -> list[dict]:
    return [
        {"type": "function", "function": {"name": name, "description": desc,
                                          "parameters": model.model_json_schema()}}
        for name, (_, model, desc) in TOOLS.items()
    ]


async def run_tool(ctx: ToolContext, name: str, raw_args: dict) -> dict:
    if name not in TOOLS:
        return {"error": "Unknown tool"}
    handler, model, _ = TOOLS[name]
    try:
        args = model.model_validate(raw_args or {})
    except ValidationError as exc:
        return {"error": "Invalid arguments", "fields": [str(e["loc"][0]) for e in exc.errors() if e["loc"]]}
    result = await handler(ctx, args)
    if "error" not in result and result.get("done", True) and result.get("created", True):
        ctx.actions.append(name)
    return result
