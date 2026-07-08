from typing import TypedDict

from langgraph.graph import END, StateGraph

from app.chart import build_and_validate_charts
from app.geo import resolve_reference_longitude
from app.knowledge import load_knowledge
from app.schemas import Advice, ChartCheck, ChartContext, Finding, ReadingRequest, ReadingResponse, ValidationIssue


class FortuneState(TypedDict, total=False):
    request: ReadingRequest
    knowledge_version: str
    input_issues: list[ValidationIssue]
    chart_contexts: dict[str, ChartContext]
    chart_checks: dict[str, ChartCheck]
    chart_issues: list[ValidationIssue]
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
    if (
        request.paradigm in ("ziping", "dual")
        and request.birth_longitude is None
        and resolve_reference_longitude(request.birthplace) is None
    ):
        issues.append(ValidationIssue(field="birthplace", message="请选择中国省份/地区，以便自动取参考经度校正真太阳时"))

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
    try:
        built = build_and_validate_charts(state["request"])
    except ValueError as exc:
        return {
            **state,
            "chart_issues": [ValidationIssue(field="birth_datetime", message=str(exc))],
            "chart_contexts": {},
            "chart_checks": {},
        }
    return {
        **state,
        "chart_contexts": {key: value.context for key, value in built.items()},
        "chart_checks": {key: value.check for key, value in built.items()},
        "chart_issues": [],
    }


def chart_validator(state: FortuneState) -> FortuneState:
    issues = list(state.get("chart_issues", []))
    for key, check in state.get("chart_checks", {}).items():
        if not check.passed:
            issues.append(ValidationIssue(field=f"chart_checks.{key}", message="干支正确性验算未通过"))
    return {**state, "chart_issues": issues}


def route_after_chart_validation(state: FortuneState) -> str:
    return "chart_error" if state.get("chart_issues") else "route_by_mode"


def chart_error(state: FortuneState) -> FortuneState:
    return {
        **state,
        "response": ReadingResponse(
            status="chart_failed",
            message="排盘或干支正确性验算失败；不进入命理推理。",
            knowledge_version=state["knowledge_version"],
            primary_axis=state["request"].primary_axis,
            input_issues=state.get("chart_issues", []),
            chart_contexts=state.get("chart_contexts", {}),
            chart_checks=state.get("chart_checks", {}),
        ),
    }


def route_by_mode_node(state: FortuneState) -> FortuneState:
    return state


def route_by_mode(state: FortuneState) -> str:
    request = state["request"]
    if request.paradigm == "blind":
        return "blind_reasoner"
    if request.paradigm == "dual":
        return "dual_reasoner"
    return "ziping_reasoner"


def ziping_reasoner(state: FortuneState) -> FortuneState:
    chart = state["chart_contexts"]["ziping"].chart
    return {
        **state,
        "approved_findings": [
            Finding(
                category="排盘地基",
                claim=f"子平真太阳时排盘已完成：{chart.pillars}。正式命理推理节点待接入 DeepSeek。",
                paradigm="ziping",
                role="primary",
                confidence="low",
                chart_evidence=[chart.pillars],
                source_sections=["模块 1.3", "模块 1.4", "模块 6.2"],
                known_event_evidence=[],
            )
        ],
    }


def blind_reasoner(state: FortuneState) -> FortuneState:
    chart = state["chart_contexts"]["blind"].chart
    return {
        **state,
        "approved_findings": [
            Finding(
                category="排盘地基",
                claim=f"盲派钟表时间排盘已完成：{chart.pillars}。正式命理推理节点待接入 DeepSeek。",
                paradigm="blind",
                role="primary",
                confidence="low",
                chart_evidence=[chart.pillars],
                source_sections=["模块 1.3", "模块 1.4", "模块 6.2"],
                known_event_evidence=[],
            )
        ],
    }


def dual_reasoner(state: FortuneState) -> FortuneState:
    primary_axis = state["request"].primary_axis
    secondary_axis = "blind" if primary_axis == "ziping" else "ziping"
    primary_chart = state["chart_contexts"][primary_axis].chart
    secondary_chart = state["chart_contexts"][secondary_axis].chart
    return {
        **state,
        "approved_findings": [
            Finding(
                category="排盘地基",
                claim=f"双范式排盘已完成；主轴 {primary_axis} 盘为：{primary_chart.pillars}。正式命理推理节点待接入 DeepSeek。",
                paradigm=primary_axis,
                role="primary",
                confidence="low",
                chart_evidence=[primary_chart.pillars],
                source_sections=["模块 1.3", "模块 1.4", "模块 4", "模块 6.2"],
                known_event_evidence=[],
            ),
            Finding(
                category="次要交叉·非主轴",
                claim=f"次要范式 {secondary_axis} 盘已保留为带标签交叉：{secondary_chart.pillars}，不静默覆盖主轴。",
                paradigm=secondary_axis,
                role="secondary",
                confidence="low",
                chart_evidence=[secondary_chart.pillars],
                source_sections=["模块 1.3", "模块 4"],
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
                advice="当前已完成排盘地基验证，但不构成真实命理解读。接入 DeepSeek 推理后再开放正式报告。",
                finding_refs=["排盘地基"],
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
            chart_contexts=state.get("chart_contexts", {}),
            chart_checks=state.get("chart_checks", {}),
            approved_findings=findings,
            advice=advice,
            final_report={
                "primary_axis": request.primary_axis,
                "summary": "排盘与干支正确性验算已接入；正式 DeepSeek 命理推理仍待接入。",
                "charts": {key: value.model_dump() for key, value in state.get("chart_contexts", {}).items()},
                "chart_checks": {key: value.model_dump() for key, value in state.get("chart_checks", {}).items()},
                "findings": [finding.model_dump() for finding in findings],
                "advice": [item.model_dump() for item in advice],
                "quality": {"score": "chart-ready placeholder"},
            },
        ),
    }


def build_graph():
    workflow = StateGraph(FortuneState)
    workflow.add_node("input_checker", input_checker)
    workflow.add_node("request_more_input", request_more_input)
    workflow.add_node("chart_builder", chart_builder)
    workflow.add_node("chart_validator", chart_validator)
    workflow.add_node("chart_error", chart_error)
    workflow.add_node("route_by_mode", route_by_mode_node)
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
        route_after_chart_validation,
        {"chart_error": "chart_error", "route_by_mode": "route_by_mode"},
    )
    workflow.add_edge("chart_error", END)
    workflow.add_conditional_edges(
        "route_by_mode",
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
