# fin-skills-core — 金融 Skills 框架（垂直行业 Skills 抽象层精简实现）

> 用 Python 标准库实现一个可运行、可测试的金融 Skills 框架：**六大赛道注册 / 统一数据抽象 / 自然语言路由 / 校验执行流水线 / 调用审计**。零第三方依赖，Windows + Python 3.13 开箱即跑。

本项目是「GitHub 简历贡献」系列金融领域的第一站，架构思想借鉴真实开源项目 **FinClaw** 的「垂直行业 Skills 抽象层」：把银行、证券、保险、基金、期货、信托的业务能力封装成统一接口的 Skill，业务逻辑与数据来源、调度方式解耦。它不是 FinClaw 的复制品，而是把最值得学习的架构内核抽出来做成一个人人能读懂的完整实现。

> **免责声明：本项目仅供工程演示与技术学习，所有数据均为模拟数据，不构成任何投资建议或金融决策依据。**

## 一、它解决什么问题

| 痛点 | 本项目的解法 |
| --- | --- |
| 金融机构每条业务线都有一套脚本，无法统一管理 | `SkillRegistry` 统一注册六大赛道 12 个 Skill，含 schema 与执行函数 |
| 同一字段在 Wind / 东方财富 / 内部库名字不同 | `UnifiedDataLayer` 用字段别名 + 赛道优先级屏蔽数据源差异 |
| 用户用自然语言提问，不知道该调哪个能力 | `TaskRouter` 关键词打分，返回 Skill、赛道、命中词与置信度 |
| 参数错误与运行异常混在一起，难以追踪 | `ExecutionPipeline` 统一校验→执行→格式化，异常结构化为 `ok=False` |
| 金融场景要求调用可追溯 | `AuditLog` 记录调用者/参数/耗时/结果，支持 JSONL 落盘 |

## 二、核心架构

```
  用户自然语言提问
        │
        ▼
  TaskRouter（关键词打分 + 赛道提示）
        │  RouteMatch(skill, score, matched, confidence)
        ▼
  ExecutionPipeline
        ├── SkillRegistry.get(name)         # 找到 Skill 与其参数 schema
        ├── validate(params, schema)        # 必填/类型/范围/枚举/默认值
        ├── skill.handler(params, data)     # 真正业务逻辑
        ├── format_result(...)              # 统一响应结构
        └── AuditLog.log(...)               # 调用者/参数/耗时/结果
                 │
                 ▼
        UnifiedDataLayer（多数据源 + 字段别名 + 赛道优先级）
        wind_mock / eastmoney_mock / internal_mock
```

关键设计：

- **Skill 是数据契约**：`name / track / description / keywords / schema / handler` 六要素齐全，`schema` 让参数校验不再散落在每个 handler 里。
- **数据层是「白名单式」抽象**：规范字段（如 `nav`）映射多个别名（`nav` / `单位净值` / `unit_nav`），按赛道优先级依次查找，命中后返回 `(值, 来源)`，业务侧无需关心来自哪家数据源。
- **路由可解释**：返回一个 `RouteMatch`，附带命中关键词、分数与置信度；无命中抛 `LookupError`，不静默误路由。
- **审计与执行解耦**：流水线执行完任何 Skill 都会写一条审计记录，Handler 内部异常也要记录失败原因，便于合规复盘。

## 三、目录结构

```
fin-skills/
├── src/
│   ├── __init__.py
│   ├── data_layer.py   # 统一数据抽象：数据源注册、字段别名、赛道优先级
│   ├── registry.py     # Skill 数据类与注册中心（六大赛道）
│   ├── router.py       # TaskRouter：自然语言任务路由
│   ├── audit.py        # AuditLog：审计记录与 JSONL 持久化
│   ├── pipeline.py     # ExecutionPipeline：校验→执行→格式化→审计
│   ├── skills.py       # 12 个内置 Skill 与 3 个模拟数据源
│   └── cli.py          # 命令行演示入口
├── tests/
│   ├── test_core.py    # 19 项单元测试
│   └── make_screenshots.py # 截图生成脚本
├── screenshots/
│   ├── 01-cli-demo.png
│   └── 02-unit-tests.png
├── logs/               # 运行 demo 后生成（.gitignore 忽略）
└── README.md
```

## 四、运行过程（本人实测，Windows + Python 3.13）

### 环境要求

Python 3.8+，无需 pip 安装任何包。生成截图时才需要 Pillow（可选）。

### 步骤 1：运行核心演示

```bash
cd fin-skills
python -m src.cli demo
```

实际输出：

```
[1] 注册六大赛道 Skills
  银行   2 个: bank_deposit_rate, bank_credit_screen
  证券   2 个: stock_valuation, broker_turnover
  保险   2 个: insurance_premium, insurance_claim_ratio
  基金   2 个: fund_nav_query, fund_nav_attribution
  期货   2 个: futures_margin, futures_basis
  信托   2 个: trust_yield, trust_risk_grade
  合计 12 个 Skill；数据源: wind_mock, eastmoney_mock, internal_mock

[2] 自然语言任务路由
  用户提问: 帮我做基金净值归因
  命中 Skill: fund_nav_attribution (基金)
  命中关键词: ['基金净值归因', '净值归因', '基金', '净值', '归因']
  置信度: 1.0
```

见截图 `screenshots/01-cli-demo.png`：

![CLI 演示](screenshots/01-cli-demo.png)

演示依次验证五件事：

1. **注册**：六大赛道 12 个 Skill 一次登记，三个数据源按赛道配置优先级。
2. **路由**：提问「帮我做基金净值归因」被正确路由到 `fund_nav_attribution`，次优候选 `fund_nav_query` 分数更低。
3. **执行**：简化 Brinson 归因，主动收益 +8.15% ≈ 配置 +1.50% + 选择 -2.00% + 交互 +8.65%。
4. **跨赛道验证**：银行存款利率、股票估值、保费测算、期货保证金、信托收益均可运行。
5. **审计**：6 次调用全部成功，按赛道分布各 1 次，并落盘到 `logs/audit.jsonl`。

### 步骤 2：运行单元测试

```bash
python -m unittest discover -s tests -v
```

实际输出：`Ran 19 tests ... OK`，覆盖 skill 注册、数据抽象层、任务路由、参数校验、流水线执行、审计日志六大类。

![单元测试](screenshots/02-unit-tests.png)

### 步骤 3：查看 Skill 目录

```bash
python -m src.cli list
```

输出每个 Skill 的 `名称[赛道] (参数*) - 描述`，星号表示必填参数。

### 步骤 4：重新生成截图（可选）

```bash
pip install pillow
python tests/make_screenshots.py
```

脚本用专用 Python 解释器运行真实 CLI 与 unittest，把 stdout/stderr 合并渲染成 PNG，字体固定为 `C:/Windows/Fonts/msyh.ttc`。

## 五、扩展一个新 Skill

在 `src/skills.py` 的 `build_default_registry()` 里加一行规格即可，无需改路由或流水线：

```python
("fund_risk_level", "基金", "基金风险等级判定", ["风险等级", "基金风险"],
 {"symbol": {"type": "str", "required": True}}, handler_func)
```

数据缺失时，在 `build_demo_data_layer()` 的三个数据源里补字段，并在 `FIELD_ALIASES` 里登记别名即可。

## 六、与原版 FinClaw 的差距

这是教学向精简实现，刻意省略了：真实行情/交易接口接入、LLM 驱动的自然语言理解（本项目用可解释的关键词打分替代）、分布式调度、权限与租户隔离、Web 管理界面、完整金融产品矩阵。保留的是最核心的设计思想——**统一 Skill 契约 + 数据抽象 + 可解释路由 + 全链路审计**。核心代码约 550 行，适合作为理解「垂直行业 Skills 框架」的入口。

## 七、许可

MIT — 可自由使用、修改、商用。**仅供工程演示，不构成投资建议。**
