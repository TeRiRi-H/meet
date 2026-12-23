# 碰个面（终版）技术方案

## 1. 文档状态与输入

- 状态：已确认（与 `docs/design.md` v2.0 定稿版一致）
- 需求文档：`requirements.md`（`REQ-001` ~ `REQ-015`、`NFR-001` ~ `NFR-006`）
- 扫描范围：项目根目录全仓（当前为绿地仓库，仅含 `docs/`）

## 2. 当前实现与代码证据

| 证据 ID | 路径与符号 | 已确认行为 | 对方案的影响 |
| --- | --- | --- | --- |
| EVD-001 | `docs/product-concept.md` §3 | 定义「周五三人晚餐」三阶段完整数值：76/92/72/96 元、8/17/50 等用时、75 vs 81（多 6 / 少 21）、18:40→19:09 vs 18:55、≤80 元二选一（19:04→19:05 晚 5 分钟 vs 96 元多 16 元） | 固化为 `backend/tests/test_engine_golden.py` 强制回归基准 |
| EVD-002 | `docs/design.md` v2.0 §0–§12 | 确立五轮 Brainstorming 收敛后的 4 容器精简栈、高德单主源、团内耗时透明/地址预算保密、无外部推送 V3 架构 | 所有模块边界、数据表与 API 契约严格以此为准 |
| EVD-003 | 工作区根扫描 | 仅存在 `.git/` 与 `docs/`，无 `backend/`、`web/`、`data/`、`deploy/` 业务代码 | 无需存量兼容迁移，可直接建立干净单仓结构 |
| EVD-004 | 工具链探测 | `Python 3.13.11`、`uv 0.10.2`、`Node v24.20.0`、`pnpm 10.30.3`、`Docker 29.8.0` | `backend` 选 `uv` 管理，`web` 选 `pnpm` 管理，容器用 Compose v2 |

## 3. 方案概览与核心决策

| ID | 关联 REQ / NFR | 决策内容 | 决策理由 | 备选方案与权衡 |
| --- | --- | --- | --- | --- |
| DES-001 | NFR-005, NFR-006 | 采用 **4 容器单机精简栈**：`caddy` + `web`（Next.js 15 standalone）+ `api`（FastAPI 单进程）+ `postgres`（PostgreSQL 16）。 | 运维成本与内存占用减半（适配 2C2G/2C4G）；一库兼顾业务表与持久缓存；保留内部接口以便未来扩容。 | 放弃 6 容器栈（Redis + 独立 Worker 对个人单机项目过度设计）；放弃纯 TS 单体（Python 更契合纯引擎与 Agent）。 |
| DES-002 | REQ-001, REQ-002, REQ-003 | 前端采用 **结构化协同工作台 + 轻量自然语言入口**，首屏双入口，`/demo` 完全基于后端/内存固定数据零外部消耗。 | 微信群 H5 点开即用效率最高，避免对话刷屏和依赖 LLM 延迟。 | 放弃 AI 聊天窗主导（不适合多人隐私表单录入与方案横向比对）。 |
| DES-003 | REQ-006, REQ-007, NFR-001 | `backend/app/engine/` 保持**纯 Python 零 IO 设计**，实现 `must/prefer/any` 分级、`SATISFIED/VIOLATED/UNVERIFIED` 三态、三种排序目标、锁店模式与冲突四路径求解。 | 计算 `< 5ms`、100% 可复算、不依赖 LLM 或数据库即可做黄金数据单元测试。 | 放弃由 LLM 直接计算或推荐排序（易产生算错时间/编造价格幻觉）。 |
| DES-004 | REQ-003, REQ-004, NFR-003 | 数据源采用 **高德单主源 + 本地重点城市静态库 + 进程内/PostgreSQL 四层配额防线**（2.5 QPS 异步令牌桶 + `asyncio.Future` Singleflight + 7–14 天 POI 缓存 / 24h 路线分桶缓存 / 30m 天气缓存），保留 `LocationProvider`/`RoutingProvider`/`WeatherProvider` 协议。 | 首版仅需 1 个 Key 跑通全国；有效保护高德 5,000 次/月 POI 与 3 QPS 限制。 | 首版放弃双源混搭百度 POI（减少双 Key 维护与 `BD-09 ↔ GCJ-02` 联调复杂度），保留扩展口。 |
| DES-005 | REQ-005 | 缺失人均/营业时间/忌口标签绝不猜测，标记 `UNVERIFIED` 并排在已核验项之后；提供 `POST /api/v1/gatherings/{id}/restaurants` 支持按店名拉店或手填补全（`source='host_provided'`）。 | 保障产品诚实性与数据残缺时的实用闭环。 | 放弃用 LLM 估算人均价格或忽略缺失项直接当作满足。 |
| DES-006 | REQ-008, NFR-004 | 通过 OpenAI 兼容网关（`temperature=0.1`、12s 超时）将自然语言抽取为增量 `StatePatch` JSON；润色文案强制经 `FactVerifier` 数字白名单与征询句式校验；无 Key 或异常自动回退表单/模板。 | 杜绝整份状态覆盖与数值幻觉，确保 LLM 故障不拖垮主流程。 | 放弃非结构化自由对话修改状态。 |
| DES-007 | REQ-010, REQ-011, NFR-002 | 免注册 Cookie 体系（`host_secret` / `participant_token` / `invite_token` 只存 SHA-256 哈希）；后端 Pydantic **DTO 物理投影**：公开页零个人数据，协作局对他人隐藏起点坐标/站名/预算/备注但**透明展示团内昵称及耗时/到达时间**。 | 兼顾零门槛微信打开体验、真实隐私保护与公平选址说服力。 | 放弃全员强匿名隐藏耗时（削弱“阿哲少走 21 分钟”的决策直观度）；放弃强制注册账号。 |
| DES-008 | REQ-012, REQ-013, NFR-001 | 数据库事务内使用 `expected_revision` 乐观锁递增 `gatherings.revision`；旧 `decision_snapshots`/`votes` 标 `stale`；进程内 `EventBus`（`asyncio.Queue` 订阅池）推送 SSE，`Caddyfile` 显式配置 `flush_interval -1`。 | 杜绝多人并发互相覆盖，无 Redis 即可实现单机实时同步。 | 放弃客户端轮询（体验差且浪费流量）或引入 Redis Pub/Sub（单机无必要）。 |
| DES-009 | REQ-009 | 确认方案后由确定性模板生成器（或过 `FactVerifier` 的润色稿）产出征询式群消息、标准 `.ics` 日历，以及 `uri.amap.com`（默认）+ 百度/腾讯 Web 备用导航深链。 | 0 配额消耗，兼容微信内置浏览器与 iOS/Android。 | 放弃仅依赖单一高德 App Scheme（未装高德用户无法打开）。 |
| DES-010 | REQ-014 | V3 天气采用**打开/刷新页面时在线实时分析**（`weather_cache` 30 分钟 TTL），纯引擎 `assess_weather_impact` 检测恶劣天气对步行 > 800m/骑行成员的影响并给出切交通/近地铁备选对比；成员退出/晚到实时递增 `revision` 重算。 | 零外部推送依赖、契合国内微信群使用习惯，打开即给可转发结论。 | 放弃 SMTP 邮件、PWA Web Push、Webhook 与后台定时天气轮询。 |
| DES-011 | REQ-015, NFR-002 | 无感本机授权记忆：`memory_profiles` 默认关闭，勾选授权后签发 `memory_token` Cookie（180 天），敏感偏好 JSON 用 Fernet 加密存储；支持生成/重置跨设备恢复码（存 SHA-256）及一键彻底清空。 | 无需邮箱或第三方 OAuth 即可实现跨次记忆与可控换机恢复。 | 放弃邮箱 Magic Link（需申请外部发信服务，增加个人部署门槛）。 |
| DES-012 | REQ-015, NFR-003, NFR-005 | `analytics_events` 强制带 `is_demo` 标识并严格拆分 `proposal_confirmed` 与 `group_message_copied`；内置受 `ADMIN_TOKEN` 保护的 `/admin/metrics`；`api` lifespan 内置 APScheduler 每日 `03:00` 清理过期隐私与缓存行；宿主机 cron 每日 `04:00` `pg_dump` 备份。 | 精准支撑“5 位朋友真实约饭”验证漏斗并防止磁盘膨胀与隐私滞留。 | 放弃外接第三方 BI/埋点 SaaS。 |

### 关键流程

架构拓扑、动态变更/冲突状态机与多人协作隐私裁剪时序图详见 `docs/design.md` v2.0 §3.1、§5.5、§7.4（节点与本方案模块一一对应，不重复冗余拷贝）。

## 4. 详细改动设计

### 4.1 模块与文件改动（绿地新建）

| 包 / 模块 | 文件路径与符号 | 变更类型 | 预期改动 | 风险 |
| --- | --- | --- | --- | --- |
| 静态站库 | `data/cities/{beijing,shanghai}.json` | 新增 | 城市地铁站、热门商圈、别名、GCJ-02 坐标、`adcode` | 低 |
| 后端工程基座 | `backend/pyproject.toml`、`backend/alembic/`、`backend/app/main.py`、`backend/app/core/{config,security,logging,rate_limit,event_bus,exceptions}.py` | 新增 | 依赖锁定、配置读取、Fernet 加密、SHA-256 哈希、脱敏日志、滑动窗口限流、进程内 SSE `EventBus`、lifespan 调度 | 中（密钥与并发生命周期） |
| 数据模型与迁移 | `backend/app/models/*.py`、`backend/alembic/versions/0001_initial.py` | 新增 | 10 张表 ORM 模型与索引定义 | 中（索引与唯一约束） |
| 纯决策引擎 | `backend/app/engine/{types,demo_data,validator,ranker,conflict_resolver,weather_impact}.py` | 新增 | 约束三态核对、三种排序、冲突四路径、锁店模式、天气影响评估、黄金演示数据 | 高（核心业务准确性） |
| Provider 适配层 | `backend/app/providers/{base,cache,limiter,mock,amap,city_hubs}.py` | 新增 | 抽象协议、PostgreSQL+LRU 持久缓存、2.5 QPS 异步令牌桶、Singleflight、高德 v5/v3 适配器、本地站库加载 | 高（配额保护与外部字段容错） |
| Agent 与模板层 | `backend/app/agent/{schemas,llm_client,patcher,fact_verifier,templates}.py` | 新增 | OpenAI 兼容网关、`StatePatch` 抽取、数字白名单与征询句式校验、确定性模板生成器 | 中（防幻觉与无 Key 降级） |
| 业务服务与清理 | `backend/app/services/{gathering,privacy,collaboration,memory,export,metrics}.py`、`backend/app/workers/cleanup.py` | 新增 | 聚会 CRUD、乐观锁重算、DTO 隐私投影、投票确认、记忆管理、`.ics` 与导航 URI 生成、埋点聚合、每日清理 | 高（隐私泄露与并发竞态） |
| API 与 Schema | `backend/app/schemas/*.py`、`backend/app/api/{health,demo,cities,gatherings,collab,weather,memory,admin}.py` | 新增 | 全量 REST 与 SSE 端点、强类型隐私裁剪响应 DTO | 高（契约与鉴权边界） |
| 前端应用 | `web/package.json`、`web/src/lib/{api,sse,nav_links,types}.ts`、`web/src/app/{page,demo/page,g/[code]/page,memory/page,admin/metrics/page}.tsx`、`web/src/components/*.tsx` | 新增 | 首页双入口、剧场 4 步页、工作台与轻指令栏、邀请协作/投票/隐私展示、天气分析卡、记忆页、看板页 | 中（移动端适配与 OG SSR） |
| 部署与运维 | `deploy/{docker-compose.yml,Caddyfile,.env.example,scripts/backup.sh}`、`backend/Dockerfile`、`web/Dockerfile`、`README.md` | 新增 | 4 容器编排、自动 HTTPS + SSE 透传、自动备份脚本与启动说明 | 中（生产安全头与挂载卷） |
| 自动化测试 | `backend/tests/{test_engine_golden,test_engine_weather,test_providers_amap,test_agent_verifier,test_privacy_dto,test_collab_concurrency,test_memory_and_cleanup,test_metrics}.py` | 新增 | 覆盖核心数值、配额限流、幻觉拦截、零泄露隐私审计、乐观锁与清理逻辑 | 低 |

### 4.2 相似实现复用与契约边界

| 变更项 | 仓库内相似实现 | 复用点 | 差异与兼容边界 |
| --- | --- | --- | --- |
| 全仓所有新建模块 | 无（EVD-003 确认绿地仓库） | 以 `docs/design.md` v2.0 与 `requirements.md` 为唯一契约基准 | 通过 `Provider`/`CacheStore`/`EventBus`/`RateLimiter` Protocol 解耦外部依赖，确保单测可直接注入 Fake/Mock，未来可无侵入切换 Redis 或百度 POI |

### 4.3 数据模型、配置与迁移

- **PostgreSQL 16 核心表（共 10 张）**：
  1. `memory_profiles`（`id`, `memory_token_hash` UK, `recovery_code_hash` UK, `memory_opt_in`, `preferences_encrypted`, `updated_at`）
  2. `gatherings`（`id`, `share_code` UK, `host_memory_id` FK, `host_secret_hash`, `mode`, `status`, `is_demo`, `revision`, `city`, `target_time`, `cuisine_keywords`, `strategy`, `locked_restaurant_id`, `confirmed_restaurant_id`, `invite_token_hash`, `invite_enabled`, `created_at`, `updated_at`）
  3. `participants`（`id`, `gathering_id` FK, `token_hash` UK, `display_name`, `status`, `origin_encrypted`, `budget_max_encrypted`, `private_note_encrypted`, `earliest_departure_at`, `travel_mode`, `dietary_tags`, `updated_at`）
  4. `candidate_restaurants`（`id`, `gathering_id` FK, `poi_id`, `source`, `name`, `address`, `coord_lng`, `coord_lat`, `avg_cost_est`, `open_hours_raw`, `tags`, `business_area`, `metro_distance_m`, `data_quality` JSONB）
  5. `route_estimates`（`id`, `gathering_id` FK, `restaurant_id` FK, `participant_id` FK, `mode`, `duration_min`, `walk_distance_m`, `transit_cost_yuan`, `eta`, `source`, `fetched_at`）
  6. `decision_snapshots`（`id`, `gathering_id` FK, `revision`, `is_stale`, `outcome_type`, `ranked_options` JSONB, `conflict_options` JSONB, `created_at`）
  7. `votes`（`id`, `snapshot_id` FK, `participant_id` FK, `revision`, `option_key`, `stance`, `note`, `updated_at`；唯一键 `(snapshot_id, participant_id, option_key)`）
  8. `poi_cache`（`cache_key` PK, `city`, `geohash_5`, `payload` JSONB, `expires_at`）
  9. `route_cache`（`cache_key` PK, `payload` JSONB, `expires_at`）
  10. `weather_cache`（`cache_key` PK, `payload` JSONB, `expires_at`）及 `analytics_events`（`id`, `gathering_id` FK nullable, `host_key`, `event_name`, `is_demo`, `metadata` JSONB, `created_at`）——注：严格清单共 **11 张表**（含 3 张缓存表 + 8 张业务/统计表），以 Alembic `0001_initial.py` 建表为准。
- **迁移策略**：首次部署自动执行 `alembic upgrade head`；回滚采用 `alembic downgrade -1`。
- **配置项与默认值**：`DOMAIN`、`APP_SECRET_KEY`、`ADMIN_TOKEN`、`DATABASE_URL`、`DEFAULT_CITIES=beijing,shanghai`、`MAP_PROVIDER_MODE=mock`（线上改为 `amap`）、`AMAP_API_KEY`（可选/线上必填）、`LLM_BASE_URL`、`LLM_API_KEY`、`LLM_MODEL`（均可选，空值自动降级）、`LOG_LEVEL=INFO`、`ALLOW_INSECURE_COOKIES=false`（本地 HTTP 开发可设为 `true`）。

## 5. 非功能设计、测试与回滚

- **安全性与权限**：
  - 所有管理/协作写端点强制校验角色 Cookie 或 `invite_token`；`ADMIN_TOKEN` 通过 `Authorization: Bearer` 或安全 Cookie 校验（使用 `hmac.compare_digest` 防时序攻击）。
  - 严格遵守 `docs/design.md` §7.2 隐私矩阵：通过独立响应 Schema（`PublicGatheringSummary`、`CollabParticipantView`、`CollabHostView`、`SoloHostView`）保证物理字段隔离。
  - `origin_encrypted`/`budget_max_encrypted`/`private_note_encrypted`/`preferences_encrypted` 使用 Fernet 静态加密。
- **性能与并发 / 异步边界**：
  - API 在 4 容器单机模式固定以 `--workers 1` 运行（保障内存 `EventBus`、令牌桶与滑动窗口限流一致）。
  - 上游高德并发调用使用 `asyncio.Semaphore` + 2.5 QPS 异步令牌桶 + Singleflight。
  - 数据库写事务内通过 `UPDATE ... WHERE id = ? AND revision = ?` 保证乐观锁原子性。
- **可观测性**：JSON 结构化日志包含 `request_id`、`gathering_id`、`revision`、`provider`、`latency_ms`、`status_code`；统一敏感词脱敏过滤器拦截坐标、预算、备注、Token；`/admin/metrics` 聚合真实转化与配额曲线。
- **测试策略**：
  - **纯单测**：`engine` 黄金数据 100% 精准复算、约束三态与排序边界、冲突四路径、锁店模式、天气影响判定；
  - **Fake / Mock 边界**：`httpx.MockTransport` 测试高德 v5/v3 解析、错误降级、2.5 QPS 限流、Singleflight 合并与缓存命中；Mock LLM 测试 `StatePatch` 局部更新、`FactVerifier` 幻觉拦截与无 Key 降级；
  - **隐私与并发审计**：专门测试校验 `collab` 模式下其他参与者与发起人 API 响应体绝不含隐私字段键名/值，以及并发 `expected_revision` 冲突返回 `409`；
  - **端到端检查**：Docker Compose 语法与构建校验，启动 `mock` 模式完成剧场 + 协作局 + 天气 + 记忆 + 看板冒烟测试。
- **发布与回滚方案**：
  - 发布：拉取镜像/构建 → `docker compose exec api alembic upgrade head` → 启动/滚动 `api`、`web`、`caddy` → 验证 `/healthz`；
  - 回滚：切回上一版本镜像标签 → 若涉及表结构变更执行 `alembic downgrade -1` 或从 `backups/` 最近一次 `pg_dump.gz` 恢复；切换 `MAP_PROVIDER_MODE=mock` 可在外部配额紧急耗尽时立即止损。

## 6. 需求到设计追溯表

| REQ / NFR | DES | 代码证据 | 测试策略 |
| --- | --- | --- | --- |
| REQ-001 | DES-002 | EVD-002, EVD-003 | 前端构建检查 + 页面冒烟验证双入口 |
| REQ-002 | DES-002, DES-003 | EVD-001, EVD-002 | `test_engine_golden.py` + Demo API 0 外部调用断言 |
| REQ-003 | DES-002, DES-004 | EVD-002, EVD-003 | 本地站库模糊匹配单测 + 0 上游消耗断言 |
| REQ-004 | DES-004 | EVD-002 | `test_providers_amap.py`（MockTransport + 令牌桶 + Singleflight + 缓存） |
| REQ-005 | DES-005 | EVD-002 | `test_engine_golden.py`（`UNVERIFIED` 降权）+ 手动拉店/补全 API 测试 |
| REQ-006 | DES-003 | EVD-001, EVD-002 | `test_engine_golden.py`（三态校验 + 三策略切换） |
| REQ-007 | DES-003 | EVD-001, EVD-002 | `test_engine_golden.py`（冲突二选一 + 锁店 + 兜底） |
| REQ-008 | DES-006 | EVD-002 | `test_agent_verifier.py`（局部 Patch + 幻觉拦截 + 无 Key 降级） |
| REQ-009 | DES-009 | EVD-002 | 群消息征询句式、导航 URI 与 `.ics` 解析单测 |
| REQ-010 | DES-007 | EVD-002 | 邀请开关/重置 403 与自我撤回删除集成测试 |
| REQ-011 | DES-007 | EVD-002 | `test_privacy_dto.py`（JSON 全文禁泄露断言 + 团内耗时可见断言） |
| REQ-012 | DES-008 | EVD-002 | `test_collab_concurrency.py`（双写 `409` + SSE 事件流测试） |
| REQ-013 | DES-008 | EVD-002 | 投票写入、唯一键更新与旧 `revision` 置灰测试 |
| REQ-014 | DES-010 | EVD-002 | `test_engine_weather.py` + 天气分析接口 30m 缓存与退出重算测试 |
| REQ-015 | DES-011, DES-012 | EVD-002 | `test_memory_and_cleanup.py` + `test_metrics.py` |
| NFR-001 | DES-003, DES-008 | EVD-002 | 引擎基准耗时断言（< 5ms）+ SSE 延迟验证 |
| NFR-002 | DES-007, DES-011 | EVD-002 | 加密存储落库检查 + 脱敏日志断言 + DTO 隐私审计 |
| NFR-003 | DES-004, DES-012 | EVD-002 | 令牌桶速率测试 + 限流 429 + 80%/98% 配额降级测试 |
| NFR-004 | DES-006 | EVD-002 | 无 Key 与超时降级测试 + `FactVerifier` 单测 |
| NFR-005 | DES-001, DES-012 | EVD-002, EVD-004 | `docker compose config` + 清理任务单测 + 备份脚本检查 |
| NFR-006 | DES-001 | EVD-004 | `ruff check` + `pytest` + `tsc --noEmit` + `pnpm build` |
