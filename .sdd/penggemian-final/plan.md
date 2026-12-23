# 碰个面（终版）实施计划

## 1. 目标与边界

按 6 个无环、可独立验证的里程碑完成「碰个面」终版（V1 单人发起 + 三人晚餐剧场、V2 多人免注册协作与隐私隔离、V3 在线天气/变动分析与无感本机授权记忆、4 容器单机部署），确保每个里程碑退出时都有可执行的自动化验证与明确的回滚路径。

边界约束：
- 仅在用户明确授权启动开发后再由 `python-pair` 按 `.sdd/penggemian-final/tasks.md` 逐项编写业务代码；
- 全流程默认 `MAP_PROVIDER_MODE=mock` 与无 `LLM_API_KEY` 均可完整跑通测试与冒烟验证，不阻塞于外部密钥申请。

## 2. 里程碑规划

| ID | 交付物 | 关联 DES | 前置依赖 | 退出条件 |
| --- | --- | --- | --- | --- |
| PLAN-001 | **工程基座与纯确定性引擎内核**：`backend/`（`uv`）、`data/cities/` 静态站库、ORM 11 张表与 Alembic 迁移、加密/脱敏日志/限流/EventBus 基座、纯 Python 决策引擎 + 冲突求解器 + 天气影响评估 | DES-001, DES-003, DES-005, DES-007, DES-010 | 无 | `ruff check` 与 `test_engine_golden.py`、`test_engine_weather.py` 全绿；`alembic` 迁移脚本可执行 |
| PLAN-002 | **高德单主源适配层与 Agent 编排层**：Provider 抽象、PostgreSQL 持久缓存 + 2.5 QPS 异步令牌桶 + Singleflight、`DemoMockProvider`、`AmapProvider`（路径规划 v5 / POI v5 / 天气 v3）、`StatePatch` + `FactVerifier` + 确定性模板 | DES-004, DES-006, DES-009 | PLAN-001 | `test_providers_amap.py` 与 `test_agent_verifier.py` 全绿；验证无 LLM 降级与配额熔断 |
| PLAN-003 | **V1 API、Demo 剧场与结构化工作台前端**：V1 REST API（Demo/站库/聚会 CRUD/chat/recompute/手动拉店补全/confirm/群消息/`.ics`）、`web/` Next.js 15 脚手架、首页双入口、`/demo` 剧场 4 步页、结构化聚会工作台 | DES-002, DES-005, DES-006, DES-009 | PLAN-002 | `mock` 模式下完整跑通 Demo 4 步及真实创建 → 改条件 → 手动补店 → 复制群消息；前端类型与构建全绿 |
| PLAN-004 | **V2 多人免注册协作、隐私隔离与 SSE**：邀请开关与脱敏 OG SSR、免注册填报/修改/撤回、团内耗时透明+地址预算物理隔离 DTO、`expected_revision` 乐观锁与 `stale`、进程内 SSE、投票与正式聚会卡片 | DES-007, DES-008, DES-009 | PLAN-003 | `test_privacy_dto.py` 与 `test_collab_concurrency.py` 全绿；并发冲突返回 `409` 且他人零隐私泄露 |
| PLAN-005 | **V3 在线天气/变动分析与本机授权记忆**：`weather-analysis` 接口与页面提醒卡（含切交通/近地铁备选与带天气提醒群消息）、退出/晚到即时重算、`memory_profiles` 与 `memory_token`/跨设备恢复码/一键清空、前端 `/memory` 页 | DES-010, DES-011 | PLAN-004 | `test_memory_and_cleanup.py` 与天气分析测试全绿；停用/清空记忆后 DB 彻底删除记录 |
| PLAN-006 | **埋点看板、轻清理与 4 容器部署交付**：`analytics_events` 与 `/admin/metrics` 看板（排除 Demo、拆分确认率与复制率）、每日 `03:00` 清理调度、`Dockerfile`、`docker-compose.yml`（4 容器）、`Caddyfile`、备份脚本与 `README.md` | DES-001, DES-012 | PLAN-005 | `docker compose -f deploy/docker-compose.yml config` 通过；4 容器构建与端到端冒烟验证完成 |

## 3. 执行顺序与并行安排

| 顺序 | 里程碑 | 排序原因 | 可并行项 |
| --- | --- | --- | --- |
| 1 | PLAN-001 | 确定性引擎、站库、数据模型与安全基座是全部上层模块共同依赖 | `data/cities/` 静态站库编写、引擎纯模块与 ORM 模型/配置可并行 |
| 2 | PLAN-002 | API 层需要同时调用 Provider 与 Agent | Provider 适配层（含缓存/限流）与 Agent 编排层（含 `FactVerifier`/模板）互不依赖，可完全并行 |
| 3 | PLAN-003 | V1 先跑通单人全链路与剧场，构成可用 MVP | `web/` Next.js 脚手架与首页/`/demo` UI 可与后端 V1 API 并行推进（对齐 schema 契约） |
| 4 | PLAN-004 | 在 V1 聚会模型上叠加多人免注册协作、隐私 DTO 与 SSE | 前端协作/投票组件可与后端隐私审计/SSE 同步推进 |
| 5 | PLAN-005 | 复用决策引擎与协作 SSE 叠加天气在线分析与本机记忆 | 天气分析模块与本机记忆模块互不耦合，可完全并行 |
| 6 | PLAN-006 | 所有功能完备后集成看板、定时清理与 4 容器部署编排 | `/admin/metrics` 看板、`cleanup.py` 与 `deploy/` 容器编排脚本可并行 |

## 4. 里程碑验证与回滚检查点

| PLAN | 验证命令 / 方法 | 预期结果 | 失败回滚方式 |
| --- | --- | --- | --- |
| PLAN-001 | `uv run --directory backend ruff check .`；`uv run --directory backend pytest tests/test_engine_golden.py tests/test_engine_weather.py` | 零 lint 错误；黄金数据 3 阶段与天气评估 100% 通过 | 保留 git 分支检查点，单包回退未通过文件 |
| PLAN-002 | `uv run --directory backend pytest tests/test_providers_amap.py tests/test_agent_verifier.py` | 令牌桶 ≤ 2.5 QPS、Singleflight 合并生效、幻觉被拦截、无 Key 降级成功 | 切换 `MAP_PROVIDER_MODE=mock` 或清空 `LLM_API_KEY` 隔离外部异常 |
| PLAN-003 | `uv run --directory backend pytest tests/test_v1_api.py`；`pnpm --dir web tsc --noEmit`；`pnpm --dir web build` | Demo 4 步 0 外部调用、V1 全链路 API 通过、前端类型与构建零错误 | 回滚当前里程碑提交，前端回退至静态构建产物 |
| PLAN-004 | `uv run --directory backend pytest tests/test_privacy_dto.py tests/test_collab_concurrency.py` | 隐私字段零泄露、团内耗时可见、并发冲突 `409`、旧投票置灰、SSE 正常推送 | 关闭 `invite_enabled` 临时切回只读/单人模式并回退迁移 |
| PLAN-005 | `uv run --directory backend pytest tests/test_memory_and_cleanup.py`；`pnpm --dir web build` | 天气分析命中 30m 缓存、退出重算生效、记忆恢复与彻底清空通过 | 通过前端/配置关闭天气卡或停用记忆写入 |
| PLAN-006 | `docker compose -f deploy/docker-compose.yml config`；`uv run --directory backend pytest`；端到端 `/healthz` + 冒烟 | Compose 配置合法，全量测试与检查通过，4 容器健康启动 | 切回上一版本镜像标签 + `alembic downgrade -1` + `backups/` 最新快照恢复 |

## 5. 阻塞项与未决风险

| 风险 / 阻塞 | 影响阶段 | 缓解措施 |
| --- | --- | --- |
| 尚未提供高德个人 Web 服务 Key | PLAN-006 线上真实切换 | 全流程开发与验证均默认 `MAP_PROVIDER_MODE=mock` 不受阻塞；上线前填入 `.env` 切换即可 |
| 首批内置地铁站/商圈城市未最终指定 | PLAN-001（静态库样本） | 默认先预置北京、上海精简高热站点 JSON，数据格式支持零代码新增任意城市 |
| 高德部分中小餐厅缺少 `cost` 或 `opentime_week` | 线上实际使用 | 强制标 `UNVERIFIED`（待确认）+ 卡片补全与手动拉店入口兜底 |
| 国内服务器域名 ICP 备案周期 | PLAN-006 域名上线 | 本地/测试阶段可先通过 IP+HTTP 或海外节点联调，备案完成后切换 `DOMAIN` 启用 Caddy 自动 HTTPS |
| LLM 输出格式抖动或延迟过高 | PLAN-002 / 线上体验 | 低温 `0.1` + 严格 Schema + 12s 超时 + `FactVerifier` + 无缝回退确定性表单与模板 |

## 6. 追溯关系

| REQ / NFR | DES | PLAN |
| --- | --- | --- |
| REQ-001 | DES-002 | PLAN-003 |
| REQ-002 | DES-002, DES-003 | PLAN-001, PLAN-003 |
| REQ-003 | DES-002, DES-004 | PLAN-001, PLAN-002, PLAN-003 |
| REQ-004 | DES-004 | PLAN-002 |
| REQ-005 | DES-005 | PLAN-001, PLAN-003 |
| REQ-006 | DES-003 | PLAN-001 |
| REQ-007 | DES-003 | PLAN-001 |
| REQ-008 | DES-006 | PLAN-002, PLAN-003 |
| REQ-009 | DES-009 | PLAN-002, PLAN-003, PLAN-004 |
| REQ-010 | DES-007 | PLAN-004 |
| REQ-011 | DES-007 | PLAN-001, PLAN-004 |
| REQ-012 | DES-008 | PLAN-001, PLAN-004 |
| REQ-013 | DES-008 | PLAN-004 |
| REQ-014 | DES-010 | PLAN-001, PLAN-005 |
| REQ-015 | DES-011, DES-012 | PLAN-005, PLAN-006 |
| NFR-001 | DES-003, DES-008 | PLAN-001, PLAN-004 |
| NFR-002 | DES-007, DES-011 | PLAN-001, PLAN-004, PLAN-005 |
| NFR-003 | DES-004, DES-012 | PLAN-001, PLAN-002, PLAN-006 |
| NFR-004 | DES-006 | PLAN-002, PLAN-003 |
| NFR-005 | DES-001, DES-012 | PLAN-006 |
| NFR-006 | DES-001 | PLAN-001, PLAN-003, PLAN-006 |
