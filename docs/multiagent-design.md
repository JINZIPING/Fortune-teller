# 多智能体 LangGraph 设计

```text
start
  ↓
input_checker
  ├── incomplete ──→ request_more_input ──→ end
  ↓ valid
chart_builder
  ↓
chart_validator
  ├── invalid ─────→ chart_error ─────────→ end
  ↓ valid
route_by_mode
  ├── ziping ──────→ ziping_reasoner ─────┐
  ├── blind ───────→ blind_reasoner ──────┤
  └── dual ────────→ dual_reasoner ───────┤
                                           ↓
                                    cross_validator
                                           ↓
                                        advisor
                                           ↓
                                      quality_guard
                                      ├── fail first ──→ targeted_revision ─┐
                                      │                                     │
                                      │                      cross_validator ←┘
                                      │                             ↓
                                      │                          advisor
                                      │                             ↓
                                      │                       quality_guard
                                      ├── fail again ─→ quality_error ─→ end
                                      └── pass
                                           ↓
                                    report_formatter
                                           ↓
                                          end
```

## 目标

实现一个 LangGraph 工作流：基于已验证的【输入区】信息，按照
[`raw_data/fortune_info.md`](../raw_data/fortune_info.md) 生成结构化的中文命理分析报告。

图流程必须把共用地基里的排盘计算和两派判读分开，保持范式 A · 子平八字与范式 B · 盲派（清娟·道法自然）的方法边界，并通过“防火墙 + 质量控制”在结果返回用户前拦截不受支持或质量不足的输出。

## 设计原则

1. **确定性工作不是智能体。** 输入校验、历法计算、盘面校验、路由、评分计算和响应格式化都应是普通 Python 节点。
2. **每个推理智能体只负责一种方法。** 子平和盲派使用独立提示词、知识章节、状态字段和结构化输出。
3. **双模式是两次独立运行。** 不能用一个提示词把两个体系混在一起推理。
4. **每个结论都必须可审计。** 每条发现都要指回排盘里的具体一根字（子平）或一个象 / 位置（盲派），并标明来源章节、所属范式和置信度。
5. **重试必须有边界。** 质量失败最多触发一次有针对性的修订；第二次失败时返回受控错误，不进入循环。
6. **输入缺失时暂停推理。** 图流程必须请求缺失数据，不能推断或编造。

## 前端契约

静态 Astro 前端应直接对齐源文档 6.1 的【输入区】，不要另造一套产品字段。

表单至少包含：

- 【本次主轴】：子平八字 / 盲派（清娟·道法自然）/ 两派各跑一遍；
- 【命主信息】：性别、公历出生日期、出生时辰（24 小时制）、出生省份/地区、是否已校正真太阳时、当前年龄；
- 【已知人生事件】：至少 3 条，跨至少 2 个类别；
- 【本次想问的方向】：从十二类里选 1–3 个；
- 【具体问题 / 纠结】：可选；
- 【希望的分析深度】：轻问 / 建档。

前端只做字段完整性、数量和格式校验；排盘、干支正确性验算、方法论防火墙和质量控制都由后端图流程完成。结果页应按源文档 6.2 的【输出区】展示：本次主轴、排盘、命局总评、十二类位次、本次重点、rubric 自评和未覆盖问题。

## 模型选择

通过 DeepSeek 的 OpenAI-compatible API 调用模型：

| 节点 | 模型 |
|---|---|
| `ziping_reasoner` | 默认使用 `deepseek-v4-flash`；完整或困难解读使用 `deepseek-v4-pro` |
| `blind_reasoner` | 默认使用 `deepseek-v4-flash`；完整或困难解读使用 `deepseek-v4-pro` |
| `dual_reasoner` | 表示“两派各跑一遍”；独立运行两个推理智能体，自身不需要单独模型 |
| `cross_validator` | 双模式比较使用 `deepseek-v4-pro`；单模式检查可使用 Flash |
| `advisor` | `deepseek-v4-flash` |
| `quality_guard` | 以确定性检查为主；只有需要语义审查时才使用 Flash |

`input_checker`、`chart_builder`、`chart_validator`、`route_by_mode` 和
`report_formatter` 不应调用 LLM。模型 ID 应保持可配置，这样后续可以在不改图逻辑的情况下调整成本和质量。

## 节点职责

### `input_checker`

根据源文档 6.1 节，对请求做确定性校验。

检查内容包括：

- 本次主轴必须是 `ziping`、`blind` 或 `dual`；
- 性别、公历出生日期、出生时辰、出生省份/地区、是否已校正真太阳时、当前年龄必须存在；
- 至少有三个已知事件，并且覆盖至少两个类别；
- 本次想问的方向已选择一到三个；
- 日期、时间、省份/地区和枚举值结构合法。

MVP 阶段，未知出生时辰按输入不完整处理，因为源方法要求已验证的时柱。若后续增加局部解读，需要单独定义明确的策略和响应类型。

输出：

- 合法请求；或
- `needs_input`，包含机器可读的缺失/非法字段。

如果使用 LangGraph checkpointer，`request_more_input` 可以通过 interrupt 暂停，并在用户补充修正后恢复同一个线程。

### `chart_builder`

使用经过测试的历法代码或可信计算服务排盘。不得让 LLM 计算四柱。

职责：

- 按中国标准时间和省会/首府参考经度处理真太阳时修正；
- 应用所选时间策略；
- 计算四柱、藏干、十神映射、节气、大运和相关流年；
- 保留中间计算值，便于审计。

时间策略按模式决定：

- `ziping`：真太阳时；
- `blind`：按源方法默认使用北京时间；
- `dual`：为每种时间策略分别构建带标签的盘面上下文。只有当两种策略得到完全相同的四柱时，才复用同一份盘面。

结果应包含所用星历或历法数据的来源和版本。

### `chart_validator`

执行 1.4 节的四项强制校验：

1. 日柱锚点重算；
2. 年/月/日组合存在性；
3. 节气边界验证；
4. 用五鼠遁验证时干。

同时校验藏干、地支关系是否在白名单内，以及大运条目数量是否符合预期。盘面校验失败时，不能进入推理智能体。

### `route_by_mode`

只使用已验证的 `mode` 字段：

| 模式 | 目标节点 | 主轴 |
|---|---|---|
| `ziping` | `ziping_reasoner` | 子平 |
| `blind` | `blind_reasoner` | 盲派 |
| `dual` | `dual_reasoner` | 用户仍需选择哪个结果作为主轴 |

`dual` 对应源文档里的“两派各跑一遍”。双模式仍要求声明最终主轴，这样发生冲突时有确定性的解决规则。

### `ziping_reasoner`

接收：

- 已验证的子平盘面上下文；
- 用户问题和已知事件；
- 通用规则，以及知识源中的模块 2、4、5、6。

它按照 2.8 节的十步流程生成结构化发现。不得静默使用盲派规则作为最终判断。

### `blind_reasoner`

接收：

- 已验证的盲派盘面上下文；
- 用户问题和已知事件；
- 通用规则，以及知识源中的模块 3、4、5、6。

它按照 3.2 节的 0–8 路径推理。子平十神推理只能作为已标注的次要参考，不能作为主要依据。

### `dual_reasoner`

这是一个编排子图，不是第三个混合专家：

```text
dual_reasoner
  ├── isolated state copy ──→ ziping_reasoner ──┐
  └── isolated state copy ──→ blind_reasoner ───┤
                                                ↓
                                      collect_raw_results
```

两个分支可以并行运行。任何分支都不能看到另一分支的草稿。`collect_raw_results` 只保存两边结果，不合并、不排序、不改写。

### `cross_validator`

在生成建议前审计所有结果。

所有模式下，它都要：

- 验证每条发现是否指向盘面依据和来源章节；
- 检查置信度标签和不受支持的精确化表达；
- 根据源文档白名单检查地支关系；
- 检测结论与盘面数据之间的矛盾；
- 验证已知事件回测和明确反例；
- 确认没有越过主方法论的防火墙。

双模式下，它还要：

- 列出一致点，但不因此提高任何发现的置信度；
- 明确列出分歧；
- 检查每种方法内部是否自洽；
- 按声明的主轴解决最终立场；
- 将次要结果保留为 `次要交叉·非主轴`，不能作为静默依据。

它产出校验问题和一组已批准发现。它不创造新的命理判断。

### `advisor`

把已批准发现转化成实用、非指令式建议。每条建议必须引用至少一条已批准发现，且不得引入新的盘面解释。

它必须：

- 使用方向性语言，而不是编造概率；
- 避免确定性事件预测；
- 避免替用户做医疗、法律或财务决策；
- 说明输出是解释框架，不是事实预测。

### `quality_guard`

尽可能用确定性方式应用第 5 节评分规程和错误清单；只有语义检查才需要 LLM 审计。

通过条件：

- 总评分至少 9/12；
- 没有任何评分维度为 0；
- 没有未解决的盘面或方法论错误；
- 必要报告章节完整；
- 抽样发现都可追溯。

失败时，只把明确缺陷发回给对应的推理智能体或 advisor 做一次修订。如果修订后仍失败，图流程返回 `quality_failed`，保留内部诊断，但不返回解读内容。

### `report_formatter`

根据 6.2 节生成最终 API 响应和中文报告。它只格式化已批准状态，不调用模型，也不新增结论。

## 共享图状态

使用类型化 state，不在节点之间传递自由文本消息：

```python
class FortuneState(TypedDict):
    request_id: str
    knowledge_version: str
    request: ReadingRequest
    mode: Literal["ziping", "blind", "dual"]
    primary_axis: Literal["ziping", "blind"]

    input_issues: list[ValidationIssue]
    chart_contexts: dict[str, Chart]
    chart_checks: dict[str, ChartValidation]

    ziping_result: ReasoningResult | None
    blind_result: ReasoningResult | None
    approved_findings: list[Finding]
    cross_validation: CrossValidation | None
    advice: list[Advice]
    quality: QualityResult | None

    revision_count: int
    status: str
    errors: list[GraphError]
    final_report: ReadingResponse | None
```

关键输出单元是结构化 finding：

```python
class Finding(BaseModel):
    category: str
    claim: str
    paradigm: Literal["ziping", "blind"]
    role: Literal["primary", "secondary"]
    confidence: Literal["high", "medium", "low"]
    chart_evidence: list[str]
    source_sections: list[str]
    known_event_evidence: list[str]
```

模型响应应解析为 Pydantic model。无效的结构化输出属于节点失败，不能作为普通文本继续向下游传递。

## 知识边界

应用启动时加载并版本化 `fortune_info.md` 一次。每个节点只接收自己需要的章节：

| 节点 | 知识范围 |
|---|---|
| `input_checker` | 1.6, 1.7, 6.1 |
| `chart_builder` / `chart_validator` | module 1 |
| `ziping_reasoner` | modules 0, 1, 2, 4, 5, 6 |
| `blind_reasoner` | modules 0, 1, 3, 4, 5, 6 |
| `cross_validator` | modules 1, 4, 5 |
| `advisor` | 已批准发现，以及 modules 5 和 7 的边界规则 |

每次运行都把内容哈希记录为 `knowledge_version`。这样源文档变更后，报告仍可复现。

## 错误和 API 状态

| 状态 | 含义 | API 行为 |
|---|---|---|
| `needs_input` | 必需用户数据缺失或非法 | 返回字段级问题，或 interrupt 当前线程 |
| `chart_failed` | 盘面无法构建或校验失败 | 返回计算错误；不进入推理 |
| `reasoning_failed` | 推理智能体返回无效结构化输出 | 返回受控服务错误 |
| `quality_failed` | 一次修订后仍未通过质量控制 | 不返回解读，保留诊断 |
| `completed` | 所有检查通过 | 返回结构化报告 |

不要暴露提示词、堆栈跟踪、模型凭证或内部思维链。只暴露简洁的证据引用和校验摘要。

## 最小测试计划

- 对每个确定性输入检查和盘面检查做单元测试。
- 测试三种路由模式。
- 证明双模式两个分支不能读取或覆盖彼此的草稿状态。
- 测试子平和盲派在时辰边界附近的不同时间策略。
- 测试事件缺失、节气边界非法、时干错误等情况。
- 分别测试每个推理智能体的方法论防火墙违规。
- 测试双模式下的一致点和冲突处理。
- 测试质量失败、一次修订和有界终止。
- 快照测试最终响应 schema，而不是模型文案。

## 推荐实现顺序

1. 定义 Pydantic 请求、盘面、发现和响应模型。
2. 实现 `input_checker`、`chart_builder` 和 `chart_validator`。
3. 添加一个推理智能体及其结构化输出测试。
4. 添加第二个推理智能体，并隔离提示词和知识范围。
5. 添加 `dual_reasoner` 编排和 `cross_validator`。
6. 添加 `advisor`、`quality_guard` 和 `report_formatter`。
7. 添加持久化、interrupt/resume、追踪和端到端测试。
