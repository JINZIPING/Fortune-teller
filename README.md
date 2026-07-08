# Fortune Teller

基于 [`raw_data/fortune_info.md`](raw_data/fortune_info.md) 的中文命理分析产品原型。

## 任务定义

构建一个静态 Astro 前端和 FastAPI + LangGraph 后端：

- 前端按原材料 6.1 的【输入区】收集命主信息、已知人生事件、本次主轴、想问方向和分析深度；出生地简化为中国省份/地区，后端自动使用省会/首府参考经度；
- 后端按原材料完成排盘、干支正确性验算、范式路由、推理、防火墙和质量控制；
- 最终按原材料 6.2 的【输出区】返回中文结构化报告。

后端必须把 `fortune_info.md` 作为方法学来源，不在输入缺失时猜测，不混用子平和盲派刻度，并让每条结论可追溯到盘面依据和来源章节。

## 当前状态

- `raw_data/fortune_info.md` 是领域原材料和输出 schema 来源。
- `docs/multiagent-design.md` 描述 LangGraph 多智能体设计。
- `zapping-zero/` 是静态 Astro 前端。
- `backend/` 用于 FastAPI + LangGraph 后端。

## MVP 架构

```text
Browser
  │
  ▼
Static Astro frontend (zapping-zero/)
  │  POST /api/readings
  ▼
FastAPI backend
  │
  ▼
LangGraph workflow
  ├─ 输入区校验
  ├─ 排盘与干支正确性验算
  ├─ 声明本次主轴
  ├─ 按子平 / 盲派独立推理
  ├─ 防火墙 + 质量控制
  └─ 格式化输出区报告
```

确定性工作应使用普通 Python 函数完成；LLM 只负责通过校验后的判读、交叉审查和建议生成。

## 计划目录

```text
.
├── raw_data/
│   └── fortune_info.md
├── docs/
│   └── multiagent-design.md
├── zapping-zero/          # 静态 Astro 前端
└── backend/
    ├── app/
    │   ├── main.py        # FastAPI application
    │   ├── schemas.py     # request / response models
    │   ├── graph.py       # LangGraph workflow
    │   ├── nodes.py       # graph node implementations
    │   └── knowledge.py   # source loading and section selection
    ├── tests/
    └── pyproject.toml
```

## 核心要求

- 缺必填字段时返回 `needs_input`，不进入推理。
- 排盘后必须通过四项干支正确性验算。
- 每次分析必须声明一个主轴：子平八字或盲派（清娟·道法自然）。
- “两派各跑一遍”时，两个分支独立运行；另一派只能作为“次要交叉·非主轴”。
- 结论必须指回盘面依据、来源章节和置信度。
- 输出前执行原材料模块 5 的 rubric 和错误自查清单。
- 命理输出只作为解释框架，不替代医学、法律或财务专业判断。

## 前端输入契约

前端对齐原材料 6.1 的【输入区】：

- 【本次主轴】：子平八字 / 盲派（清娟·道法自然）/ 两派各跑一遍；
- 【命主信息】：性别、公历出生日期、出生时辰（24 小时制）、出生省份/地区、是否已校正真太阳时、当前年龄；
- 【已知人生事件】：至少 3 条，跨至少 2 个类别；
- 【本次想问的方向】：十二类里选 1–3 个；
- 【具体问题 / 纠结】：可选；
- 【希望的分析深度】：轻问 / 建档。

## Planned API

### `POST /api/readings`

前端提交的基础 payload：

```json
{
  "paradigm": "ziping",
  "primary_axis": "ziping",
  "gender": "female",
  "birth_datetime": "1990-01-01T12:30:00+08:00",
  "birthplace": "浙江",
  "current_age": 36,
  "solar_time_status": "uncorrected",
  "known_events": [
    {
      "year": 2018,
      "category": "事业",
      "description": "转换行业"
    },
    {
      "year": 2020,
      "category": "家庭",
      "description": "搬家"
    },
    {
      "year": 2024,
      "category": "感情",
      "description": "关系状态变化"
    }
  ],
  "analysis_areas": ["career", "timing"],
  "question": "2026 年要不要离职创业？",
  "depth": "focused"
}
```

缺失或矛盾输入应返回校验响应，而不是生成解读。成功响应应包含结构化盘面、本次主轴、报告、置信度、校验结果和 rubric 评分。

### `GET /health`

返回后端可用状态，并确认 `fortune_info.md` 已成功加载。

## 本地开发

### Frontend

要求 Node.js 22.12 或更新版本。

```sh
cd zapping-zero
npm install
npm run dev
```

Astro 开发服务器默认运行在 `http://localhost:4321`。

### Backend

后端命令必须在 `backend/` 内运行：

```sh
cd backend
cp .env.example .env
uv add <dependency>
uv run fastapi dev app/main.py
uv run python <script.py>
```

Always `cd backend` before running backend commands. Use `uv add` to manage dependencies and `uv run python` to run Python. Do not use global Python or `pip`.

模型供应商、API key 和模型 ID 使用环境变量配置。不要提交真实密钥。

如果只想让朋友使用，在 `backend/.env` 设置共享访问码：

```env
FRIEND_ACCESS_PASSWORD=your_shared_password
```

该访问码由后端校验；前端只负责收集，不能作为安全边界。

## 验证目标

- 前端生产构建：`npm run build`
- 后端单元测试：输入校验、排盘校验、图路由
- 后端集成测试：合法输入、缺失输入、矛盾输入
- 端到端测试：提交一次命理分析，渲染结构化报告或明确的补充信息请求

## Source of truth

[`raw_data/fortune_info.md`](raw_data/fortune_info.md) 是领域事实来源。提示词、图路由、校验逻辑和输出结构的变更都应能追溯到该文档章节。生成报告默认使用中文。

## License

See [`LICENSE`](LICENSE).
