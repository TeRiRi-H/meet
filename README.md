# 碰个面｜多人聚餐决策助手

![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-009688?logo=fastapi&logoColor=white)
![Next.js 15](https://img.shields.io/badge/Next.js-15-000000?logo=next.js&logoColor=white)
![TypeScript](https://img.shields.io/badge/TypeScript-5.x-3178C6?logo=typescript&logoColor=white)
![AMap v5](https://img.shields.io/badge/AMap-Web%20Service%20v5-1E88E5)
![Tests](https://img.shields.io/badge/pytest-47%20passed-2E7D32)

> 你们负责见面，剩下的交给我。

「碰个面」是一个面向**微信群真实约饭场景**的多人聚餐决策助手。它替发起人承担多约束、动态变化下的路线与餐厅核对成本，把群里“都行 / 太远了 / 想省点 / 临时加班”的反复拉锯收敛成具体、可量化、可表态的选择——例如：**「晚 5 分钟开饭（19:05），还是把人均预算提高 16 元？」**

- **在线体验**：[http://meet.teririh.icu](http://meet.teririh.icu)（需 DNS 解析生效；内置「体验局」`/demo` 零配额消耗）
- **相关文档**：
  - 产品构想：[docs/product-concept.md](./docs/product-concept.md)
  - 系统架构设计（v2.0 基线）：[docs/design.md](./docs/design.md)
  - SDD 规格与任务清单：[.sdd/penggemian-final/](./.sdd/penggemian-final/)

---

## 为什么做「碰个面」？

市面上的地图中点或选址小工具大多解决的是**“单人在地图上找几何中点”**，而现实中的朋友聚餐往往卡在社交与时间冲突上：

| 痛点 | 传统找中点工具 | 碰个面 |
|---|---|---|
| 每个人下班时间不同、想吃的不同 | 只比较静态通勤时长 | 支持独立出发时间、指定开饭时刻、通勤预期上限与个人想吃品类 |
| 条件冲突没交集 | 直接返回空列表 `[]` | 确定性冲突求解器生成最小让步二选一 + 锁定餐厅只改时间 |
| 商户人均/营业时间缺失 | 静默当成满足条件 | **三态诚实性**：缺失项标记 `待确认`，降权展示并支持手动补全 |
| 微信群里不好意思公开住址与预算 | 全员可见同一张地图 | 公开链接零 PII；出发地/私密预算/备注后端物理裁剪，团内只展示耗时与到达时间 |
| 个人开发者免费高德 Key 配额紧 | 每次计算狂烧 POI 与路线请求 | 本地站库 + 持久缓存 + 2.5 QPS 令牌桶 + Singleflight + 熔断保护 |

---

## 核心特性亮点（v2.1）

1. **极简单页综合推荐器（`/`）**
   - 内置 **38 个中国主要城市**（北京、上海、广州、深圳、杭州、成都、南京、武汉、重庆、西安等），并支持**自由输入全国任意城市名**实时检索高德。
   - **仅「所在地」必填**，每位成员的「想吃什么」「人均预算」「通勤方式（默认地铁/公交）」「通勤预期时间」以及折叠的「开饭时刻 / 出发时间 / 忌口」全部可选填，不填也能立即出结果，原地展开不跳转。
2. **逆速度加权选址 + 本地地铁枢纽吸附**
   - 混合出行时按速度倒数加权（步行 > 骑行 > 公交 > 驾车），选址天然向慢行成员倾斜。
   - 北京、上海优先使用本地站库做 5 点采样枢纽吸附与去重（**0 额外外部 POI 配额消耗**）。
   - 短距离公交（≤ 0.8 km）直接走步行路线，空公交结果（≤ 3.0 km）自动回退步行并禁止缓存空耗时，彻底避免近距离提示“耗时缺失”。
3. **冲突最小让步 + What-If 实时权衡滑条**
   - 无全满足解时输出可表态二选一（如“保留预算晚 5 分钟” vs “准点开饭预算 +16 元”），或切换「锁定餐厅只改时间」。
   - 纯前端毫秒级 **What-If 权衡滑条**（0 API 消耗），拖动「放宽时间 +0~45 分钟」「放宽预算 +0~80 元」即可看到新解锁的餐厅（缺失人均的店仍诚实标注 `待确认`）。
4. **粘贴群聊 / 大众点评 / 高德口令批量拉店 PK**
   - 无需爬外网，规则优先提取编号列表、`【店名】` 人均信息、高德分享链接坐标（单次上限 5 家），纯口语文本可选 LLM 兜底，一键把群里争执的网红店拉进来公平对比。
5. **免登录多人协作 + 字段级并发 + 脱敏变更归因条**
   - 支持开启/重置/关闭邀请链接，零注册填报、退出与彻底删除个人数据，支持 SSE 实时同步与投票表态。
   - 成员各自字段隔离写入（`row_version`），多人同时填报不互撞 `409`；发起人公共约束支持字段级 CAS（`expected_fields`）。
   - 顶部精简 **变更归因条**（`activity_log`）：改出发时间/投票可实名播报，涉及出发地/预算/备注的变动强制脱敏为「有成员更新了出行或预算条件」。
6. **微信群收口闭环 + 在线天气 + 90 天记忆核对**
   - 一键切换 **「征询文案 / 收口定案通知」**（含表态人数汇总、高德/百度/腾讯直达导航与无 PII 的 `.ics` 日历导出）。
   - 内置在线天气分析（雨天/恶劣天气提示地铁更近备选与打车参考，30 分钟缓存，无外部推送）。
   - 授权本机偏好记忆（默认关闭，支持恢复码跨设备找回），超过 90 天未更新时提醒核对，不静默覆盖。
7. **零配额体验局（`/demo`）**
   - 预置「周五三人晚餐」模拟剧场，无高德/LLM Key 也能完整体验加班冲突、预算冲突、What-If 滑条与粘贴口令拉店 PK。

---

## 系统架构与核心红线

```mermaid
flowchart LR
  User["手机/桌面浏览器 (WeChat/Web)"] --> Proxy["Nginx 或 Caddy (HTTPS/SSE 零缓冲)"]
  Proxy --> Web["Next.js 15 Standalone (/ /demo /host /g /memory)"]
  Proxy --> Api["FastAPI API (单进程 + 内存 SSE EventBus)"]
  Api --> Engine["纯确定性决策引擎 (零 IO / 冲突求解 / 排序)"]
  Api --> Guard["四层配额防线 (本地站库 / LRU+DB 缓存 / 2.5 QPS / Singleflight)"]
  Guard --> Amap["高德 Web 服务 API v5/v3 (POI / 路线 / 天气)"]
  Api --> Agent["可选 LLM (StatePatch / 口语抽店) + FactVerifier"]
  Api --> DB[("PostgreSQL 16 或 SQLite WAL")]
```

### 四大架构红线

1. **职责四分离**：LLM 负责理解与组织，地图提供路线依据，确定性程序负责计算和校验，参与者决定是否接受取舍。
2. **三态诚实性**：商户人均、营业时间、忌口标签缺失一律标为 `待确认`（`UNVERIFIED`），绝不静默当作满足条件；所有耗时与人均均明确标注为估算值。
3. **隐私保护与公平透明平衡**：公开分享页 / OG 卡片零个人数据；多人协作局后端物理裁剪他人出发地、坐标、预算上限与私密备注，同时团内透明展示各成员昵称及预计耗时/到达时间。
4. **优雅降级与安全可审计**：无 `LLM_API_KEY` 时表单与确定性模板 100% 可用；`FactVerifier` 拦截幻觉数值；日志自动脱敏 Token、预算、坐标及 URL 查询密钥（`key=`）。

---

## 目录结构

```text
meet/
├── backend/                     # FastAPI 后端与纯确定性决策引擎
│   ├── alembic/versions/        # 数据库迁移（0001_initial, 0002_v21_enhancements）
│   ├── app/
│   │   ├── agent/               # 可选 LLM 客户端、StatePatch、FactVerifier、文案模板
│   │   ├── api/                 # REST & SSE 路由（demo/cities/gatherings/collab/weather/memory/admin）
│   │   ├── core/                # 配置、DB(WAL)、加解密、限流、日志脱敏、EventBus
│   │   ├── engine/              # 零 IO 纯引擎（校验、排序、冲突二选一、天气影响）
│   │   ├── models/              # SQLAlchemy 2.0 ORM 模型（11 张表）
│   │   ├── providers/           # 高德 v5/v3、38 城目录与本地站库、缓存、限流、Mock Provider
│   │   ├── schemas/             # 请求/响应与分角色隐私投影 DTO
│   │   ├── services/            # 聚会编排、协作并发、口令解析导入、记忆、天气、导出、指标
│   │   └── workers/             # 每日 03:00 隐私与过期缓存清理任务
│   └── tests/                   # 47 个自动化单元测试与集成测试
├── data/cities/                 # 北京/上海本地地铁与商圈静态 JSON（零配额消耗）
├── web/                         # Next.js 15 + TypeScript + Tailwind CSS 前端
│   └── src/
│       ├── app/                 # / /new /demo /host/[id] /g/[code] /memory /admin/metrics
│       └── components/          # QuickPlanner, WhatIfSliders, PasteImportModal, ActivityStrip 等
├── deploy/                      # Docker Compose、Caddyfile、.env.example、备份脚本
└── docs/                        # 产品构想与架构设计文档
```

---

## 页面与核心接口速览

| 页面路由 | 用途 |
|---|---|
| `/`、`/new` | 极简单页综合推荐器（选城市、填所在地、全可选条件，原地出结果并支持转协作） |
| `/demo` | 零门槛「周五三人晚餐」体验剧场（无外部配额消耗） |
| `/host/[id]` | 发起人完整工作台（策略切换、锁店、自然语言改条件、邀请管理、天气提示、粘贴拉店、定案文案） |
| `/g/[code]` | 群友免登录协作页（公开 OG 零 PII、私密填报、投票表态、脱敏归因条、独立导航） |
| `/memory` | 授权本机偏好记忆与跨设备恢复码管理（含 90 天过期核对） |
| `/admin/metrics` | 内部运营指标与高德配额监控看板（排除演示局，需 `ADMIN_TOKEN`） |

主要 API 分组（前缀 `/api/v1`）：
- `GET /healthz`：服务、地图模式与数据库健康检查
- `GET /cities`、`GET /cities/{city}/hubs?q=`：38 城目录与本地优先 + 高德兜底搜站
- `POST /gatherings`、`GET/POST /gatherings/{ref}/...`：创建、重算（支持字段级 CAS）、自然语言修改、手动补店、口令解析与批量导入（`parse-text` / `batch-import`）、确认定案、天气分析
- `POST /g/{code}/participants`、`PATCH/DELETE /g/{code}/me`、`POST /g/{code}/votes`、`GET /g/{code}/calendar.ics`：多人免登录协作与日历导出
- `GET/PUT/DELETE /memory/profile`、`POST /memory/confirm`、`POST /memory/recover`：本机授权记忆管理
- `GET /demo/dinner`、`POST /demo/dinner/step`、`POST /demo/dinner/import-text`：零消耗体验剧场

---

## 本地开发与测试（零 Key 可跑）

### 1. 后端 API（Python 3.11+ / uv）

```bash
cd backend
uv sync
uv run alembic upgrade head
uv run uvicorn app.main:app --reload --port 8000
```

代码检查与测试：

```bash
uv run --directory backend ruff check .
uv run --directory backend pytest -q
```

### 2. 前端 Web（Node.js 20+ / pnpm 10）

```bash
pnpm --dir web install
pnpm --dir web dev
```

访问 `http://localhost:3000` 即可使用（默认 `MAP_PROVIDER_MODE=mock`，无需任何 API Key）。

前端校验与构建：

```bash
pnpm --dir web typecheck
pnpm --dir web lint
pnpm --dir web build
```

---

## 环境变量与 API Key 说明

完整模板见 [deploy/.env.example](./deploy/.env.example)：

| 变量 | 是否必填 | 说明 |
|---|---|---|
| `MAP_PROVIDER_MODE` | 否 | `mock`（默认，零配额）或 `amap`（真实高德数据） |
| `AMAP_API_KEY` | `amap` 模式必填 | 高德开放平台个人 **Web 服务 Key**（**不需要** JS 安全密钥，也不要开数字签名） |
| `LLM_BASE_URL` / `LLM_API_KEY` / `LLM_MODEL` | 可选 | 任意 OpenAI 兼容接口（如 DeepSeek）；未填写时自动降级为表单与确定性模板 |
| `APP_SECRET_KEY` | 生产必填 | 32+ 字节随机串，用于出发地与私密预算 Fernet 加密 |
| `ADMIN_TOKEN` | 生产必填 | `/admin/metrics` 管理看板访问口令 |
| `DATABASE_URL` | 生产必填 | 支持 `postgresql+asyncpg://...` 或轻量单机 `sqlite+aiosqlite:///...`（自动启用 WAL） |
| `ALLOW_INSECURE_COOKIES` | 否 | HTTPS 站点设为 `false`；纯 HTTP 测试环境设为 `true` |

---

## 部署指南

### 方案 A：4 容器 Docker Compose + Caddy 自动 HTTPS（推荐）

包含 `caddy`（80/443，自动 HTTPS、SSE `flush_interval -1`）、`web`（Next.js standalone）、`api`（FastAPI）、`postgres`（PostgreSQL 16）：

```bash
cp deploy/.env.example deploy/.env
# 编辑 deploy/.env 填写真实域名与密钥
docker compose -f deploy/docker-compose.yml --env-file deploy/.env up -d --build
```

每日 `04:00` 自动备份（保留 14 天）：

```bash
chmod +x deploy/scripts/backup.sh
# crontab -e 添加：
# 0 4 * * * /path/to/meet/deploy/scripts/backup.sh >> /var/log/penggemian-backup.log 2>&1
```

应急止损与回滚：
- **配额应急**：将 `MAP_PROVIDER_MODE` 改回 `mock` 并重启 `api`。
- **迁移回退**：`docker compose -f deploy/docker-compose.yml exec api uv run --no-sync alembic downgrade -1`
- **数据恢复**：`gunzip -c backups/penggemian-xxx.sql.gz | docker compose -f deploy/docker-compose.yml exec -T postgres psql -U penggemian -d penggemian`

### 方案 B：轻量单机原生部署（无 Docker）

适用于已有 Nginx 的低配云服务器（`Python 3.11+` + `Node.js 20+` + `SQLite WAL`）：
1. 后端：`python3.11 -m venv backend/.venv`，安装 `backend/pyproject.toml` 中的运行依赖，配置 `.env` 后执行 `alembic upgrade head`，用 systemd 托管 `uvicorn app.main:app --host 127.0.0.1 --port 8100 --workers 1`。
2. 前端：设置 `INTERNAL_API_URL=http://127.0.0.1:8100 NEXT_STANDALONE=1`，运行 `pnpm install --frozen-lockfile && pnpm build`，拷贝 `.next/static` 与 `public` 至 `.next/standalone/`，用 systemd 托管 `node server.js`（监听 `127.0.0.1:3100`）。
3. Nginx：将 `/api/` 与 `/healthz` 反代至 `8100`（`/api/v1/gatherings/.*/events` 务必配置 `proxy_buffering off;` 以保证 SSE 实时推送），其余流量反代至 `3100`。

---

## 合规与免责声明

- 高德开放平台个人认证开发者的免费配额通常仅限学习、测试与个人非营利小规模项目；如用于商业化运营，请切换为企业认证并购买商业授权。
- 若服务器位于中国大陆机房，绑定域名对外提供 Web 服务前请先完成 ICP 备案。
- 页面展示的预计人均、通勤耗时与到达时刻均为估算值，不保证实际消费、准点到达或到店有座；涉及时间或预算让步均需成员自行确认。
