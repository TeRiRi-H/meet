# 碰个面｜多人聚餐决策助手

> 你们负责见面，剩下的交给我。

「碰个面」替聚餐发起人承担多约束、动态变化下的路线与餐厅核对成本，把群里“都行 / 太远了 / 想省点 / 临时加班”的反复拉锯收敛成具体、可量化、可表态的选择（例如：**晚 5 分钟开饭，还是把人均预算提高 16 元？**）。

完整设计与规格见：
- 产品构想：[docs/product-concept.md](./docs/product-concept.md)
- 终版系统设计（v2.0 定稿）：[docs/design.md](./docs/design.md)
- SDD 开发规格与任务清单：[.sdd/penggemian-final/](./.sdd/penggemian-final/)

## 核心架构红线

1. **职责四分离**：模型负责理解和组织，地图提供路线依据，程序负责算清楚，参与者决定是否接受取舍。
2. **三态诚实性**：商户人均、营业时间、忌口标签缺失一律标为「待确认」，并提供手动补全与拉店对比入口；所有耗时与人均均明确标注为估算值。
3. **隐私保护与公平透明平衡**：公开分享页/OG 卡片零个人数据；多人协作局物理裁剪个人出发地、坐标、预算上限与私人备注，同时对团内透明展示各成员昵称及预计耗时/到达时间。
4. **优雅降级与零外部推送**：预置「周五三人晚餐」零 API 消耗剧场；无 `LLM_API_KEY` 时表单与确定性模板 100% 可用；V3 采用在线实时天气分析 + 无感本机授权记忆，无外部邮件/推送依赖。

## 4 容器精简架构

线上单机仅运行 4 个容器（`2C2G / 2C4G` 即可流畅运行）：

- `caddy`（80/443）：自动 HTTPS、安全头、SSE 零缓冲透传（`flush_interval -1`）
- `web`：Next.js 15（App Router + TypeScript + Tailwind CSS，standalone 镜像）
- `api`：FastAPI（单进程运行，内置内存 SSE EventBus、2.5 QPS 令牌桶、Singleflight、APScheduler 每日 `03:00` 清理）
- `postgres`：PostgreSQL 16（业务表 + 持久化 `poi_cache` / `route_cache` / `weather_cache`）

## 本地开发启动（零 Key 可跑）

### 1. 后端 API

```bash
cd backend
uv sync
uv run alembic upgrade head
uv run uvicorn app.main:app --reload --port 8000
```

验证后端：

```bash
uv run --directory backend ruff check .
uv run --directory backend pytest -v
```

### 2. 前端 Web

```bash
pnpm --dir web install
pnpm --dir web dev
```

打开 `http://localhost:3000` 即可体验首页双入口与「周五三人晚餐」剧场（默认 `MAP_PROVIDER_MODE=mock`）。

验证前端：

```bash
pnpm --dir web typecheck
pnpm --dir web lint
pnpm --dir web build
```

## 自有服务器 + 域名一键部署

1. 复制环境变量并填写真实值：

```bash
cp deploy/.env.example deploy/.env
# 编辑 deploy/.env：填入 DOMAIN、POSTGRES_PASSWORD、APP_SECRET_KEY、ADMIN_TOKEN
# 切换真实高德数据时设置 MAP_PROVIDER_MODE=amap 并填入 AMAP_API_KEY
# 需要自然语言局部改条件时填入 LLM_BASE_URL 与 LLM_API_KEY
```

2. 构建并启动 4 容器：

```bash
docker compose -f deploy/docker-compose.yml --env-file deploy/.env up -d --build
```

3. 健康检查：`curl https://<你的域名>/healthz`

4. 开启每日 `04:00` 数据库自动备份（保留 14 天）：

```bash
chmod +x deploy/scripts/backup.sh
# crontab -e 添加：
# 0 4 * * * /path/to/meet/deploy/scripts/backup.sh >> /var/log/penggemian-backup.log 2>&1
```

## 回滚与紧急止损

- **配额应急**：将 `deploy/.env` 中 `MAP_PROVIDER_MODE` 改回 `mock` 并重启 `api` 容器。
- **版本回滚**：切回上一版本镜像或提交，如需回退表结构执行：
  `docker compose -f deploy/docker-compose.yml exec api uv run --no-sync alembic downgrade -1`
- **数据恢复**：`gunzip -c backups/penggemian-xxx.sql.gz | docker compose -f deploy/docker-compose.yml exec -T postgres psql -U penggemian -d penggemian`

## 合规提醒

高德开放平台个人认证开发者的免费配额通常仅限学习、测试与个人非营利小规模项目；若未来涉及商业化运营，请切换为企业认证并购买商业授权。若服务器位于中国大陆机房，绑定域名对外开放 80/443 前请先完成 ICP 备案。
