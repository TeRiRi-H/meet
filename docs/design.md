# 碰个面｜终版系统与产品设计文档

> **版本** v2.0 · 终版定稿设计（经五轮 Brainstorming 收敛） · 2026-12-23  
> **上游依据** [product-concept.md](./product-concept.md)（v0.1 产品构想）  
> **覆盖范围** V1（单人发起与三人晚餐剧场）+ V2（多人免注册协作与隐私隔离）+ V3（在线实时天气/变动分析与无感本机授权记忆）+ 4 容器单机线上部署与高德单主源配额防线

---

## 0. 五轮核心设计决策定稿表

| 轮次 | 决策维度 | 定稿结论 | 相对于初版（v1.0）的关键收敛 |
| --- | --- | --- | --- |
| 1 | **交互重心** | **结构化协同工作台 + 轻量自然语言入口** | 微信群 H5 打开即用优先；自然语言专注“一句话开局”和“一句话局部改条件”，不做成重聊天界面 |
| 2 | **隐私与透明边界** | **地址与预算严格保密，路程耗时与到达时间对团内透明** | 修正初版对团内过度隐藏耗时的问题；公开页/OG 仍零个人数据，冲突文案脱敏不点名 |
| 3 | **地图与数据源策略** | **高德单主源 + 本地重点城市站库 + 缓存防线 + 支持手动拉店对比** | 首版仅需 1 个高德个人 Key 跑通全国，预留 Provider 多源扩展口以便未来按需补接百度 POI |
| 4 | **架构与部署** | **4 容器精简栈：`Caddy + Next.js + FastAPI + PostgreSQL`** | 彻底移除独立消息缓存与独立 Worker 容器；API 内置 SSE、令牌桶、持久缓存与轻量清理任务，保留内部抽象接口 |
| 5 | **V3 持续服务** | **不做外部通知，全部在线实时分析 + 无感本机授权记忆** | 彻底砍掉外部邮件发信、浏览器推送、Webhook 与后台天气轮询告警；打开页面即时分析天气并给出重算对比与可复制群消息 |

---

## 1. 文档概述与终版产品全景

### 1.1 产品定位

「碰个面」不是普通的餐厅排行榜或地图导航工具，而是**替聚餐发起人承担多约束与动态变化下协调核对成本的多人聚餐决策助手**。它将群聊里模糊且反复拉锯的要求（“都行”“太远了”“想省一点”“临时加班”），收敛成有限、可量化、可复算、可由参与者表态的具体取舍。

> **晚 5 分钟开饭，还是把人均预算提高 16 元？**

产品核心服务同城朋友、情侣和同事的日常约饭，把“一顿饭的时间和地点”这一高频痛点做透，再按真实反馈决定是否扩展到周末出游或多人活动。

### 1.2 四条不可违背的架构红线

| 编号 | 原则 | 工程落地约束 |
| --- | --- | --- |
| R1 | **职责四分离** | 模型负责理解和组织，地图服务提供路线依据，程序负责算清楚，参与者决定是否接受取舍。**LLM 严禁口算路线耗时/预算差额，也严禁替参与者自动拍板。** |
| R2 | **三态诚实性** | 商户人均消费、营业时间、忌口适配等字段一旦缺失或无法可靠解析，一律标为「待确认」，并提供发起人手动补充入口，严禁模型编造。所有耗时与人均必须明确标注为估算值（不保证实际消费、准点到达或到店有座）。 |
| R3 | **隐私保护与公平透明平衡** | 默认使用地铁站或商圈代替家庭精确地址。公开分享页/OG 卡片零个人数据；多人协作模式下，后端在 DTO 投影层物理裁剪个人出发坐标、出发站点名、预算上限与私人备注，冲突文案脱敏不点名；同时对团内展示各成员昵称对应的预计路程耗时与预计到达时间，保障公平选址说服力。 |
| R4 | **可独立体验与优雅降级** | 预置「周五三人晚餐」零 API 消耗交互剧场，无需登录或定位即可走完全部核心流程。当 LLM 不可用、超时或未配置 Key 时，表单录入、决策计算、冲突求解与确定性模板文案仍 100% 可用。 |

### 1.3 终版全景能力矩阵（V1 / V2 / V3）

| 能力域 | V1 · 单人发起与体验 | V2 · 多人免注册协作 | V3 · 在线持续分析与授权记忆 |
| --- | --- | --- | --- |
| **体验入口** | 首页双入口（「发起约饭」「试试三人晚餐」）、完整模拟剧场 | 微信/飞书友好分享链接、二维码、脱敏 OG 预览卡片 | 个人「我的记忆」管理页、聚会内实时天气与变动分析条 |
| **条件收集** | 结构化极简表单 + 一句话自然语言开局、本地地铁站/商圈模糊选择 | 邀请链接免注册填报、仅改自己、私下填写预算与备注、一键撤回资料 | 显式授权的无感本机记忆（常用站点、交通方式、忌口、预算习惯、收藏/避雷餐厅）+ 可重置跨设备恢复码 |
| **路线与商户** | 高德路径规划 v5 + POI 搜索 v5 + 本地重点城市站库 + 多层缓存 + 手动拉店/补全 | 同左；成员各自打开本人出发地专属导航深链（不暴露他人起点） | 打开/刷新聚会页时在线实时拉取高德天气（30 分钟缓存）并分析步行/骑行影响 |
| **决策引擎** | 约束分级（必须/希望/无所谓）、三态核对、三种可切换排序、冲突二选一、锁店只改时间 | `revision` 乐观锁、改动触发 `stale (待复核)`、进程内 SSE 实时同步 | 成员临时退出/晚到或雨天切换出行方式时即时重算，保留未变条件并输出对比 |
| **协作与交付** | 推荐首选 + 备选、逐人耗时与推荐理由、征询式群消息复制、导航深链 | 候选与取舍方案表态投票、发起人确认生成正式聚会卡片、`.ics` 日历导出 | 一键带天气提示/变动说明复制更新后的微信群消息 |
| **验证与运维** | 基础埋点、4 容器精简 Docker Compose + Caddy HTTPS 部署 | 严格区分 `proposal_confirmed` 与 `group_message_copied`、邀请转化漏斗 | `/admin/metrics` 管理看板、自动备份与每日 03:00 轻量清理 30 天过期隐私数据 |

### 1.4 明确非目标（Out of Scope）

为保证个人开发者低成本、高可靠性上线，以下能力**明确不在终版范围内**：
- 不接入外部邮件登录/发信服务、浏览器离线推送服务、第三方群机器人 Webhook 或后台天气轮询告警任务；
- 不要求注册账号即可完成发起、协作与跨次记忆（仅使用高熵 Cookie 与可选恢复码）；
- 首版不强制接入第二家地图服务（但保留 Provider 抽象接口供未来扩容）；
- 不涉及餐厅订座、在线支付或团购分账。

---

## 2. 核心用户旅程与交互设计

### 2.1 首页双入口

首页遵循“结构化工作台、零压迫感、一句话直达”原则，首屏只问一个核心问题：**「大家从哪儿出发，想几点见？」**，下方并排给出两个清晰入口：

- **「发起约饭」**：进入真实聚会工作台（上方提供可选的一句话自然语言开局输入框，下方直接是可点击快填的结构化表单）。
- **「试试三人晚餐」**：一键进入预置的「周五三人晚餐」交互剧场，无需登录、无需授予定位、不消耗任何外部地图或 LLM 配额。

### 2.2 预置「周五三人晚餐」交互剧场

页面顶部始终常驻 **「模拟演示数据」** 醒目标识，店名、位置、价格和用时全部来自固定演示数据集，确保任何时候都能 100% 复现完整闭环：

1. **初始推荐（公平选址）**：展示周五 19:00 聚餐，我与阿哲 18:10 出发、小满 18:15 出发。系统默认按「照顾最远的人」推荐**巷里小馆**，明确展示与「老地方」的量化差异（三人总路程多 6 分钟，但阿哲少走 21 分钟，全员半小时内可达）。
2. **加入临时变化（一键按钮或自然语言输入）**：触发“阿哲要晚半小时走（改为 18:40 出发）”。界面高亮展示“仅更新了阿哲的出发时间，其他条件不变”，并演示**巷里小馆**阿哲预计 19:09 到达（迟到 9 分钟），推荐切换至**松风小厨**（18:55 到达，保住 19:00 开饭）。
3. **加入预算约束（冲突协商）**：触发“小满希望人均不超过 80 元”。四家候选中符合预算的两家都赶不上 19:00。页面进入**冲突二选一卡片**：
   - 选项 A（保留 80 元预算）：**青禾砂锅**（人均 72 元，阿哲预计 19:04 到达，按 5 分钟约定时间粒度改为 **19:05 开饭**）；
   - 选项 B（保留 19:00 开饭）：**松风小厨**（阿哲预计 18:55 到达，预计人均 96 元，**预算提高 16 元**）。
4. **生成并复制群消息**：发起人倾向保留预算后点击「生成群消息」，弹出可编辑、可一键复制的征询式提议：
   > 周五咱们约在西桥站 A 口附近的青禾砂锅吧！人均大约 72 元，最远的路程 34 分钟。咱们晚 5 分钟，19:05 见，大家看行吗？

   系统刻意保留最后一句征询语气，强化“涉及时间或预算的让步必须由当事人同意”。

### 2.3 单人发起流（V1）

1. **快速开局**：用户在结构化工作台填写聚会时间、城市、参与人数、口味偏好和出发地（首选本地地铁站/商圈模糊搜索，无需精确家庭地址），也可用顶部轻量自然语言框一句话带入（如“周五晚上七点，三个人，想吃家常菜，大家都别跑太远”）。
2. **查看候选方案**：结果页主展示 **1 家首选 + 1 家备选**（可展开查看其余候选与淘汰原因）。每张卡片包含：
   - 预计人均（标明「估算」及来源）；
   - 每个人的预计路程、交通方式与预计到达时间（含最晚到达时间）；
   - 营业时间核对状态、忌口匹配状态、数据来源与查询时间；
   - 缺失信息醒目标记为 **「待确认」**，旁置「手动补充」按钮（可补全人均、营业时间，也可搜索或手动把群里心仪的餐厅拉进对比盘）；
   - 量化推荐原因（谁省了几分钟、需多花多少钱、是否存在迟到风险）。
3. **切换排序策略**：提供「照顾最远的人」（默认）、「大家合计少花时间」、「优先照顾某位朋友」三个切换标签。切换后立即重算，并高亮说明**推荐为什么变了**。
4. **轻量自然语言增量改条件**：底部保留快捷指令栏与结构化快捷按钮，例如“阿哲晚半小时走”“小满预算 80 以内”“就定这家了，只帮我改时间”。系统仅更新受影响成员/条件，支持锁定地点（`locked_restaurant_id`）后只重算各人到达时间。
5. **交付群消息与导航**：生成可复制的征询式群消息与各成员的独立地图导航入口。

### 2.4 多人协作流（V2）

1. **发出邀请**：发起人一键开启邀请并复制链接或生成二维码，服务端输出针对微信/飞书优化的 Open Graph 标题与摘要（**不含任何个人地址、预算或备注信息**）。发起人可随时关闭邀请或重置 `invite_token`。
2. **免注册填报**：受邀朋友打开 `/g/{share_code}?t={invite_token}`，无需注册即可填写昵称、附近地铁站/商圈、最早出发时间、出行方式，并可**私下**填写预算上限、饮食忌口与私人备注。提交后可修改自己的条件或点击「撤回并删除我的资料」。
3. **透明耗时与隐私隔离**：在协作局中，页面**展示**每位成员昵称对应的预计路程耗时和到达时间（方便大家看懂为什么换店），但**严格隐藏**他人的出发地名称、坐标、个人预算上限与私人备注。
4. **变更待复核与实时同步**：任一参与者更新条件后，服务端推进版本号 `revision`，房间内在线成员通过 SSE 收到更新，旧方案卡片立即显示「条件已更新，待复核」并触发重新计算，防止覆盖他人最新选择。
5. **表态投票与确认卡片**：成员可对首选/备选或冲突取舍方案进行表态（`赞成` / `勉强接受` / `不行` + 可选说明）。发起人确认最终方案后生成正式聚会卡片：
   - 展示餐厅地址、约定时间、预计人均与公开备注；
   - 提供「打开我的导航」个人专属入口（仅读取本人出发地）；
   - 提供「添加到日历（`.ics`）」与「复制群消息」。

### 2.5 V3 在线持续分析与无感本机授权记忆

1. **天气在线实时分析**：用户打开或刷新聚会页时，页面按需拉取目标城市/商圈的高德天气预报（服务端 30 分钟缓存）。若目标时段存在中雨及以上、雷暴、大风或极端温差，且当前成员中包含步行（> 800m）或骑行者，顶部直接显示「天气提醒卡」并给出在线重算对比（原店改乘地铁/打车耗时 vs 距地铁口更近的备选餐厅），支持一键生成带天气提醒的群消息草稿。
2. **临时退出 / 晚到即时重算**：参与者点击「临时去不了」或「预计晚到 X 分钟」后，系统立即递增 `revision` 并重算；在线成员通过 SSE 实时看到变化，若原餐厅仍合适仅刷新到达提示，若不再合适则给出最小改动方案供大家确认。
3. **无感本机授权记忆**：默认关闭。用户在表单或「我的记忆」页面主动勾选「记住我的偏好」后，服务端签发长期高熵 `memory_token`（HttpOnly Cookie）并加密存储常用出发站、默认出行方式、长期忌口、预算习惯及收藏/避雷餐厅；提供可选且可随时重置的「跨设备恢复码 / 同步链接」方便换机找回；支持随时编辑、停用开关或一键彻底删除。

---

## 3. 系统总体架构与技术选型

### 3.1 总体架构图（4 容器精简栈）

```mermaid
flowchart LR
    USER["用户端 (Web / 微信 H5)"] --> CADDY["Caddy 2 (自动 HTTPS / SSE 透传)"]
    CADDY --> WEB["Next.js 15 前端 (App Router / SSR)"]
    CADDY --> API["FastAPI 后端 (Python 3.13 / 内置组件)"]

    WEB --> API
    API --> AUTH{"鉴权 / 限流 / 隐私投影"}
    AUTH -- "通过" --> SVC["聚会与协作服务"]
    AUTH -- "拦截" --> ERR["401 / 403 / 429 响应"]

    SVC --> AGENT["Agent 编排层 (StatePatch / FactVerifier)"]
    SVC --> ENGINE["确定性决策引擎 (纯 Python 无 IO)"]
    SVC --> BUS["进程内组件 (SSE 总线 / 令牌桶 / 清理调度)"]
    SVC --> PROV["Provider 适配层 (高德单主源 / 可扩展)"]

    AGENT --> LLM["OpenAI 兼容 LLM 网关 (可降级)"]
    PROV --> AMAP["高德开放平台 (路线 / POI / 天气)"]

    SVC --> PG[("PostgreSQL 16 (主库 / 持久缓存)")]
    BUS --> PG

    classDef entry fill:#E8F5E9,stroke:#2E7D32,color:#1B5E20,stroke-width:2px;
    classDef service fill:#E3F2FD,stroke:#1976D2,color:#0D47A1,stroke-width:2px;
    classDef queue fill:#F3E5F5,stroke:#8E24AA,color:#4A148C,stroke-width:2px;
    classDef storage fill:#FFF3E0,stroke:#F57C00,color:#E65100,stroke-width:2px;
    classDef decision fill:#FFF8E1,stroke:#F9A825,color:#F57F17,stroke-width:2px;
    classDef danger fill:#FFEBEE,stroke:#D32F2F,color:#B71C1C,stroke-width:2px;

    class USER entry;
    class CADDY,WEB,API,SVC,AGENT,ENGINE,PROV,LLM,AMAP service;
    class BUS queue;
    class PG storage;
    class AUTH decision;
    class ERR danger;
```

关键路径与架构边界说明：
- **4 容器极简拓扑**：生产环境仅编排 `caddy`、`web`、`api`、`postgres` 四个容器，单机 2C2G/2C4G 即可流畅运行，降低运维与排障复杂度。
- **内置可替换抽象**：`SSE 事件总线`、`异步令牌桶（2.5 QPS）`、`缓存层` 与 `每日清理调度器` 均在 `api` 进程内通过抽象协议（`CacheStore` / `EventBus` / `RateLimiter`）实现；单机模式下 API 以单进程运行，未来需要多机扩容时可零业务逻辑改动替换实现。
- **核心引擎与隐私关口隔离**：`ENGINE` 保持纯 Python 无 IO，所有请求先经过 `AUTH` 完成身份校验、IP/Session 限流和基于角色的 Pydantic DTO 隐私裁剪。

### 3.2 技术选型与理由

| 层级 | 选型 | 选型依据 |
| --- | --- | --- |
| **前端** | Next.js 15（App Router）+ TypeScript + Tailwind CSS + shadcn/ui（包管理：`pnpm`） | 移动 H5 交互流畅；SSR 原生输出微信/飞书脱敏 OG 预览卡片；结构化表单工作台易于维护。 |
| **后端 API** | Python 3.12+ / 3.13 + FastAPI + Pydantic v2 + SQLAlchemy 2.0（async）+ Alembic（包管理：`uv`） | 契合约束计算、Agent 编排与 `pytest` 回归生态；Pydantic v2 天然强化隐私 DTO 投影与 `StatePatch` Schema 校验。 |
| **决策引擎** | 纯 Python（标准库 + Pydantic 数据类） | 零外部 IO 与数据库依赖，执行耗时 < 5ms，100% 可复算、可回归测试。 |
| **主库与持久缓存** | PostgreSQL 16（JSONB 支撑缓存表） | 一库同时承担业务关系数据与 `poi_cache` / `route_cache` / `weather_cache` 持久化缓存，省去额外缓存组件运维。 |
| **实时与轻调度** | FastAPI `asyncio.Queue` 内存 EventBus + 进程内令牌桶/LRU/Singleflight + APScheduler 轻量清理 | 支撑单机数百并发在线协作与每日 03:00 过期隐私数据/缓存清理，内存占用极低。 |
| **LLM 接入** | OpenAI-Compatible SDK（`httpx` / `openai`） | 通过配置无缝切换 DeepSeek、通义千问、Gemini、Kimi 等接口，无 Key 自动优雅降级。 |
| **反向代理** | Caddy 2 | 自动签发/续期 Let's Encrypt HTTPS 证书，配置简洁，显式对 SSE 路由关闭响应缓冲。 |

### 3.3 单仓目录结构规划

```text
meet/
├── docs/
│   ├── product-concept.md          # 原始产品构想（归档）
│   └── design.md                   # 本文档（v2.0 终版定稿设计）
├── .sdd/
│   └── penggemian-final/           # SDD 规格、技术方案、计划与任务包
├── data/
│   └── cities/                     # 本地重点城市地铁站/热门商圈静态库（GCJ-02）
│       ├── beijing.json
│       └── shanghai.json
├── backend/
│   ├── pyproject.toml
│   ├── alembic/                    # 数据库迁移脚本
│   ├── app/
│   │   ├── main.py                 # FastAPI 入口与 lifespan（初始化清理调度）
│   │   ├── core/                   # 配置、加密、Cookie 鉴权、脱敏日志、限流与抽象接口
│   │   ├── api/                    # REST 与 SSE 路由层（严格 DTO 投影）
│   │   ├── models/                 # SQLAlchemy ORM 模型（10 张表）
│   │   ├── schemas/                # 请求/响应/隐私裁剪 Schema
│   │   ├── engine/                 # 纯确定性决策引擎、冲突求解器、天气影响评估（无 IO）
│   │   ├── agent/                  # LLM 网关、StatePatch 抽取、FactVerifier、确定性模板兜底
│   │   ├── providers/              # Location/Routing/Weather 协议、DemoMock、Amap 主源、缓存与令牌桶
│   │   ├── services/               # 聚会、协作、隐私投影、记忆、埋点、ICS/群消息生成
│   │   └── workers/
│   │       └── cleanup.py          # 仅负责每日过期隐私数据与缓存清理（进程内调度）
│   └── tests/                      # 黄金数据单测 / Provider Mock / 隐私审计 / API 集成测试
├── web/
│   ├── package.json
│   └── src/
│       ├── app/                    # 首页、/demo、/g/[code]、/memory、/admin/metrics
│       ├── components/             # 工作台表单、候选卡片、冲突二选一、天气卡、轻指令栏、投票等
│       └── lib/                    # API 客户端、SSE 订阅、导航深链工具
├── deploy/
│   ├── docker-compose.yml          # 4 容器（caddy / web / api / postgres）
│   ├── Caddyfile
│   ├── .env.example
│   └── scripts/                    # 每日 PostgreSQL 自动备份与恢复脚本
└── README.md
```

---

## 4. 外部数据源方案与个人开发者配额优化

### 4.1 选型定位：高德单主源 + 预留扩展口

> [!WARNING]
> **合规边界说明**：个人认证开发者的免费配额通常仅限学习、测试及个人非营利性小规模项目。若未来涉及收费、广告变现或商业化运营，需切换企业认证并购买商业授权。以下配额基于当前公开文档整理，申请 Key 后请以平台控制台实时额度为准。

| 数据源 | 坐标系 | 路线规划（含公交） | POI 搜索 | 天气查询 | 本项目定位 |
| --- | --- | --- | --- | --- | --- |
| **高德开放平台** | **GCJ-02** | **路径规划 2.0（v5）**：150,000 次/月（约 5,000 次/天），3 QPS；公交支持 `date`、`time`、`strategy` 与 `show_fields=cost`，返回包含步行/候车/换乘的总耗时 `duration`（秒）与票价 `cost`（元） | **POI 搜索 2.0（v5）**：**5,000 次/月，3 QPS（核心稀缺瓶颈）**；需传 `show_fields=business` 获取 `cost`、`opentime_today`、`opentime_week`、`rating`、`tag`、`business_area`、`tel` | **v3 天气查询**：300,000 次/天，约 200 QPS，按 `adcode` 查实况（`base`）与多日预报（`all`） | **唯一首版主源**（路线、天气与导航 URI 最优，仅需 1 个 Key） |
| 百度地图 / 腾讯位置服务 / 和风天气 | BD-09 / GCJ-02 / WGS-84 | — | — | — | **预留扩展备选（首版不接入）**：通过 Provider 协议留口，待真实流量突破配额后再按需接入 |

**零接口依赖导航唤起**（0 API 配额消耗，兼容微信内置浏览器与手机浏览器）：
- 高德 URI（默认）：`https://uri.amap.com/navigation?to={lng},{lat},{name}&mode={bus|car|walk|ride}&coordinate=gaode&callnative=1`
- 同时提供百度地图与腾讯地图 Web 导航备用链接。

### 4.2 Provider 抽象层与多源扩展口

```python
class LocationProvider(Protocol):
    async def search_hubs(self, city: str, query: str) -> list[LocationHub]: ...
    async def search_restaurants(
        self, city: str, center: Coord, radius_m: int, keywords: str | None
    ) -> list[RestaurantCandidate]: ...
    async def search_restaurant_by_name(
        self, city: str, name: str
    ) -> list[RestaurantCandidate]: ...

class RoutingProvider(Protocol):
    async def estimate_route(
        self,
        origin: Coord,
        dest: Coord,
        city_code: str,
        mode: TravelMode,
        depart_at: datetime,
    ) -> RouteEstimateResult: ...

class WeatherProvider(Protocol):
    async def get_forecast(
        self, city_adcode: str, target_time: datetime
    ) -> WeatherSnapshot: ...
```

首版仅内置两个实现：
- `DemoMockProvider`：完全基于内存固定数据集，服务「周五三人晚餐」剧场与自动化测试，0 网络请求。
- `AmapProvider`：默认线上主实现，内部封装 `httpx.AsyncClient`、超时重试、字段标准化及 GCJ-02 校验，并在外部接口异常或超额时抛出统一领域异常以便降级至缓存或手动模式。

### 4.3 四层配额保护机制（守住高德 5,000 次/月 POI 配额与 3 QPS 限制）

| 层级 | 机制设计 | 预期效果 |
| --- | --- | --- |
| **L1 · 本地重点城市静态站库** | `data/cities/{city}.json` 内置重点城市地铁站、主要出入口与热门商圈名称/别名/坐标/`adcode`（首期默认预置北京 + 上海，结构支持零代码扩城）。 | 重点城市选起点 **0 API 消耗**；其他城市或非站点自定义地址自动回退高德并缓存结果。 |
| **L2 · 两阶段候选区收敛 + 持久缓存** | 先基于所有成员出发点坐标筛出 **2–3 个**几何中心商圈，仅围绕这些中心查周边餐厅；结果按 `(city, geohash_5, normalized_cuisine_tag)` 同时写入进程内 LRU 与 PostgreSQL `poi_cache`，**TTL 7–14 天**。 | 单次真实组局平均仅消耗 0–3 次 POI 搜索；热区二次查询几乎 **0 消耗**，5,000 次/月足以支撑初期千级局次。 |
| **L3 · 路线矩阵预算控制 + 时段分桶缓存** | 从缓存/POI 初筛出 **Top 6–8 家**候选餐厅再并发查询逐人路线（如 4 人 × 6 家 = 24 次）；路线缓存键为 `(origin_key, dest_poi_id, mode, weekday_type, time_bucket_30m)`，**TTL 24 小时**，存 PostgreSQL `route_cache`。 | 单次聚会路线查询稳定在 18–32 次，远低于 5,000 次/天额度。 |
| **L4 · 进程内异步令牌桶 + Singleflight** | 在 `api` 进程内用异步令牌桶将高德请求软限在 **2.5 QPS**（低于官方 3 QPS）；相同缓存键并发 miss 通过 `asyncio.Future` Singleflight 合并为 1 次上游请求。 | 杜绝突发并发触发 `CUQPS_HAS_EXCEEDED_THE_LIMIT`。 |

> [!TIP]
> **天气缓存与配额熔断**：天气预报写入 `weather_cache`（**TTL 30 分钟**）；高德 POI 月用量达 80% 时在 `/admin/metrics` 发出黄色提示，达 98% 时自动切换至“仅命中缓存 + 手动拉店”模式，保障已有用户流程不中断。

### 4.4 手动拉店对比与缺失字段兜底

中小餐馆常缺失 `business.cost` 或 `opentime_week`，严禁用 LLM 猜测价格或营业时间，而是提供两条透明通道：
1. **字段级补全**：候选卡片上「待确认」标签旁置「补全」按钮，发起人手动填入预计人均或营业时间后标为 `host_provided`（发起人补充）并立即重算。
2. **手动拉店进对比盘**：支持发起人输入心仪店名（可调高德关键字搜索定位一次，或直接选附近地铁站 + 手填人均/营业时间），将其并入候选池一起算逐人路程和公平度。

---

## 5. 确定性决策引擎设计（Core Engine）

决策引擎位于 `backend/app/engine/`，**严格纯函数、零 IO、可序列化输入输出**，保证每次结果都能给出可复算的依据。

### 5.1 约束分级与三态校验模型

每个条件带有优先级枚举：`must`（必须）/ `prefer`（希望）/ `any`（无所谓）。

对每家候选餐厅的每条约束，引擎输出三态之一：
- `SATISFIED`：有可靠数据支撑且满足要求；
- `VIOLATED(delta, affected_members)`：确定不满足，并给出精确差值（例如“迟到 9 分钟”“超支 16 元”）及受影响成员；
- `UNVERIFIED(missing_field, hint)`：缺少可靠数据或格式无法解析，提示发起人核对或补全，**严禁当作已满足**。

四项核心核对规则：

| 校验项 | 判定逻辑 | `VIOLATED` 示例 | `UNVERIFIED` 触发条件 |
| --- | --- | --- | --- |
| **到达时间** | `max(eta_i) <= target_time`（`eta_i = earliest_departure_i + duration_i`） | 阿哲 19:09 到达，晚于 19:00 达 9 分钟 | 某成员路线查询失败且未手动填入耗时 |
| **有效预算** | `avg_cost <= min(must_budget_i)`；同时记录 `prefer_budget_i` 作为软偏好评分 | 人均 96 元，超过当前上限 80 元（超 16 元） | 餐厅无 `cost` 字段且发起人未补充 |
| **营业时间** | 营业时段完整覆盖 `[min(eta_i), target_time + dining_duration_min]`（默认用餐时长 90 分钟） | 周五 18:30 打烊或午市后未开晚市 | 无 `opentime_today`/`opentime_week` 或文本异常无法解析 |
| **明确忌口** | `must` 级忌口/饮食要求与餐厅标签/菜系/关键词比对 | 明确“清真/素食/不吃辣”且餐厅类型硬冲突 | 餐厅缺乏特色标签且无法排除风险（提示“待向店家确认”） |

### 5.2 三种可切换排序目标函数

所有硬冲突（`must` 级 `VIOLATED`）餐厅不进入“可行解”池（转入淘汰/冲突求解池）；在可行解中按以下字典序 tuple 升序排序：

| 策略 ID | 用户文案 | 排序键（升序，越靠前越优） |
| --- | --- | --- |
| `minimax`（默认） | 照顾最远的人 | `(unverified_must_count, max_duration_min, total_duration_min, avg_cost_or_inf, -prefer_score)` |
| `min_total` | 大家合计少花时间 | `(unverified_must_count, total_duration_min, max_duration_min, avg_cost_or_inf, -prefer_score)` |
| `prioritize_member` | 优先照顾某位朋友 | `(unverified_must_count, target_member_duration_min, max_duration_min, total_duration_min, avg_cost_or_inf)` |

> 说明：存在 `must` 级 `UNVERIFIED`（如人均未知或营业时间缺失）的餐厅允许进入候选池避免误杀好店，但排在全部已核验餐厅之后，并在卡片上醒目提示待确认项。

### 5.3 黄金回归测试数据复算（「周五三人晚餐」）

引擎核心单元测试必须锁定以下与 [product-concept.md](./product-concept.md) 完全一致的数值：

**阶段一：初始条件**（周五 19:00 见；我 18:10 出发、小满 18:15 出发、阿哲 18:10 出发；策略：`minimax`）

| 候选餐厅 | 预计人均 | 我耗时 / 到达 | 小满耗时 / 到达 | 阿哲耗时 / 到达 | 总路程 | 最长路程 | 校验与排序 |
| --- | ---: | --- | --- | --- | ---: | ---: | --- |
| **巷里小馆** | 92 元 | 24 分钟 / 18:34 | 28 分钟 / 18:43 | 29 分钟 / 18:39 | 81 分钟 | **29 分钟** | **第 1 名（推荐）**：全员 ≤ 30 分钟；总路程比老地方多 6 分钟，但阿哲少走 21 分钟 |
| 青禾砂锅 | 72 元 | 34 分钟 / 18:44 | 25 分钟 / 18:40 | 24 分钟 / 18:34 | 83 分钟 | 34 分钟 | 第 2 名（备选） |
| 松风小厨 | 96 元 | 36 分钟 / 18:46 | 25 分钟 / 18:40 | 15 分钟 / 18:25 | 76 分钟 | 36 分钟 | 第 3 名 |
| 老地方 | 76 元 | 8 分钟 / 18:18 | 17 分钟 / 18:32 | 50 分钟 / 19:00 | 75 分钟 | 50 分钟 | 第 4 名 |

**阶段二：变更 1 — 阿哲改为 18:40 出发**

- **巷里小馆**：阿哲预计 `18:40 + 29 分钟 = 19:09` 到达（迟到 9 分钟，时间约束 `VIOLATED`）。
- **青禾砂锅**：阿哲预计 `18:40 + 24 分钟 = 19:04` 到达（迟到 4 分钟，时间约束 `VIOLATED`）。
- **老地方**：阿哲预计 `18:40 + 50 分钟 = 19:30` 到达（迟到 30 分钟，时间约束 `VIOLATED`）。
- **松风小厨**：阿哲预计 `18:40 + 15 分钟 = 18:55` 到达（仍满足 19:00 开饭）→ **自动切换推荐松风小厨**。

**阶段三：变更 2 — 小满增加预算约束 `must_budget <= 80 元`**

四家候选无一同时满足“人均 ≤ 80 元”与“19:00 前到达”。冲突求解器产出最小改动二选一：

| 调整路径 | 推荐餐厅 | 预计人均 | 阿哲预计到达 | 需参与者同意的具体让步 |
| --- | --- | ---: | --- | --- |
| **保留 80 元预算** | **青禾砂锅** | 72 元（满足） | 19:04 | 以 **5 分钟**为约定时间间隔向上取整 → **改为 19:05 开饭（晚 5 分钟）** |
| **保留 19:00 开饭** | **松风小厨** | 96 元 | 18:55（满足） | 人均 **96 元**，相对 80 元上限**预算提高 16 元** |

> 隐私注：在真实 V2 多人协作场景下，上述预算上限冲突文案将脱敏表述为“当前预算上限 80 元”，不点名是谁设置的上限；但团内仍可直观看到阿哲的预计路程与到达时间。

### 5.4 冲突求解器（Conflict Resolver）四条路径

当可行解为空时，求解器按“改动最小”原则并发计算最多 4 类可操作方案：

1. **路径 A · 保预算放宽时间**：仅保留预算/忌口约束，取满足者中 `max(eta_i)` 最小者，按 **5 分钟粒度向上取整**得到建议新开饭时间（例如 `19:04 → 19:05`）；若延后超过 45 分钟，则标注“延后较大，建议改选其他区域”。
2. **路径 B · 保时间放宽预算**：仅保留到达时间/忌口约束，按超支额 `avg_cost - effective_budget_max` 升序选最小超支者，明确展示多花金额与节省的时间。
3. **路径 C · 锁定餐厅模式**：当 `locked_restaurant_id` 非空时，跳过候选切换，仅重算各人新到达时间、迟到风险及建议开饭时间。
4. **路径 D · 兜底建议**：若 A/B 均无解，提示切换最晚成员交通方式为打车重算、放宽搜索商圈半径、或手动补充候选餐厅。

### 5.5 动态变更、重算与冲突协商状态机

```mermaid
flowchart TD
    A["收到条件变更 / 锁定指令"] --> B["事务内更新成员条件并递增 revision"]
    B --> C["旧快照标记 stale (待复核)"]
    C --> D{"是否锁定餐厅"}
    D -- "是" --> E["仅重算目标店到达时间与风险"]
    D -- "否" --> F["校验候选池并执行排序"]
    F --> G{"存在全满足候选吗"}
    G -- "是" --> H["产出首选 / 备选与变更差异"]
    G -- "否" --> I["冲突求解器生成最小让步二选一"]
    I --> J["等待相关成员表态与发起人确认"]
    E --> J
    H --> K["用户采纳或确认方案"]
    J -- "成员提出新调整" --> A
    J -- "同意某一取舍" --> K
    K --> L["生成征询式群消息与个人导航"]

    classDef entry fill:#E8F5E9,stroke:#2E7D32,color:#1B5E20,stroke-width:2px;
    classDef service fill:#E3F2FD,stroke:#1976D2,color:#0D47A1,stroke-width:2px;
    classDef storage fill:#FFF3E0,stroke:#F57C00,color:#E65100,stroke-width:2px;
    classDef decision fill:#FFF8E1,stroke:#F9A825,color:#F57F17,stroke-width:2px;
    classDef danger fill:#FFEBEE,stroke:#D32F2F,color:#B71C1C,stroke-width:2px;

    class A entry;
    class E,F,H,L service;
    class B,C storage;
    class D,G decision;
    class I,J,K danger;
```

关键流转边界：
- **绝不静默丢弃他人条件**：每次增量变更只在事务中修改目标字段/成员，未提及成员的条件严格保持原值，同时将旧 `decision_snapshot` 标为 `stale`。
- **冲突不能自动拍板**：进入 `I -> J` 分支后，系统只展示可量化的取舍选项并等待投票或发起人确认，不允许自动替用户提升预算或推迟开饭。
- **锁店模式保护已定决策**：若用户已确认某家店并说“只改时间”，进入 `E` 分支绝不擅自换店。

---

## 6. Agent 与 LLM 协作边界设计

### 6.1 五大模块分工映射

| 模块 | 职责边界 | 用户可见结果 |
| --- | --- | --- |
| 对话与任务管理（Agent） | 解析自然语言、维护已确认上下文、识别“谁改了什么”、仅针对影响决策的模糊条件追问 | “只更新了阿哲的出发时间，其他条件不变” |
| 地图与商户查询（Provider） | 获取地点坐标、实际公交/驾车/步行路线、营业时间、价格与天气信息 | 路程、预计到达时间、数据来源与查询时间 |
| 计算与排序（Engine） | 程序化执行约束校验、时间/预算差额计算、排序、冲突求解与天气影响评估 | 可复算的推荐原因、备选方案与取舍量化值 |
| 协商与确认（工作台 UI + 协作服务） | 呈现最小改动选项、记录投票表态、等待授权确认 | “晚 5 分钟”或“人均多 16 元”二选一 |
| 结果交付（模板 + FactVerifier） | 整理征询式群消息、个人导航入口与 `.ics` 日历 | 可直接发群的提议文本与每人专属导航 |

### 6.2 OpenAI-Compatible LLM 网关

通过环境变量 `LLM_BASE_URL`、`LLM_API_KEY`、`LLM_MODEL` 对接任意兼容 OpenAI Chat Completions / Structured Outputs 协议的模型（DeepSeek、通义千问、Gemini、Kimi 等）。所有结构化抽取任务固定采用低温（`temperature=0.1`）、严格 JSON Schema 与超时控制（默认 12 秒，单次最多重试 1 次）。

### 6.3 核心契约：`StatePatch` JSON Schema 示例

自然语言指令（如“阿哲要晚半小时走”）被严格抽取为增量补丁，而非整份状态重写：

```json
{
  "intent": "update_constraints",
  "summary_for_user": "仅将阿哲的最早出发时间从 18:10 顺延至 18:40，其他成员和条件不变。",
  "gathering_patch": {
    "target_time": null,
    "cuisine_keywords": null,
    "strategy": null,
    "locked_restaurant_id": null
  },
  "participant_patches": [
    {
      "participant_ref": "阿哲",
      "earliest_departure_at": "2026-12-25T18:40:00+08:00",
      "travel_mode": null,
      "origin_query": null,
      "budget_max": null,
      "budget_level": null,
      "dietary_add": [],
      "status": null
    }
  ],
  "clarification_needed": []
}
```

追问约束：只有影响核心决策的缺失项（如“不知道某人从哪儿出发”“说‘晚一点’但未给时间”）才写入 `clarification_needed`，一次最多追问 1–2 个最关键问题。

### 6.4 防幻觉数值校验器（FactVerifier）

LLM 在润色“推荐理由”或“群消息草稿”时，输出必须经过确定性程序 `FactVerifier` 审核：
1. **数字白名单校验**：用正则提取文本中的所有金额（元）、分钟数（分钟）与时刻（`HH:MM`），要求每一个数值均严格出现在本次 `engine` 计算结果的白名单集合内；
2. **征询句式校验**：针对“存在时间或预算让步”的群消息草稿，末尾必须包含征询确认句式（如“大家看行吗？”“可以吗？”）；
3. **自动回退机制**：任一校验失败时，立即丢弃 LLM 润色文本，无缝回退为确定性模板生成器输出，保证零幻觉、零擅自承诺。

### 6.5 无 LLM 优雅降级

若未配置 `LLM_API_KEY`、接口超时或触发限流：
- 轻指令栏平滑提示“智能解析暂不可用，请直接使用工作台表单调整”；
- 全部表单操作、策略切换、冲突求解、天气分析、群消息生成与导航导出 **100% 正常工作**。

---

## 7. 多人协作、并发控制与隐私安全设计

### 7.1 零门槛免注册身份体系

- **发起人（Host）**：创建聚会时服务端生成高熵 `host_secret`（写入 `HttpOnly; Secure; SameSite=Lax` Cookie，同时提供可复制的管理私链供跨设备打开）。
- **受邀参与者（Participant）**：通过 `/g/{share_code}?t={invite_token}` 进入免注册填报页。首次提交后服务端生成高熵 `participant_token`（写入 HttpOnly Cookie，并提供个人专属回访链接），凭此**只能修改或撤回自己的资料**，无权查看或编辑他人私密条件。
- **可控开关**：发起人可一键关闭邀请入口或重置 `invite_token`（旧邀请链接立即失效）；参与者可随时点击「撤回并删除我的资料」，服务端立即删除其记录、递增 `revision` 并重算。

### 7.2 字段级隐私隔离矩阵（定稿版：团内透明耗时、严格保密地址与预算）

> 所有裁剪均在**后端 Pydantic DTO 投影层物理完成**，前端代码和网络抓包中绝不出现越权字段。

| 字段 | 发起人（单人代填） | 发起人（多人协作） | 参与者本人 | 其他参与者 | 公开分享页 / OG |
| --- | :---: | :---: | :---: | :---: | :---: |
| 聚会时间 / 口味 / 排序策略 | 读写 | 读写 | 只读 | 只读 | 只读 |
| 参与者昵称 / 就位状态 | 读写 | 读写 | 读写 | 仅昵称与状态 | 仅人数与已就位统计 |
| `origin_coord`（坐标） | 读写 | **禁止返回** | 本人可查 | **禁止返回** | **禁止返回** |
| `origin_label`（出发站点/商圈） | 读写 | **禁止返回** | 读写 | **禁止返回** | **禁止返回** |
| `earliest_departure_at` | 读写 | 仅标记是否晚到风险 | 读写 | **禁止返回** | **禁止返回** |
| `budget_max`（个人预算上限） | 读写 | **禁止返回**（仅见合并上限） | 读写 | **禁止返回** | **禁止返回** |
| `private_note`（私人备注） | 读写 | **禁止返回** | 读写 | **禁止返回** | **禁止返回** |
| `route_duration_min` / `eta` | 可见 | **可见（按昵称展示）** | **可见（全团对比）** | **可见（按昵称展示）** | 仅汇总“最远路程约 X 分钟” |
| 最终确认餐厅 / 公开地址 / 导航 | 可见 | 可见 | 本人起点导航 | 本人起点导航 | 餐厅信息（无个人起点） |

> 补充说明：若某个聚会为单人代填模式（`mode = 'solo'`），发起人作为唯一录入者可查看自己填写的全部明细；一旦开启多人链接（`mode = 'collab'`），立即切换至上表的严格隐私投影规则。冲突文案中提及预算上限时一律脱敏为“当前预算上限 X 元”，绝不点名是谁设置的上限。

### 7.3 乐观锁与 `stale (待复核)` 并发控制

- 数据库 `gatherings` 表维护单调递增整型字段 `revision`（初始 1）。
- 任何影响决策的写入（添加/修改/撤回成员、修改时间/菜系/预算/策略/锁店）均在同一事务内执行 `UPDATE gatherings SET revision = revision + 1 WHERE id = ? AND revision = ?`（前端提交带 `expected_revision`，冲突时返回 `409 Conflict` 并提示刷新最新状态）。
- `decision_snapshots` 与 `votes` 均绑定 `revision`。当页面检测到最新 `gathering.revision > snapshot.revision` 时，立即将旧卡片标注为 **「条件已更新，待复核」**、置灰旧投票数并自动触发重新计算，通过进程内 EventBus SSE 推送至所有在线标签页。

### 7.4 多人免注册协作与隐私隔离时序图

```mermaid
sequenceDiagram
    participant H as 发起人浏览器
    participant F as 受邀朋友 (免注册)
    participant A as FastAPI 后端
    participant D as PostgreSQL
    participant E as 决策引擎

    H->>A: POST /api/v1/gatherings (mode=collab)
    A->>D: 创建聚会 (revision=1) 与 invite_token_hash
    A-->>H: 返回 share_code + invite_url (仅脱敏 OG)

    F->>A: GET /api/v1/g/{share_code}/public?t={invite_token}
    A-->>F: 返回聚会时间 / 口味 / 城市站点列表

    rect rgb(232, 244, 253)
        F->>A: POST /api/v1/g/{share_code}/participants (私密起点/预算/备注)
        A->>D: 事务写入参与者 + revision=2 + 签发 participant_token
        A->>E: 读取全部约束执行确定性重算
        E-->>A: 生成 snapshot (revision=2)
        A->>D: 持久化快照并通知进程内 EventBus
    end

    par 隐私裁剪 SSE 广播
        A-->>H: SSE (团内昵称与耗时可见 / 隐藏他人起点与预算)
        A-->>F: SSE (含本人私密明细 / 团内耗时对比 / 脱敏冲突)
    end

    alt 存在硬冲突
        F->>A: POST /api/v1/g/{share_code}/votes (表态保预算/保时间)
        A-->>H: SSE 更新投票统计
    end

    H->>A: POST /api/v1/gatherings/{id}/confirm (确认方案)
    A-->>H: 返回正式聚会卡片 + 征询群消息 + .ics
    A-->>F: 返回本人专属导航入口
```

---

## 8. V3 持续服务：在线实时分析与无感本机授权记忆

为贴合国内微信群约饭现实并保持零外部推送依赖，V3 彻底去掉外部邮件、浏览器推送、Webhook 与后台天气轮询告警，聚焦以下三项轻量高价值能力：

### 8.1 天气在线实时分析（按需触发）

- 用户打开或手动刷新聚会详情页时，前端并行请求 `GET /api/v1/gatherings/{id}/weather-analysis`。
- 服务端优先命中 PostgreSQL `weather_cache`（**TTL 30 分钟**），未命中时调用高德天气 v3（`extensions=all` 获取多日预报与 `base` 实况）。
- 纯引擎 `assess_weather_impact` 按以下确定性规则判定：
  - **恶劣天气信号**：目标时段预报包含 `中雨 / 大雨 / 暴雨 / 雷阵雨 / 冰雹 / 暴雪 / 大风（>=6级） / 高温（>=36℃） / 严寒（<=0℃）`；
  - **受影响对象**：任意未退出成员采用 `walking` 且预估步行距离 > 800m，或采用 `bicycling`；
  - **在线重算建议**：当命中影响时，界面顶部渲染「天气影响提醒卡」，给出两项即时在线对比——（1）原方案切换为地铁/打车后的新估时；（2）候选池中距地铁口更近或室内直达的备选餐厅——并提供 **「一键带天气提醒复制群消息」** 按钮。

### 8.2 成员临时退出 / 晚到即时重算

- 参与者随时可在自己的页面点击「临时去不了」或「预计晚到 X 分钟」。
- 服务端立刻递增 `revision` 并运行增量重算：
  - 若原已选/已锁定餐厅仍合适，仅更新各人最新到达提示与群消息；
  - 若原方案不再满足约束，立即计算最小改动方案（换店或延后 5 分钟粒度）并经进程内 SSE 推送给在线成员，同时生成可复制的微信群更新文案。

### 8.3 无感本机授权记忆（零注册门槛）

- **默认关闭、显式授权**：`memory_opt_in` 默认为 `false`。只有用户在表单或「我的记忆」页面主动勾选「记住我的偏好，下次约饭自动带入」时，服务端才创建 `memory_profiles` 记录并签发长期高熵 `memory_token`（`HttpOnly; Secure; SameSite=Lax` Cookie，有效期 180 天）。
- **记忆内容**（应用层对称加密存储）：
  - 常用出发地铁站/商圈（`default_origin_hub`）
  - 默认出行方式（地铁/公交/打车/步行/骑行）
  - 常年饮食忌口与口味偏好
  - 默认预算舒适上限（仅作私密默认值，发起时可改）
  - 餐厅收藏与避雷清单（`favorite_poi_ids` / `blocked_poi_ids`）
- **跨设备恢复与彻底掌控**：支持生成/重置一次性可读的「跨设备恢复码（同步链接）」（数据库仅存 SHA-256 哈希），用于换手机或清缓存后找回记忆；「我的记忆」页面支持逐项编辑、关闭开关或一键永久清空所有记录。

### 8.4 轻量定时隐私清理

FastAPI 进程内 APScheduler 每日凌晨 `03:00` 执行 `workers/cleanup.py`：
1. 清理聚会结束满 **30 天** 的临时 `origin_encrypted`、`budget_max_encrypted`、`private_note_encrypted` 字段（仅保留匿名聚合指标，不影响用户本人授权的 `memory_profiles`）；
2. 清理 `poi_cache`、`route_cache`、`weather_cache` 中已过期的缓存行，避免 PostgreSQL 磁盘膨胀。

---

## 9. 核心数据模型与关键 API 契约

### 9.1 实体关系图（ER 图，共 10 张表）

```mermaid
erDiagram
    memory_profiles ||--o{ gatherings : "optional_host_ref"
    gatherings ||--o{ participants : "includes"
    gatherings ||--o{ candidate_restaurants : "evaluates"
    gatherings ||--o{ decision_snapshots : "versions"
    candidate_restaurants ||--o{ route_estimates : "measured_by"
    participants ||--o{ route_estimates : "travels"
    decision_snapshots ||--o{ votes : "receives"
    gatherings ||--o{ analytics_events : "tracks"
    memory_profiles {
        uuid id PK
        string memory_token_hash UK
        string recovery_code_hash UK
        boolean memory_opt_in
        text preferences_encrypted
        timestamp updated_at
    }
    gatherings {
        uuid id PK
        string share_code UK
        uuid host_memory_id FK
        string host_secret_hash
        string mode
        string status
        boolean is_demo
        int revision
        string city
        timestamp target_time
        string strategy
        uuid locked_restaurant_id
        string confirmed_restaurant_id
        string invite_token_hash
        boolean invite_enabled
    }
    participants {
        uuid id PK
        uuid gathering_id FK
        string token_hash UK
        string display_name
        string status
        text origin_encrypted
        text budget_max_encrypted
        text private_note_encrypted
        timestamp earliest_departure_at
        string travel_mode
    }
    decision_snapshots {
        uuid id PK
        uuid gathering_id FK
        int revision
        boolean is_stale
        string outcome_type
        jsonb ranked_options
        jsonb conflict_options
    }
    votes {
        uuid id PK
        uuid snapshot_id FK
        uuid participant_id FK
        int revision
        string option_key
        string stance
    }
    poi_cache {
        string cache_key PK
        string city
        string geohash_5
        jsonb payload
        timestamp expires_at
    }
    route_cache {
        string cache_key PK
        jsonb payload
        timestamp expires_at
    }
    weather_cache {
        string cache_key PK
        jsonb payload
        timestamp expires_at
    }
```

> 注：`candidate_restaurants`、`route_estimates`、`analytics_events` 均为标准外键明细表，共同构成完整的 10 张 PostgreSQL 业务/缓存表。

### 9.2 数据安全与索引要点

- **敏感字段静态加密**：`origin_encrypted`（JSON 含坐标与站名）、`budget_max_encrypted`、`private_note_encrypted`、`preferences_encrypted` 使用 `APP_SECRET_KEY` 派生的对称密钥（Fernet）加密存储；所有 Token 与恢复码（`host_secret`、`invite_token`、`participant_token`、`memory_token`、`recovery_code`）仅存 SHA-256 哈希。
- **关键索引**：
  - `gatherings(share_code)` 唯一索引、`gatherings(status, target_time)` 复合索引；
  - `participants(gathering_id, status)`、`decision_snapshots(gathering_id, revision DESC)`；
  - `votes(snapshot_id, participant_id, option_key)` 唯一索引；
  - `poi_cache(expires_at)`、`route_cache(expires_at)`、`weather_cache(expires_at)`；
  - `analytics_events(event_name, is_demo, created_at)`。

### 9.3 核心 REST + SSE 接口清单

| 分类 | 方法与路径 | 鉴权 | 核心职责 |
| --- | --- | --- | --- |
| **系统** | `GET /healthz` | 公开 | DB 连通性与版本健康检查 |
| **Demo 剧场** | `GET /api/v1/demo/dinner` | 公开 | 获取「周五三人晚餐」初始状态（标注 `is_demo=true`） |
| **Demo 剧场** | `POST /api/v1/demo/dinner/step` | 公开 | 推进剧场阶段（加加班/加预算/切策略/生成群消息），0 外部消耗 |
| **静态站库** | `GET /api/v1/cities/{city}/hubs?q=` | 公开 | 本地重点城市地铁站/热门商圈模糊检索（0 地图 API 消耗） |
| **聚会管理** | `POST /api/v1/gatherings` | 公开（限流） | 创建真实聚会（`solo` 或 `collab`），签发 `host_secret` Cookie |
| **聚会管理** | `GET /api/v1/gatherings/{id}` | Host / 参与者 | 按角色返回**隐私裁剪后**的详情（团内可见耗时，隐藏地址与预算） |
| **自然语言** | `POST /api/v1/gatherings/{id}/chat` | Host | Agent 解析自然语言为 `StatePatch` 并局部更新 + 递增 `revision` + 重算 |
| **决策操作** | `POST /api/v1/gatherings/{id}/recompute` | Host | 切换排序策略、锁定餐厅或手动触发重算 |
| **手动拉店/补全** | `POST /api/v1/gatherings/{id}/restaurants` | Host | 按店名检索或手填候选餐厅、补全缺失人均/营业时间（标 `host_provided`） |
| **协作邀请** | `POST /api/v1/gatherings/{id}/invite/toggle` | Host | 开启/关闭或重置 `invite_token` |
| **免注册填报** | `GET /api/v1/g/{share_code}/public?t=` | `invite_token` | 公开脱敏摘要（仅聚会时间/口味/人数，零个人数据） |
| **免注册填报** | `POST /api/v1/g/{share_code}/participants` | `invite_token` | 免注册提交个人条件，签发 `participant_token` Cookie，触发重算与 SSE |
| **自我管理** | `PATCH /api/v1/g/{share_code}/me` | Participant | 仅修改本人条件或标记临时晚到/去不了（即时重算） |
| **自我管理** | `DELETE /api/v1/g/{share_code}/me` | Participant | 一键撤回并彻底删除本人资料，触发重算 |
| **表态投票** | `POST /api/v1/g/{share_code}/votes` | Host / Participant | 对当前 `revision` 的候选或冲突取舍方案表态 |
| **确认交付** | `POST /api/v1/gatherings/{id}/confirm` | Host | 确认最终方案，生成正式聚会卡片与征询式群消息 |
| **日历导出** | `GET /api/v1/g/{share_code}/calendar.ics` | 公开（确认后） | 导出标准 iCalendar 文件（不含个人起点） |
| **实时同步** | `GET /api/v1/gatherings/{id}/events` | Host / Participant | 进程内 SSE 事件流（`snapshot_updated` / `stale` / `vote_updated`） |
| **V3 天气分析** | `GET /api/v1/gatherings/{id}/weather-analysis` | Host / Participant | 在线实时分析天气影响（30 分钟缓存）与交通/近地铁备选对比 |
| **V3 本机记忆** | `GET / PUT / DELETE /api/v1/memory/profile` | `memory_token` | 查看、授权开启/编辑或彻底清空个人跨次偏好记忆 |
| **V3 记忆恢复** | `POST /api/v1/memory/recover` | 恢复码（限流） | 用跨设备恢复码找回并重新签发 `memory_token` Cookie |
| **统计看板** | `GET /api/v1/admin/metrics` | `ADMIN_TOKEN` | 真实转化漏斗、配额使用率与留存指标（强制排除 Demo） |

**协作局 DTO 裁剪示例**（`GET /api/v1/gatherings/{id}`，受邀参与者「小满」视角）：

```json
{
  "id": "g_019...",
  "mode": "collab",
  "revision": 4,
  "is_stale": false,
  "participants_summary": {
    "total_count": 3,
    "ready_count": 3,
    "members": [
      { "display_name": "我", "status": "ready", "duration_min": 34, "eta": "18:44" },
      { "display_name": "小满", "status": "ready", "duration_min": 25, "eta": "18:40" },
      { "display_name": "阿哲", "status": "ready", "duration_min": 24, "eta": "19:04" }
    ]
  },
  "my_profile": {
    "display_name": "小满",
    "origin_label": "XX站",
    "budget_max": 80,
    "travel_mode": "transit",
    "private_note": "这周想省一点"
  },
  "decision": {
    "outcome_type": "conflict",
    "conflict_summary": "当前预算上限 80 元内没有赶得上 19:00 的候选餐厅",
    "options": [
      {
        "option_key": "keep_budget",
        "restaurant_name": "青禾砂锅",
        "avg_cost_est": 72,
        "max_duration_min": 34,
        "latest_eta": "19:04",
        "suggested_time": "19:05",
        "tradeoff_text": "保留 80 元预算，晚 5 分钟开饭（19:05）",
        "data_quality": { "cost": "verified", "open_hours": "unverified" }
      }
    ]
  }
}
```

> 审计要点：响应体中**完全不存在**「我」与「阿哲」的出发地坐标、站点名、预算上限与私人备注，但清晰保留了三人各自的路程耗时与预计到达时间。

---

## 10. 价值验证指标与可观测性

严格对齐 [product-concept.md](./product-concept.md) 第 7 节的核心判断标准：**发起人愿意把生成的方案发进真实的朋友群，并在下一次约饭时回来用。**

> [!IMPORTANT]
> 所有业务指标查询**默认强制过滤 `is_demo = false`**，并**严格区分** `proposal_confirmed`（已确认方案）与 `group_message_copied`（复制了群消息），因为“复制不等于已经成行”。

| 要验证的问题 | 埋点事件 | 计算口径 / 观察方式 |
| --- | --- | --- |
| **有没有省时间** | `gathering_created`、`proposal_generated` | 从创建真实聚会到生成第一条可发送提议的中位耗时 |
| **推荐是否有用** | `proposal_confirmed`、`group_message_copied` | 确认候选方案率 = `confirmed / generated`；**单独统计**复制群消息率 = `copied / generated` |
| **能否处理变化** | `constraints_changed`、`recompute_resolved` | 条件变动后，保留未变条件并得到“可行解或清晰冲突选项”的成功率 |
| **朋友是否愿意参与** | `invite_opened`、`participant_submitted`、`participant_withdrawn` | 邀请转化率 = `submitted / opened`，并记录主动退出原因分类 |
| **会不会再用** | `gathering_created`（按 `host_memory_id` 或匿名设备键聚合） | 同一发起人 **30 天内**再次创建真实聚会的留存比例 |
| **配额健康度** | `provider_api_called`、`provider_cache_hit` | 高德 POI / 路线月度消耗曲线与缓存命中率 |

内置受 `ADMIN_TOKEN` 保护的 `/admin/metrics` 极简看板页面，支撑上线后“5 位近期确实要组局的朋友真实试用”。

---

## 11. 线上部署与运维架构（4 容器单机方案）

### 11.1 单机 Docker Compose 拓扑

推荐最低服务器配置：**2 vCPU / 2–4 GB RAM / 40 GB SSD**（Ubuntu 22.04/24.04 LTS），仅运行以下 4 个容器：

- `caddy`（80/443 公网入口）：自动 TLS 证书、安全响应头、gzip/zstd 压缩、SSE 路由零缓冲透传（`flush_interval -1`）；
- `web`（Next.js 15 standalone 镜像）：约 150–250 MB 内存；
- `api`（FastAPI + uvicorn 单进程运行，含 SSE 总线 / 令牌桶 / APScheduler 每日清理）：约 200–350 MB 内存；
- `postgres`（PostgreSQL 16-alpine，挂载持久化卷）：约 256–512 MB 内存。

### 11.2 Caddyfile 核心配置要点

```caddyfile
{$DOMAIN} {
    encode gzip zstd

    header {
        Strict-Transport-Security "max-age=31536000; includeSubDomains"
        X-Content-Type-Options "nosniff"
        Referrer-Policy "strict-origin-when-cross-origin"
    }

    handle /api/v1/gatherings/*/events {
        reverse_proxy api:8000 {
            flush_interval -1
        }
    }

    handle /api/* {
        reverse_proxy api:8000
    }

    handle /healthz {
        reverse_proxy api:8000
    }

    handle {
        reverse_proxy web:3000
    }
}
```

### 11.3 精简环境变量清单

| 变量名 | 必填 | 用途说明 |
| --- | :---: | --- |
| `DOMAIN` | 是 | 已解析到服务器的域名（如 `meet.example.com`） |
| `APP_SECRET_KEY` | 是 | 32+ 字节随机密钥（用于敏感字段 Fernet 加密） |
| `ADMIN_TOKEN` | 是 | `/admin/metrics` 管理看板访问口令 |
| `DATABASE_URL` | 是 | PostgreSQL 异步连接串（`postgresql+asyncpg://...`） |
| `DEFAULT_CITIES` | 否 | 预加载本地静态站库城市列表，默认 `beijing,shanghai` |
| `MAP_PROVIDER_MODE` | 是 | `mock`（默认联调/验收）或 `amap`（线上高德单主源） |
| `AMAP_API_KEY` | 线上必填 | 高德开放平台 Web 服务 Key（路径规划 v5 / POI v5 / 天气 v3） |
| `LLM_BASE_URL` | 可选 | OpenAI 兼容 API 基地址 |
| `LLM_API_KEY` | 可选 | LLM 接口密钥（未填时自动启用无 LLM 优雅降级） |
| `LLM_MODEL` | 可选 | 模型名称（如 `deepseek-chat` / `qwen-plus`） |

### 11.4 安全、防刷与运维基线

- **接口防刷保护免费额度**：针对 `POST /api/v1/gatherings`、`.../chat`、`.../recompute`、`.../memory/recover` 启用进程内基于 IP + Session 的滑动窗口限流，防止爬虫耗尽高德 5,000 次/月 POI 配额与 LLM 余额；
- **自动备份**：宿主机 cron 每日凌晨 04:00 执行 `pg_dump | gzip` 并保留最近 14 天备份文件；
- **脱敏结构化日志**：JSON 格式输出 `request_id`、`gathering_id`、`revision`、外部 API 耗时与错误码，**严禁记录坐标、预算上限、私人备注与 Token 明文**；
- **域名与备案提示**：若服务器位于中国大陆机房，绑定域名对外访问 80/443 需提前完成 ICP 备案。

---

## 12. 分阶段研发路线与验收里程碑

研发严格对应 `.sdd/penggemian-final/` 中的 `PLAN-001` ~ `PLAN-006`，按 6 个无环、可独立验证的里程碑推进：

| 里程碑 | 交付范围 | 核心验收标准 |
| --- | --- | --- |
| **PLAN-001 · 基座与决策引擎内核** | 单仓脚手架、ORM/Alembic、加密与日志基座、纯 Python 决策引擎 + 冲突求解器 + 天气评估 | `pytest` 100% 通过「周五三人晚餐」三阶段数值复算与边界用例 |
| **PLAN-002 · 高德数据源与 Agent 编排** | 本地城市站库、四层缓存/限流（2.5 QPS 令牌桶 + Singleflight）、高德 v5/v3 适配器、`StatePatch` + `FactVerifier` + 无 LLM 降级 | Mock HTTP 测试验证配额保护、缓存命中、数值幻觉拦截与无 Key 降级 |
| **PLAN-003 · V1 API 与工作台/剧场前端** | V1 全部接口、首页双入口、完整「周五三人晚餐」剧场、结构化工作台、手动拉店/补全、群消息与导航深链 | 零登录可走通剧场 4 步并完成真实城市约饭（`mock` 与 `amap` 模式）到复制群消息 |
| **PLAN-004 · V2 多人协作、隐私隔离与 SSE** | 邀请开关与脱敏 OG、免注册填报/修改/撤回、团内耗时透明+地址预算隔离、`revision` 乐观锁与 `stale`、SSE、投票、`.ics` | 审计单测确保他人响应零泄露起点/预算/备注；并发冲突返回 `409` 与待复核状态 |
| **PLAN-005 · V3 在线天气/变动分析与本机记忆** | `weather-analysis` 接口与页面提醒卡、临时退出/晚到即时重算、`memory_token` 授权记忆与跨设备恢复码 | 模拟恶劣天气给出交通/近地铁对比；停用或清空记忆后数据库记录彻底清除 |
| **PLAN-006 · 埋点看板、清理与 4 容器部署** | `/admin/metrics` 看板（排除 Demo）、每日 03:00 隐私/缓存清理、4 容器 Compose + Caddyfile + 备份脚本 | `docker compose config` 校验通过，端到端冒烟与回滚步骤演练完成 |
