# 碰个面（终版）任务清单

## 开发任务

### TASK-001：初始化后端工程骨架、配置与安全/日志/并发基座

- 状态：[x]
- 模块 / 包：`backend/app/core`、`backend/pyproject.toml`
- 目标路径或符号：`backend/pyproject.toml`、`backend/app/core/{config,security,logging,rate_limit,event_bus,exceptions}.py`、`backend/app/main.py`、`backend/app/api/health.py`
- 追溯至：NFR-002、NFR-003、NFR-005、NFR-006、DES-001、DES-007、DES-008、PLAN-001
- 依赖：无
- 可并行：TASK-002、TASK-003
- 实施边界：
  - 使用 `uv` 初始化 Python 3.12+/3.13 FastAPI 工程（含 Pydantic v2、SQLAlchemy 2.0 async、asyncpg、Alembic、httpx、cryptography、APScheduler、pytest、ruff）；
  - 实现配置读取、Fernet 对称加密、SHA-256 哈希、脱敏 JSON 日志（禁止输出坐标/预算/备注/Token）、滑动窗口限流、进程内 `EventBus`（`asyncio.Queue`）与 `/healthz`；
  - 不编写具体聚会业务逻辑。
- 完成标准：
  - `backend/` 依赖安装完整，`/healthz` 与脱敏日志/加密/哈希基础单测通过，不出现明文敏感字段日志。
- 验证方式：
  - 命令或方法：`uv run --directory backend ruff check .` 与 `uv run --directory backend pytest tests/test_core_security.py`
  - 预期结果：lint 零错误；加密往返、哈希校验、敏感日志脱敏与限流拦截测试全部通过。

### TASK-002：建立重点城市本地地铁站与热门商圈静态库

- 状态：[x]
- 模块 / 包：`data/cities`、`backend/app/providers/city_hubs.py`
- 目标路径或符号：`data/cities/beijing.json`、`data/cities/shanghai.json`、`backend/app/providers/city_hubs.py`（`CityHubRegistry.search_hubs`）
- 追溯至：REQ-003、NFR-001、DES-004、PLAN-001
- 依赖：无
- 可并行：TASK-001、TASK-003
- 实施边界：
  - 构建统一 JSON Schema 的城市静态站库（含名称、拼音/简称别名、GCJ-02 经纬度、商圈标签、`adcode`、`city_code`），首期默认北京与上海核心换乘站和热门商圈；
  - 实现内存中模糊检索（支持中文简称与别名），响应 `< 20ms`；
  - 不调用任何外部地图 API。
- 完成标准：
  - 支持按 `city` 与关键字快速检索站点，未收录城市安全返回空列表以触发上层回退高德。
- 验证方式：
  - 命令或方法：`uv run --directory backend pytest tests/test_city_hubs.py`
  - 预期结果：模糊匹配准确且耗时 `< 20ms`，未知城市返回 `[]` 且无异常。

### TASK-003：实现纯 Python 确定性决策引擎与黄金测试集

- 状态：[x]
- 模块 / 包：`backend/app/engine`
- 目标路径或符号：`backend/app/engine/{types,demo_data,validator,ranker,conflict_resolver,weather_impact}.py`、`backend/tests/{test_engine_golden,test_engine_weather}.py`
- 追溯至：REQ-002、REQ-005、REQ-006、REQ-007、REQ-014、NFR-001、DES-003、DES-005、DES-010、PLAN-001
- 依赖：无
- 可并行：TASK-001、TASK-002
- 实施边界：
  - 严格零外部 IO；实现 `must`/`prefer`/`any` 三级约束、`SATISFIED`/`VIOLATED`/`UNVERIFIED` 三态核对（营业时段默认覆盖用餐 90 分钟）；
  - 实现 `minimax`（默认）/`min_total`/`prioritize_member` 排序、`UNVERIFIED` 降权、量化差异解释、`locked_restaurant_id` 锁店模式及冲突四路径求解（保预算 5 分钟粒度向上取整上限 45 分钟 vs 保时间最小超支）；
  - 实现 `assess_weather_impact`（检测恶劣天气对步行 > 800m 或骑行成员的影响）；
  - 固化「周五三人晚餐」黄金数据并验证单次计算 `< 5ms`。
- 完成标准：
  - 三阶段黄金案例与 `docs/product-concept.md` 数值 100% 一致，无任何外部依赖。
- 验证方式：
  - 命令或方法：`uv run --directory backend pytest tests/test_engine_golden.py tests/test_engine_weather.py`
  - 预期结果：巷里小馆（29 分钟/81 vs 75，多 6 少 21）→ 18:40 切松风小厨（19:09 vs 18:55）→ ≤80 元二选一（青禾 19:04→19:05 晚 5 分钟 vs 松风 96 元提高 16 元）及锁店/未确认/天气断言全部通过且耗时 `< 5ms`。

### TASK-004：设计 PostgreSQL 11 张表 ORM 模型与 Alembic 初始迁移

- 状态：[x]
- 模块 / 包：`backend/app/models`、`backend/alembic`
- 目标路径或符号：`backend/app/models/{base,memory,gathering,participant,restaurant,snapshot,vote,cache,analytics}.py`、`backend/alembic/versions/0001_initial.py`
- 追溯至：REQ-011、REQ-012、REQ-013、REQ-015、NFR-002、NFR-003、DES-001、DES-007、DES-008、DES-011、DES-012、PLAN-001
- 依赖：TASK-001
- 可并行：无
- 实施边界：
  - 按技术方案 §4.3 定义全部 11 张表、外键、唯一索引（`share_code`、`token_hash`、`memory_token_hash`、`recovery_code_hash`、`votes(snapshot_id, participant_id, option_key)`）与 TTL/统计索引；
  - 敏感字段使用 `Text` 密文列（`origin_encrypted`、`budget_max_encrypted`、`private_note_encrypted`、`preferences_encrypted`）；
  - 提供完整 `upgrade` 与 `downgrade` 函数。
- 完成标准：
  - Alembic 脚本可正向建表并干净回滚（可在 SQLite/PostgreSQL 测试库校验元数据与语法）。
- 验证方式：
  - 命令或方法：`uv run --directory backend pytest tests/test_models_metadata.py` 与 `uv run --directory backend ruff check app/models alembic`
  - 预期结果：11 张表与全部关键唯一/复合索引校验通过，无 lint 错误。

### TASK-005：实现 Provider 抽象、持久缓存、2.5 QPS 令牌桶与 Singleflight

- 状态：[x]
- 模块 / 包：`backend/app/providers`
- 目标路径或符号：`backend/app/providers/{base,cache,limiter,mock}.py`
- 追溯至：REQ-003、REQ-004、NFR-003、DES-004、PLAN-002
- 依赖：TASK-001、TASK-004
- 可并行：TASK-007
- 实施边界：
  - 定义 `LocationProvider`/`RoutingProvider`/`WeatherProvider`/`CacheStore`/`RateLimiter` 协议；
  - 实现进程内 LRU + PostgreSQL 缓存表（POI 7–14 天、路线分桶 24h、天气 30m）、异步令牌桶（软限 2.5 QPS）、`asyncio.Future` Singleflight 同键合并与配额计数熔断（80% 告警 / 98% 仅缓存模式）；
  - 实现零网络消耗 `DemoMockProvider`。
- 完成标准：
  - 并发相同缓存键仅触发 1 次上游函数调用，限流速率 ≤ 2.5 QPS，配额达 98% 时不再放行上游请求。
- 验证方式：
  - 命令或方法：`uv run --directory backend pytest tests/test_provider_infra.py`
  - 预期结果：Singleflight、缓存命中/过期、2.5 QPS 限流与 80%/98% 熔断断言全绿。

### TASK-006：实现高德单主源适配器（路径规划 v5 / POI v5 / 天气 v3）

- 状态：[x]
- 模块 / 包：`backend/app/providers/amap.py`
- 目标路径或符号：`backend/app/providers/amap.py`（`AmapProvider`）
- 追溯至：REQ-004、REQ-005、REQ-014、NFR-003、DES-004、PLAN-002
- 依赖：TASK-002、TASK-005
- 可并行：TASK-007
- 实施边界：
  - 接入高德路径规划 v5（公交传 `date`/`time`/`strategy`/`show_fields=cost`，返回总耗时与步行距离；支持驾车/步行/骑行）、POI 搜索 v5（`show_fields=business`，提取 `cost`/`opentime_today`/`opentime_week`/`rating`/`tag`/`business_area`/`tel`；缺失项保留 `None` 不编造）、天气 v3（`extensions=base/all`）；
  - 实现两阶段中心商圈收敛与 Top 6–8 候选路线矩阵预算控制；
  - 统一处理上游超时、配额超限错误码与 GCJ-02 坐标校验。
- 完成标准：
  - 全部解析与异常降级逻辑由 `httpx.MockTransport` 测试验证，不依赖真实高德 Key。
- 验证方式：
  - 命令或方法：`uv run --directory backend pytest tests/test_providers_amap.py`
  - 预期结果：v5 公交/POI/v3 天气参数与解析断言全绿，缺失字段保持 `None`，超限错误正确映射并触发降级。

### TASK-007：实现 Agent 编排层、`FactVerifier` 与确定性群消息/日历生成器

- 状态：[x]
- 模块 / 包：`backend/app/agent`、`backend/app/services/export.py`
- 目标路径或符号：`backend/app/agent/{schemas,llm_client,patcher,fact_verifier,templates}.py`、`backend/app/services/export.py`
- 追溯至：REQ-008、REQ-009、NFR-004、DES-006、DES-009、PLAN-002
- 依赖：TASK-001、TASK-003
- 可并行：TASK-005、TASK-006
- 实施边界：
  - 实现 OpenAI 兼容网关（`temperature=0.1`、12s 超时、最多重试 1 次），将自然语言抽取为增量 `StatePatch` JSON Schema（含最少追问 `clarification_needed`）；
  - 实现 `FactVerifier`：校验文本中金额/分钟数/时刻严格属于引擎白名单，且存在让步时群消息末尾必含征询句式，任一失败自动回退确定性模板；
  - 未配置 `LLM_API_KEY` 时平滑降级；
  - 实现高德默认 + 百度/腾讯 Web 备用导航 URI 及不含个人起点的标准 `.ics` 文件导出。
- 完成标准：
  - Mock LLM 验证“阿哲晚半小时”仅输出针对阿哲的补丁；幻觉数值与缺征询句式 100% 被拦截回退。
- 验证方式：
  - 命令或方法：`uv run --directory backend pytest tests/test_agent_verifier.py tests/test_export.py`
  - 预期结果：局部 Patch、白名单拦截、无 Key 降级、导航 URI 与 `.ics` 格式断言全绿。

### TASK-008：实现 V1 核心聚会服务与 REST API（含 Demo 剧场与手动拉店补全）

- 状态：[x]
- 模块 / 包：`backend/app/services/gathering.py`、`backend/app/api/{demo,cities,gatherings}.py`、`backend/app/schemas/`
- 目标路径或符号：`GET/POST /api/v1/demo/dinner*`、`GET /api/v1/cities/{city}/hubs`、`POST/GET /api/v1/gatherings*`、`POST .../chat`、`POST .../recompute`、`POST .../restaurants`、`POST .../confirm`、`GET /api/v1/g/{share_code}/calendar.ics`
- 追溯至：REQ-002、REQ-003、REQ-005、REQ-006、REQ-007、REQ-008、REQ-009、NFR-004、DES-002、DES-005、DES-006、DES-009、PLAN-003
- 依赖：TASK-004、TASK-006、TASK-007
- 可并行：TASK-009
- 实施边界：
  - 实现 Demo 剧场 4 步零外部调用接口；
  - 实现 `solo`/`collab` 创建（签发 `host_secret` Cookie）、自然语言局部修改、排序策略切换、锁店重算、手动拉店/补全字段（标 `host_provided`）与确认导出；
  - 所有估算金额与耗时响应字段显式携带 `is_estimate=true` 及来源说明。
- 完成标准：
  - `mock` 模式下完整走通 Demo 4 步与单人真实聚会端到端 API 流程。
- 验证方式：
  - 命令或方法：`uv run --directory backend pytest tests/test_v1_api.py`
  - 预期结果：全部 V1 接口状态码、数据落库、补全重算、Demo 0 外部调用断言全绿。

### TASK-009：初始化 Next.js 15 前端骨架、首页双入口与 `/demo` 交互剧场

- 状态：[x]
- 模块 / 包：`web/`
- 目标路径或符号：`web/package.json`、`web/src/lib/{api,types,nav_links}.ts`、`web/src/app/{layout,page,demo/page}.tsx`、`web/src/components/{DemoTheater,CandidateCard,ConflictChoiceCard,GroupMessageModal}.tsx`
- 追溯至：REQ-001、REQ-002、REQ-009、NFR-006、DES-002、DES-009、PLAN-003
- 依赖：无（对齐 `docs/design.md` §9.3 接口契约）
- 可并行：TASK-008
- 实施边界：
  - 使用 `pnpm` 初始化 Next.js 15（App Router + TypeScript + Tailwind CSS）移动优先界面；
  - 首页仅呈现「大家从哪儿出发，想几点见？」与「发起约饭」「试试三人晚餐」双入口；
  - `/demo` 常驻「模拟演示数据」标识，完整交互 4 步剧场（初始推荐 → 阿哲 18:40 → 小满 ≤ 80 冲突二选一 → 复制征询式群消息）。
- 完成标准：
  - 前端类型检查、lint 与生产构建零错误，移动端视口（390px）布局无溢出。
- 验证方式：
  - 命令或方法：`pnpm --dir web tsc --noEmit` 与 `pnpm --dir web lint` 与 `pnpm --dir web build`
  - 预期结果：三项命令退出码均为 `0`。

### TASK-010：实现 V1 真实聚会结构化工作台前端页面

- 状态：[x]
- 模块 / 包：`web/src/app/new`、`web/src/app/host/[id]`、`web/src/components/`
- 目标路径或符号：`web/src/app/new/page.tsx`、`web/src/app/host/[id]/page.tsx`、`web/src/components/{HubPicker,StrategyTabs,QuickChatBar,ManualRestaurantDialog}.tsx`
- 追溯至：REQ-003、REQ-005、REQ-006、REQ-007、REQ-008、REQ-009、NFR-004、DES-002、DES-005、DES-006、PLAN-003
- 依赖：TASK-008、TASK-009
- 可并行：无
- 实施边界：
  - 上方提供可选一句话自然语言开局框，主体为结构化表单（城市/地铁站模糊选择/时间/出发时间/交通方式/预算/忌口）；
  - 结果页展示首选+备选、估算标注、「待确认」与补全/手动拉店弹窗、三种策略切换与差异说明、底部轻指令栏（无 LLM 时友好降级提示）、锁店按钮、群消息复制与高德/百度/腾讯导航入口。
- 完成标准：
  - 在 `mock` 模式下可从首页点击「发起约饭」完整操作到复制群消息并打开导航链接。
- 验证方式：
  - 命令或方法：`pnpm --dir web tsc --noEmit` 与 `pnpm --dir web build`
  - 预期结果：零类型错误、构建通过。

### TASK-011：实现 V2 字段级隐私 DTO 投影、邀请协作与自我撤回 API

- 状态：[x]
- 模块 / 包：`backend/app/services/{privacy,collaboration}.py`、`backend/app/schemas/views.py`、`backend/app/api/collab.py`
- 追溯至：REQ-010、REQ-011、NFR-002、DES-007、PLAN-004
- 依赖：TASK-008
- 可并行：TASK-013（契约先行时）
- 实施边界：
  - 建立四个严格隔离的 Pydantic 输出 Schema（`PublicGatheringSummary`、`CollabParticipantView`、`CollabHostView`、`SoloHostView`）；
  - 在 `collab` 模式下物理裁剪他人及发起人视图里的 `origin_coord`/`origin_label`/`budget_max`/`private_note`，脱敏冲突文案不点名是谁；**团内透明展示昵称与 `duration_min`/`eta`**；
  - 实现邀请开启/关闭/重置 `invite_token`（旧链接返回 `403`）、免注册填报签发 `participant_token` Cookie、`PATCH /me` 与 `DELETE /me` 一键撤回删除。
- 完成标准：
  - 自动化审计测试遍历响应 JSON 全文，确认绝不包含其他成员的坐标/站名/预算/备注值或敏感键名。
- 验证方式：
  - 命令或方法：`uv run --directory backend pytest tests/test_privacy_dto.py`
  - 预期结果：隐私隔离、403 拦截、团内耗时可见、自我撤回删除与重算断言 100% 通过。

### TASK-012：实现 V2 `revision` 乐观锁、`stale`、投票与进程内 SSE 广播

- 状态：[x]
- 模块 / 包：`backend/app/services/collaboration.py`、`backend/app/api/collab.py`
- 追溯至：REQ-012、REQ-013、NFR-001、DES-008、PLAN-004
- 依赖：TASK-011
- 可并行：TASK-013
- 实施边界：
  - 所有影响决策的写入校验 `expected_revision` 并在事务内执行 `UPDATE ... SET revision = revision + 1 WHERE id = ? AND revision = ?`，冲突返回 `409 Conflict`；
  - 变更时将旧 `decision_snapshots` 标为 `is_stale=true` 并经进程内 `EventBus` 推送 SSE（`snapshot_updated` / `stale` / `vote_updated`），推送 payload 同样经角色隐私 DTO 投影；
  - 实现 `POST /api/v1/g/{share_code}/votes`（支持 `赞成`/`勉强接受`/`不行` + 备注），按快照 `revision` 隔离旧票。
- 完成标准：
  - 双请求并发提交同版本时仅一笔成功、另一笔 `409`；在线 SSE 订阅者在 `< 200ms` 收到裁剪后事件；旧票保留历史但在新 `revision` 下置灰。
- 验证方式：
  - 命令或方法：`uv run --directory backend pytest tests/test_collab_concurrency.py`
  - 预期结果：并发乐观锁、SSE 广播隐私裁剪、投票唯一键覆盖与旧票 `stale` 标记断言全部通过。

### TASK-013：实现 V2 多人协作、OG 预览卡片、投票与正式聚会卡片前端

- 状态：[x]
- 模块 / 包：`web/src/app/g/[code]`、`web/src/lib/sse.ts`、`web/src/components/`
- 目标路径或符号：`web/src/app/g/[code]/page.tsx`（含 `generateMetadata` 输出脱敏 OG）、`web/src/lib/sse.ts`、`web/src/components/{InvitePanel,ParticipantForm,VoteBar,ConfirmedCard}.tsx`
- 追溯至：REQ-010、REQ-011、REQ-012、REQ-013、REQ-009、DES-007、DES-008、DES-009、PLAN-004
- 依赖：TASK-010、TASK-011、TASK-012
- 可并行：无
- 实施边界：
  - 实现免注册填报页（展示隐私提示“出发地与预算仅用于计算，不会公开给他人”）、本人条件编辑/一键撤回、团内耗时对比条、`stale (待复核)` 横幅与 SSE 自动刷新；
  - 实现发起人邀请二维码/链接/开关重置面板、表态投票栏、正式聚会卡片（含本人导航深链 + `.ics` 下载 + 群消息复制）；
  - SSR `generateMetadata` 仅输出聚会时间/口味/人数摘要，零个人数据。
- 完成标准：
  - 微信/飞书抓取 OG 不含任何隐私信息；前端类型与构建全绿。
- 验证方式：
  - 命令或方法：`pnpm --dir web tsc --noEmit` 与 `pnpm --dir web build`
  - 预期结果：退出码为 `0`，OG 元数据仅含脱敏聚会摘要。

### TASK-014：实现 V3 天气在线实时分析与成员退出/晚到即时重算

- 状态：[x]
- 模块 / 包：`backend/app/api/weather.py`、`backend/app/services/weather.py`、`web/src/components/WeatherAlertBanner.tsx`
- 追溯至：REQ-014、DES-010、PLAN-005
- 依赖：TASK-006、TASK-012、TASK-013
- 可并行：TASK-015
- 实施边界：
  - 实现 `GET /api/v1/gatherings/{id}/weather-analysis`（走 `weather_cache` 30 分钟 TTL，调用 `assess_weather_impact`）；
  - 存在恶劣天气影响步行 > 800m 或骑行成员时，实时返回切地铁/打车估时与距地铁口更近的备选餐厅对比，并生成带天气提醒的可复制群消息；
  - 在 `PATCH /api/v1/g/{share_code}/me` 支持“临时去不了 / 晚到 X 分钟”快捷操作并即时递增 `revision` 推送 SSE；
  - 前端在聚会详情页顶部并行拉取并展示天气提醒卡（无外部推送、无后台天气轮询）。
- 完成标准：
  - 模拟中雨且含步行 > 800m 成员时准确返回对比方案；二次请求命中 30 分钟缓存。
- 验证方式：
  - 命令或方法：`uv run --directory backend pytest tests/test_weather_analysis.py` 与 `pnpm --dir web build`
  - 预期结果：天气判定、缓存命中、带天气提醒群消息与成员退出重算断言全绿，前端构建通过。

### TASK-015：实现 V3 无感本机授权记忆、跨设备恢复码与 `/memory` 管理页

- 状态：[x]
- 模块 / 包：`backend/app/services/memory.py`、`backend/app/api/memory.py`、`web/src/app/memory/page.tsx`
- 追溯至：REQ-015、NFR-002、DES-011、PLAN-005
- 依赖：TASK-004、TASK-009
- 可并行：TASK-014
- 实施边界：
  - 实现 `GET / PUT / DELETE /api/v1/memory/profile` 与 `POST /api/v1/memory/recover`（IP 限流）；
  - 默认 `memory_opt_in=false`，仅在用户主动勾选授权后签发 180 天 `memory_token` Cookie 并将偏好 JSON Fernet 加密存储；
  - 支持生成/重置可读一次性跨设备恢复码（库内仅存 SHA-256 哈希）；
  - 新建聚会与填报表单自动预填已授权的常用站/出行方式/忌口/预算默认值；`/memory` 页支持逐项编辑、停用与一键彻底删除。
- 完成标准：
  - 未勾选绝不写入数据库；恢复码换设备可重新签发 Cookie 且重置后旧码失效；`DELETE` 后记录彻底清空。
- 验证方式：
  - 命令或方法：`uv run --directory backend pytest tests/test_memory_and_cleanup.py -k memory` 与 `pnpm --dir web build`
  - 预期结果：授权开关、加密落库、恢复码重置与彻底清空断言全绿。

### TASK-016：实现价值验证埋点、`/admin/metrics` 看板与每日 `03:00` 轻清理

- 状态：[x]
- 模块 / 包：`backend/app/services/metrics.py`、`backend/app/api/admin.py`、`backend/app/workers/cleanup.py`、`web/src/app/admin/metrics/page.tsx`
- 追溯至：REQ-015、NFR-003、NFR-005、DES-012、PLAN-006
- 依赖：TASK-008、TASK-012、TASK-015
- 可并行：TASK-017
- 实施边界：
  - 补齐 `analytics_events` 埋点写入（`gathering_created`、`proposal_generated`、`proposal_confirmed`、`group_message_copied`、`constraints_changed`、`recompute_resolved`、`invite_opened`、`participant_submitted`、`participant_withdrawn`、`provider_api_called`、`provider_cache_hit`），全部携带 `is_demo`；
  - 实现受 `ADMIN_TOKEN`（`hmac.compare_digest`）保护的 `/api/v1/admin/metrics` 及 `/admin/metrics` 看板页：强制过滤 `is_demo=false`，严格区分确认率与单独复制率，展示高德配额曲线与 30 天留存；
  - 在 `api` lifespan 注册 APScheduler 每日 `03:00` 执行 `cleanup.py`：清理结束满 30 天聚会的临时密文字段与过期缓存行（保留已授权 `memory_profiles` 与匿名聚合指标）。
- 完成标准：
  - Demo 事件不计入真实漏斗；无/错 `ADMIN_TOKEN` 返回 `401`；清理任务不误删未满 30 天数据与个人记忆。
- 验证方式：
  - 命令或方法：`uv run --directory backend pytest tests/test_metrics.py tests/test_memory_and_cleanup.py`
  - 预期结果：指标过滤、确认/复制分离、权限校验与 30 天清理边界测试全绿。

### TASK-017：编写 4 容器 Docker Compose、Caddyfile、自动备份脚本与 README

- 状态：[ ]
- 模块 / 包：`deploy/`、`backend/Dockerfile`、`web/Dockerfile`、`README.md`
- 目标路径或符号：`backend/Dockerfile`、`web/Dockerfile`、`deploy/{docker-compose.yml,Caddyfile,.env.example,scripts/backup.sh}`、`README.md`
- 追溯至：NFR-005、DES-001、DES-012、PLAN-006
- 依赖：TASK-010、TASK-013、TASK-014、TASK-015、TASK-016
- 可并行：无
- 实施边界：
  - 仅编排 `caddy`、`web`、`api`（`--workers 1`）、`postgres` 4 个容器（绝不包含 Redis 或独立 Worker 容器）；
  - `Caddyfile` 启用自动 HTTPS、安全响应头及 `/api/v1/gatherings/*/events` 的 `flush_interval -1`；
  - `.env.example` 与 `docs/design.md` §11.3 完全一致；提供 `backup.sh`（`pg_dump | gzip` 保留 14 天）与完整本地开发/线上部署/回滚手册 `README.md`。
- 完成标准：
  - Compose 配置合法且不包含已砍掉的组件或环境变量。
- 验证方式：
  - 命令或方法：`docker compose -f deploy/docker-compose.yml --env-file deploy/.env.example config`
  - 预期结果：配置渲染退出码 `0`，服务列表精确为 `caddy`、`web`、`api`、`postgres`。

### TASK-018：执行全量质量检查、构建校验与端到端冒烟验收

- 状态：[ ]
- 模块 / 包：全仓
- 目标路径或符号：`backend/`、`web/`、`deploy/`
- 追溯至：REQ-001–REQ-015、NFR-001–NFR-006、DES-001–DES-012、PLAN-006
- 依赖：TASK-016、TASK-017
- 可并行：无
- 实施边界：
  - 运行全量后端 lint/单测/集成测试、前端类型/lint/构建、Compose 配置检验；
  - 验证 `mock` 模式下 Demo 剧场 4 步、单人建局、多人协作隐私隔离、天气在线分析、记忆存取删、看板过滤全链路通过；
  - 记录实测结果与上线前需用户填入的 3 项配置（`DOMAIN`、`AMAP_API_KEY`、可选 `LLM_API_KEY`）。
- 完成标准：
  - 全部自动化检查退出码 `0`，零未处理异常与隐私泄露。
- 验证方式：
  - 命令或方法：`uv run --directory backend ruff check .`；`uv run --directory backend pytest`；`pnpm --dir web tsc --noEmit`；`pnpm --dir web lint`；`pnpm --dir web build`；`docker compose -f deploy/docker-compose.yml --env-file deploy/.env.example config`
  - 预期结果：所有命令全部通过，关键冒烟路径验证截图或输出记录完整。

## 覆盖矩阵

| REQ / NFR | DES | PLAN | TASK | 是否覆盖 |
| --- | --- | --- | --- | --- |
| REQ-001 | DES-002 | PLAN-003 | TASK-009, TASK-018 | 是 |
| REQ-002 | DES-002, DES-003 | PLAN-001, PLAN-003 | TASK-003, TASK-008, TASK-009, TASK-018 | 是 |
| REQ-003 | DES-002, DES-004 | PLAN-001, PLAN-002, PLAN-003 | TASK-002, TASK-005, TASK-008, TASK-010, TASK-018 | 是 |
| REQ-004 | DES-004 | PLAN-002 | TASK-005, TASK-006, TASK-018 | 是 |
| REQ-005 | DES-005 | PLAN-001, PLAN-003 | TASK-003, TASK-006, TASK-008, TASK-010, TASK-018 | 是 |
| REQ-006 | DES-003 | PLAN-001 | TASK-003, TASK-008, TASK-010, TASK-018 | 是 |
| REQ-007 | DES-003 | PLAN-001 | TASK-003, TASK-008, TASK-010, TASK-018 | 是 |
| REQ-008 | DES-006 | PLAN-002, PLAN-003 | TASK-007, TASK-008, TASK-010, TASK-018 | 是 |
| REQ-009 | DES-009 | PLAN-002, PLAN-003, PLAN-004 | TASK-007, TASK-008, TASK-009, TASK-010, TASK-013, TASK-018 | 是 |
| REQ-010 | DES-007 | PLAN-004 | TASK-011, TASK-013, TASK-018 | 是 |
| REQ-011 | DES-007 | PLAN-001, PLAN-004 | TASK-004, TASK-011, TASK-013, TASK-018 | 是 |
| REQ-012 | DES-008 | PLAN-001, PLAN-004 | TASK-004, TASK-012, TASK-013, TASK-018 | 是 |
| REQ-013 | DES-008 | PLAN-004 | TASK-004, TASK-012, TASK-013, TASK-018 | 是 |
| REQ-014 | DES-010 | PLAN-001, PLAN-005 | TASK-003, TASK-006, TASK-014, TASK-018 | 是 |
| REQ-015 | DES-011, DES-012 | PLAN-005, PLAN-006 | TASK-004, TASK-015, TASK-016, TASK-018 | 是 |
| NFR-001 | DES-003, DES-008 | PLAN-001, PLAN-004 | TASK-002, TASK-003, TASK-012, TASK-018 | 是 |
| NFR-002 | DES-007, DES-011 | PLAN-001, PLAN-004, PLAN-005 | TASK-001, TASK-004, TASK-011, TASK-015, TASK-018 | 是 |
| NFR-003 | DES-004, DES-012 | PLAN-001, PLAN-002, PLAN-006 | TASK-001, TASK-004, TASK-005, TASK-006, TASK-016, TASK-018 | 是 |
| NFR-004 | DES-006 | PLAN-002, PLAN-003 | TASK-007, TASK-008, TASK-010, TASK-018 | 是 |
| NFR-005 | DES-001, DES-012 | PLAN-006 | TASK-001, TASK-016, TASK-017, TASK-018 | 是 |
| NFR-006 | DES-001 | PLAN-001, PLAN-003, PLAN-006 | TASK-001, TASK-009, TASK-018 | 是 |

## 最终整体验证

- [ ] 新增与受影响 `pytest` 全部通过。
- [ ] `ruff check` 与 `pnpm --dir web tsc --noEmit` / `lint` / `build` 全部通过。
- [ ] 兼容性、数据库迁移、`alembic downgrade` 回滚与 4 容器 Compose 校验已核对。
- [ ] 范围内所有 `REQ-*` / `NFR-*` 均已被至少一个 `TASK-*` 覆盖（21/21 全覆盖）。
