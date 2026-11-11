from typing import TypedDict

from langchain.tools import tool
from langchain_core.documents import Document
from langchain_core.prompts import ChatPromptTemplate
from langgraph.graph import END, START, StateGraph
from langsmith import tracing_context
from pydantic import JsonValue

from .grid_transport import MCPAdapter
from .grid_domain import LIVE_PROTOCOL_VERSION
from .grid_models import AppError


class GridState(TypedDict):
    evidence: dict[str, dict[str, JsonValue]]
    steps: list[str]
    result: dict[str, JsonValue]


class GridOperationsAgent:
    """Fixed, evidence-first workflow; no dispatch, switching or control actions."""

    def __init__(self, adapter: MCPAdapter):
        self.adapter = adapter

    async def run(self, actor: str, workspace: str, asset_id: str, operation: str,
                  request_id: str, question: str, trace: str) -> dict:
        async with self.adapter.connect(actor, workspace) as client:
            await client.get_prompt("grid_event_triage", {"asset_id": asset_id, "workspace_id": workspace})

            @tool
            async def grid_read_tool(name: str, arguments: dict[str, JsonValue]) -> dict[str, JsonValue]:
                """Invoke a registered read-only grid capability through authenticated Streamable HTTP."""
                if name not in {"asset_status", "outage_lookup", "routed_diagnostics", "maintenance_windows"}:
                    raise AppError("permission_denied", "The grid workflow cannot invoke unregistered capabilities.", 403)
                return await self.adapter.invoke(client, actor, workspace, request_id, name, arguments, trace)

            stages = [("asset_context", "asset_status"), ("outage_context", "outage_lookup")]
            if operation in {"diagnostics", "outage"}:
                stages.append(("diagnostic_context", "routed_diagnostics"))
            if operation == "maintenance":
                stages.append(("maintenance_context", "maintenance_windows"))
            graph = StateGraph(GridState)
            previous = START
            for stage, capability in stages:
                async def read_stage(state, current=stage, name=capability):
                    response = await grid_read_tool.ainvoke({"name": name, "arguments": {"asset_id": asset_id}})
                    return {"evidence": {**state["evidence"], name: response}, "steps": [*state["steps"], current]}
                graph.add_node(stage, read_stage)
                graph.add_edge(previous, stage)
                previous = stage

            def compose(state):
                evidence = state["evidence"]
                documents = [Document(page_content=str(value), metadata={"capability": name})
                             for name, value in evidence.items()]
                prompt = ChatPromptTemplate.from_messages([
                    ("system", "Use synthetic grid evidence only. Do not issue switching, dispatch or safety instructions."),
                    ("human", "Summarize {operation} context for asset {asset_id}. Operator question: {question}"),
                ])
                formatted = prompt.invoke({"operation": operation, "asset_id": asset_id, "question": question})
                if len(formatted.to_messages()) != 2 or not documents:
                    raise AppError("provider_contract", "Grid evidence context is incomplete.", 502)
                return {"result": {"asset_id": asset_id, "operation": operation, "evidence": evidence,
                                   "workflow_steps": [*state["steps"], "compose_grid_summary"],
                                   "protocol_version": LIVE_PROTOCOL_VERSION,
                                   "limitations": "Synthetic grid context only. This result is not a switching instruction, outage dispatch or safety determination."}}

            graph.add_node("compose_grid_summary", compose)
            graph.add_edge(previous, "compose_grid_summary")
            graph.add_edge("compose_grid_summary", END)
            with tracing_context(enabled=False):
                result = await graph.compile().ainvoke({"evidence": {}, "steps": [], "result": {}}, config={"recursion_limit": 8})
            return result["result"]
