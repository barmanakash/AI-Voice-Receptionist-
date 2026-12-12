"""LangGraph loop: model -> validated tools -> model, with a hard iteration limit."""
import json
from typing import Annotated, TypedDict

from langchain_core.messages import ToolMessage
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages

from app.core.config import get_settings
from app.modules.agents.tools import ToolContext, run_tool, tool_schemas


class AgentState(TypedDict):
    messages: Annotated[list, add_messages]
    steps: int


def get_llm():
    """FastAPI dependency. Tests override it with a scripted model."""
    from langchain_ollama import ChatOllama

    settings = get_settings()
    if settings.llm_provider != "ollama":
        raise RuntimeError(f"Unsupported LLM_PROVIDER: {settings.llm_provider}")
    return ChatOllama(model=settings.llm_model, base_url=settings.ollama_base_url,
                      temperature=0.2, client_kwargs={"timeout": settings.llm_timeout_seconds})


async def run_agent(llm, ctx: ToolContext, messages: list) -> str:
    """Returns the reply text, or "" if the model produced none within the limit."""
    limit = get_settings().agent_max_tool_iterations
    model = llm.bind_tools(tool_schemas())

    async def agent(state: AgentState):
        return {"messages": [await model.ainvoke(state["messages"])]}

    async def tools(state: AgentState):
        results = []
        for call in state["messages"][-1].tool_calls:
            output = await run_tool(ctx, call["name"], call["args"])
            results.append(ToolMessage(json.dumps(output, ensure_ascii=False, default=str),
                                       tool_call_id=call["id"]))
        return {"messages": results, "steps": state["steps"] + 1}

    def route(state: AgentState):
        wants_tool = getattr(state["messages"][-1], "tool_calls", None)
        return "tools" if wants_tool and state["steps"] < limit else END

    graph = StateGraph(AgentState)
    graph.add_node("agent", agent)
    graph.add_node("tools", tools)
    graph.add_edge(START, "agent")
    graph.add_conditional_edges("agent", route)
    graph.add_edge("tools", "agent")
    result = await graph.compile().ainvoke(
        {"messages": messages, "steps": 0}, {"recursion_limit": limit * 2 + 5}
    )
    last = result["messages"][-1]
    if getattr(last, "tool_calls", None) or not isinstance(last.content, str):
        return ""
    return last.content.strip()
