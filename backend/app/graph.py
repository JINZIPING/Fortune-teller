from typing import TypedDict

from langgraph.graph import END, StateGraph

from app.knowledge import load_knowledge
from app.schemas import Advice, Finding, ReadingRequest, ReadingResponse, ValidationIssue


class FortuneState(TypedDict, total=False):
    request: ReadingRequest
    knowledge_version: str
    input_issues: list[ValidationIssue]
    approved_findings: list[Finding]
    advice: list[Advice]
    response: ReadingResponse


def input_checker(state: FortuneState) -> FortuneState:
    request = state["request"]
    issues: list[ValidationIssue] = []

    categories = {event.category for event in request.known_events if event.category}
    if len(request.known_events) < 3:
        issues.append(ValidationIssue(field="known_events", message="已知人生事件至少需要 3 条"))
    if len(categories) < 2:
        issues.append(ValidationIssue(field="known_events", message="已知人生事件需要跨至少 2 个类别"))
    if request.paradigm != "dual" and request.primary_axis != request.paradigm:
        issues.append(ValidationIssue(field="primary_axis", message="单范式模式下主轴必须与本次主轴一致"))

    return {**state, "input_issues": issues}


def route_after_input(state: FortuneState) -> str:
    return "request_more_input" if state.get("input_issues") else "chart_builder"


def request_more_input(state: FortuneState) -> FortuneState:
    return {
        **state,
        "response": ReadingResponse(
            status="needs_input",
            message="输入区信息不完整或不一致，请补充后再生成分析。",
            knowledge_version=state["knowledge_version"],
            input_issues=state.get("input_issues", []),
        ),
    }


def chart_builder(state: FortuneState) -> FortuneState:
    return state


def chart_validator(state: FortuneState) -> FortuneState:
    return state


def route_by_mode(state: FortuneState) -> str:
    request = state["request"]
    if request.paradigm == "blind":
        return "blind_reasoner"
    if request.paradigm == "dual":
        return "dual_reasoner"
    return "ziping_reasoner"


def ziping_reasoner(state: FortuneState) -> FortuneState:
    return {
        **state,
        "approved_findings": [
            Finding(
                category="系统验证",
                claim="后端 LangGraph 子平分支已跑通；真实命理推理节点待接入 DeepSeek。",
                paradigm="ziping",
                role="primary",
                confidence="low",
                chart_evidence=["MVP 尚未接入排盘结果"],
                source_sections=["模块 6.1", "模块 6.2"],
                known_event_evidence=[],
            )
        ],
    }


def blind_reasoner(state: FortuneState) -> FortuneState:
    return {
        **state,
        "approved_findings": [
            Finding(
                category="系统验证",
                claim="后端 LangGraph 盲派分支已跑通；真实命理推理节点待接入 DeepSeek。",
                paradigm="blind",
                role="primary",
                confidence="low",
                chart_evidence=["MVP 尚未接入排盘结果"],
                source_sections=["模块 6.1", "模块 6.2"],
                known_event_evidence=[],
            )
        ],
    }


def dual_reasoner(state: FortuneState) -> FortuneState:
    primary_axis = state["request"].primary_axis
    secondary_axis = "blind" if primary_axis == "ziping" else "ziping"
    return {
        **state,
        "approved_findings": [
            Finding(
                category="系统验证",
                claim="后端 LangGraph 双范式编排已跑通；两个真实推理分支待接入 DeepSeek。",
                paradigm=primary_axis,
                role="primary",
                confidence="low",
                chart_evidence=["MVP 尚未接入排盘结果"],
                source_sections=["模块 4", "模块 6.2"],
                known_event_evidence=[],
            ),
            Finding(
                category="次要交叉·非主轴",
                claim="次要范式结果已保留为带标签交叉，不静默覆盖主轴。",
                paradigm=secondary_axis,
                role="secondary",
                confidence="low",
                chart_evidence=["MVP 尚未接入排盘结果"],
                source_sections=["模块 4"],
                known_event_evidence=[],
            ),
        ],
    }


def cross_validator(state: FortuneState) -> FortuneState:
    return state


def advisor(state: FortuneState) -> FortuneState:
    return {
        **state,
        "advice": [
            Advice(
                advice="当前返回用于验证后端链路，不构成真实命理解读。接入排盘和 LLM 后再开放正式报告。",
                finding_refs=["系统验证"],
            )
        ],
    }


def quality_guard(state: FortuneState) -> FortuneState:
    return state


def report_formatter(state: FortuneState) -> FortuneState:
    request = state["request"]
    findings = state.get("approved_findings", [])
    advice = state.get("advice", [])
    return {
        **state,
        "response": ReadingResponse(
            status="completed",
            message="后端 LangGraph 链路已完成最小验证。",
            knowledge_version=state["knowledge_version"],
            primary_axis=request.primary_axis,
            approved_findings=findings,
            advice=advice,
            final_report={
                "primary_axis": request.primary_axis,
                "summary": "这是最小可运行后端返回，用于验证 API、schema、LangGraph 路由和前端联通。",
                "findings": [finding.model_dump() for finding in findings],
                "advice": [item.model_dump() for item in advice],
                "quality": {"score": "MVP placeholder"},
            },
        ),
    }


def build_graph():
    workflow = StateGraph(FortuneState)
    workflow.add_node("input_checker", input_checker)
    workflow.add_node("request_more_input", request_more_input)
    workflow.add_node("chart_builder", chart_builder)
    workflow.add_node("chart_validator", chart_validator)
    workflow.add_node("ziping_reasoner", ziping_reasoner)
    workflow.add_node("blind_reasoner", blind_reasoner)
    workflow.add_node("dual_reasoner", dual_reasoner)
    workflow.add_node("cross_validator", cross_validator)
    workflow.add_node("advisor", advisor)
    workflow.add_node("quality_guard", quality_guard)
    workflow.add_node("report_formatter", report_formatter)

    workflow.set_entry_point("input_checker")
    workflow.add_conditional_edges(
        "input_checker",
        route_after_input,
        {"request_more_input": "request_more_input", "chart_builder": "chart_builder"},
    )
    workflow.add_edge("request_more_input", END)
    workflow.add_edge("chart_builder", "chart_validator")
    workflow.add_conditional_edges(
        "chart_validator",
        route_by_mode,
        {
            "ziping_reasoner": "ziping_reasoner",
            "blind_reasoner": "blind_reasoner",
            "dual_reasoner": "dual_reasoner",
        },
    )
    workflow.add_edge("ziping_reasoner", "cross_validator")
    workflow.add_edge("blind_reasoner", "cross_validator")
    workflow.add_edge("dual_reasoner", "cross_validator")
    workflow.add_edge("cross_validator", "advisor")
    workflow.add_edge("advisor", "quality_guard")
    workflow.add_edge("quality_guard", "report_formatter")
    workflow.add_edge("report_formatter", END)
    return workflow.compile()


graph = build_graph()


def run_reading(request: ReadingRequest) -> ReadingResponse:
    knowledge = load_knowledge()
    result = graph.invoke({"request": request, "knowledge_version": knowledge.content_hash})
    return result["response"]
