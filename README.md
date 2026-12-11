# 企业级网络设备资产管理系统 (NetOps Asset Management)

基于 **FastAPI + React 19 + TypeScript + Ant Design 6** 构建的企业级全栈网络设备资产管理平台，面向多厂商（Huawei / H3C / Cisco / Ruijie 等）企业网络基础设施，提供资产全生命周期台账、**多厂商自动采集与定时巡检（Netmiko + TextFSM / PySNMP + Celery）**、RBAC 细粒度权限控制、Fernet 加密凭据隔离、字段级资产变更 Diff 追踪、Excel 两阶段安全导入与游标流式导出、以及可视化统计仪表盘。

---

## 一、核心特性

* **可视化资产统计仪表盘**：实时展示设备总数、在线率、30 天内维保到期预警、近 7 天变更次数，以及 5 组自适应 ECharts 多维图表（厂商占比环形图、设备类型柱状图、资产/在线状态切换条形图、站点/区域分布图、近 7 天变更趋势折线图）与近期变更快照。
* **多厂商网络设备自动采集与定时巡检**：
  * **双通道异步采集引擎**：基于 **Netmiko + TextFSM**（`ntc-templates` + 14 个华为/华三/思科/锐捷自定义模板兜底补齐）与 **PySNMP 7**（SNMPv2c/v3 + 可扩展厂商 OID Profile 注册表），支持单台、批量、全量及数据库驱动的周期/每日/Cron 定时巡检。
  * **凭据隔离与设备级互斥**：Celery 任务消息仅传递 `job_id` 与控制参数，严禁明文凭据进入 Redis Broker；Worker 消费时按需解密 `device_credentials`，并通过带 TTL 的 Redis/内存设备级互斥锁防止同一设备并发重复采集。
  * **指标与资产解耦及人工字段保护**：高频采集更新 CPU/内存/在线状态时显式保持 `updated_at` 与 `version` 不变；通过 `network_devices.field_sources`（JSON）区分 `manual` 与 `auto` 字段来源，自动采集不覆盖人工确认的型号/版本/序列号，采集失败也不清空历史有效指标。
  * **可视化巡检与趋势监控**：台账内置 CPU/内存进度条（未采集显示 `--`）、顶部实时轮询进度条，设备详情抽屉内置 ECharts 历史性能趋势曲线，独立「自动采集与巡检中心」统一管理批次任务、设备明细与定时策略。
* **多厂商网络设备台账与并发安全**：
  * 支持 13 维组合筛选（主机名、管理 IP、厂商、型号、类型、角色、站点、区域、部门、状态、在线状态、责任人、创建时间范围）、白名单安全排序、分页查询、软删除与批量删除。
  * **数据库级原子乐观锁**：更新接口强制校验 `version`，底层执行原子 `UPDATE ... WHERE id=:id AND is_deleted=false AND version=:v`，版本冲突或唯一性竞争均回滚并返回明确 `HTTP 409`。
  * **主数据与字典强校验**：入库前主动校验站点/部门存在且启用、凭据模板存在、以及厂商/类型/角色/状态/协议处于活跃数据字典中。
* **Excel 两阶段安全导入与游标流式导出**：
  * 动态生成带必填高亮、隐藏字典下拉验证与填表说明的 `.xlsx` 标准模板。
  * **前置资源与安全防护**：64 KiB 分块读取上传文件（超限立即中止返 `413`），校验 ZIP 结构、防路径遍历、解压后大小与工作表/行数/解析耗时上限。
  * **数据库共享暂存与原子抢占防重**：预检数据存入 `import_tasks.staging_data`（多实例共享，默认 24 小时自动过期清理），确认阶段执行 `UPDATE ... WHERE task_no=:no AND status='previewed' AND expires_at > :now` 原子抢占，同时防范并发重复导入与过期竞态窗口；按操作人隔离导入任务（支持 `import:manage_all` 跨用户管理），前端弹窗支持执行中防关闭与超时/断网状态恢复查询。
  * **游标分批流式导出**：按主键倒序游标分批读取设备并流式输出 `.xlsx`，自动中和 `=` / `+` / `-` / `@` 等公式注入载荷，且严禁导出任何凭据字段。
* **加密凭据模板与安全隔离**：设备资产表不存储任何明文密码；独立 `device_credentials` 表采用 `Fernet (AES-128-CBC + HMAC-SHA256)` 加密存储 SSH 密码、Enable 密码、SSH 私钥、SNMP Community 与 SNMPv3 密钥，API 与前端仅展示 `has_*` 脱敏配置状态。
* **企业级认证与生产运行边界**：
  * **内存短期 Access Token + HttpOnly Refresh Cookie**：Access Token 默认 15 分钟短有效期且仅存前端内存（不落 `localStorage`）；登录与刷新 JSON 响应体**严禁返回 `refresh_token`**，Refresh Token 仅通过 `HttpOnly + Secure + SameSite` Cookie 下发，刷新接口强制 Double-Submit CSRF 校验（`X-CSRF-Token`）。
  * **Refresh Token 数据库原子轮换与重放吊销**：`refresh_tokens` 表持久化 SHA-256 哈希，刷新采用数据库级原子条件更新抢占消费权（防并发多兑）并在同一事务内写入新令牌与替换关系（失败自动回滚）；检测到旧 Token 重放时级联吊销整个会话家族；退出登录、改密或禁用账号立即撤销服务端会话。
  * **生产环境安全约束（Fail-Closed）**：
    * 强制签发并校验 JWT `iss`/`aud`/`jti`/`sub`/`exp`/`iat`；内置一次性 SVG 图形验证码与账号/IP 双维度登录限流（Lua 原子脚本）；生产环境 Redis 缺失或不可用时阻止启动（`GET /health` 同步探测并返回 `503`），绝不静默回退单进程内存。
    * 生产环境 `CORS_ORIGINS` 强制要求显式 HTTPS 白名单，禁止 `*` 或空列表。
    * 基于 `TRUSTED_PROXIES` 可信代理网段白名单解析 `X-Forwarded-For`，非可信来源伪造的转发头一律忽略。
    * 初始化脚本无硬编码管理员密码（必须通过 `INIT_ADMIN_PASSWORD` 显式提供），默认不创建演示数据（`SEED_DEMO_DATA=false`），重复执行不重置已有管理员密码，初始管理员首次登录强制修改密码（`must_change_password`）。
* **全链路审计与字段级 Diff 追踪**：每次资产增删改与批量导入均自动写入 `asset_change_logs`，前端支持字段级红绿前后对比表格与原始 JSON 快照双视图；所有业务接口均记录带 `Request-ID` 与可信客户端 IP 的操作审计日志，并自动对密码与 Token 字段递归脱敏。

---

## 二、技术栈

| 层级 | 核心技术 |
| :--- | :--- |
| **前端** | React 19、TypeScript 5.7、Vite 6、Ant Design 6（原生支持 React 19）、React Router 7、TanStack Query 5、Zustand 5、Axios、ECharts 5、Day.js |
| **后端** | Python 3.11+、FastAPI、SQLAlchemy 2.x、Pydantic v2、Alembic、Celery 5 + Celery Beat、Netmiko、TextFSM + ntc-templates、PySNMP 7、croniter、python-jose、Passlib (Bcrypt)、Cryptography (Fernet)、OpenPyXL、Redis 5、Uvicorn |
| **数据库与缓存** | SQLite（本地开发默认）、PostgreSQL 16（生产环境推荐，已内置正式迁移脚本）；Redis 7（生产多 Worker 共享验证码、登录限流、设备级互斥锁及 Celery Broker/Backend） |
| **容器化与测试** | Docker Compose（PostgreSQL 16 + Redis 7 + Backend 4 Workers + Celery Worker + Celery Beat + Frontend Nginx）、Pytest（32 项自动化测试）、Alembic 升降级验证、`tsc -b && vite build` |

---

## 三、项目目录结构

```text
.
├── docker-compose.yml                # 生产环境容器编排（PostgreSQL 16 + Redis 7 + Backend + Celery Worker/Beat + Nginx）
├── .env.prod.example                 # 生产环境 Docker Compose 变量模板
├── backend/                          # FastAPI 后端服务
│   ├── Dockerfile                    # Python 3.11 非 root 生产镜像（自动执行 Alembic 迁移）
│   ├── alembic/
│   │   ├── env.py
│   │   └── versions/
│   │       ├── 0001_initial_schema.py      # 初始迁移脚本（14 张基础核心表）
│   │       └── 0002_device_collection.py   # 增量迁移脚本（设备采集指标列、field_sources 与 4 张巡检表）
│   ├── app/
│   │   ├── api/
│   │   │   ├── deps.py               # JWT 鉴权、TRUSTED_PROXIES 可信 IP 解析与 RBAC 依赖
│   │   │   └── v1/                   # RESTful API 路由（含 device_collection.py）
│   │   ├── collectors/               # 多厂商采集层（NetmikoCollector、SnmpCollector、Parsers、14 个 TextFSM 模板、OID Profile）
│   │   ├── core/                     # 配置、JWT/Fernet、Redis Fail-Closed 验证码与限流、device_lock 设备锁、权限、日志
│   │   ├── db/                       # DeclarativeBase、双库适配类型、Session 管理
│   │   ├── models/                   # SQLAlchemy 2.x ORM 模型（18 张核心表）
│   │   ├── repositories/             # 数据仓储层（原子乐观锁、Token 原子抢占、导入过期原子抢占、采集任务与指标仓储）
│   │   ├── schemas/                  # Pydantic v2 请求校验与脱敏响应模型
│   │   ├── services/                 # 核心业务层（会话轮换认证、设备 Diff、Excel 引擎、自动采集/任务/定时巡检服务、审计）
│   │   ├── tasks/                    # Celery 应用配置、异步并发采集任务、Beat 定时调度与历史指标清理任务
│   │   ├── utils/                    # Excel 模板/错误报告/防公式注入流式导出工具
│   │   └── tests/                    # Pytest 自动化测试套件（32 项全量用例，含采集模块与安全专项 T01-T14）
│   ├── scripts/init_db.py            # 幂等初始化脚本（强制环境变量口令、生产禁演示数据）
│   ├── requirements.txt
│   ├── .env.example
│   └── README.md                     # 后端专项说明文档
│
├── frontend/                         # React 19 + TypeScript 前端应用
│   ├── Dockerfile                    # 多阶段构建镜像（Node 22 构建 -> Nginx 1.27 托管）
│   ├── nginx.conf                    # 生产 Nginx 配置（12MB 限流、CSP/安全头、SPA 回退、防伪造 XFF 反代）
│   ├── index.html                    # SPA 入口 HTML（含 CSP 内容安全策略）
│   ├── src/
│   │   ├── api/                      # Axios 实例（withCredentials + CSRF + 401 单飞刷新）与分模块 API（含 deviceCollection.ts）
│   │   ├── components/               # 路由/按钮权限守卫、ECharts 封装、MetricProgress 指标条、Excel 导入弹窗
│   │   ├── hooks/                    # usePermission、useDict
│   │   ├── layouts/                  # BasicLayout（浅色分组侧边栏 + 首次登录强制改密弹窗）
│   │   ├── pages/                    # 登录页、仪表盘、设备台账（含采集进度与趋势）、自动采集与巡检中心、凭据、系统与审计页
│   │   ├── router/                   # 懒加载路由与分组菜单配置
│   │   ├── stores/                   # Zustand 内存认证态（不存 localStorage）与应用布局态
│   │   ├── types/                    # TypeScript 接口契约定义
│   │   └── utils/                    # Blob 流下载与中文文件名解析工具
│   ├── vite.config.ts
│   ├── package.json
│   ├── .env.example
│   └── README.md                     # 前端专项说明文档
│
├── .gitignore
└── README.md                         # 项目总览与全栈使用指南（本文件）
```

---

## 四、功能模块与页面一览

| 侧边栏分组 | 页面路由 | 功能说明 | 对应后端接口前缀 |
| :--- | :--- | :--- | :--- |
| **全局总览** | `/dashboard` | KPI 指标卡片、5 组 ECharts 图表、近期变更动态与快照抽屉 | `/api/v1/dashboard/*` |
| **网络资产** | `/assets/devices` | 13 维筛选、CPU/内存进度条、单台/批量/全量异步采集与轮询进度、详情指标历史趋势、乐观锁编辑、Excel 导入导出 | `/api/v1/devices/*`, `/api/v1/device-collection/*`, `/api/v1/import-export/*` |
| **网络资产** | `/assets/credentials` | 加密凭据模板 CRUD（仅展示脱敏状态，编辑留空保持原密文） | `/api/v1/credentials/*` |
| **网络资产** | `/assets/change-history` | 全局资产变更检索、字段级前后 Diff 对比表格与原始 JSON 快照 | `/api/v1/logs/asset-changes` |
| **网络资产** | `/operations/device-collection` | 自动采集与巡检中心：采集概览 KPI、批次任务记录与明细抽屉、任务取消、定时巡检策略管理（周期/每日/Cron） | `/api/v1/device-collection/*` |
| **系统配置** | `/system/users` | 系统用户管理、即时启停开关、多角色分配、管理员密码重置（自动撤销会话） | `/api/v1/users/*` |
| **系统配置** | `/system/roles` | 角色 CRUD、内置角色保护、卡片式细粒度权限分配抽屉 | `/api/v1/roles/*` |
| **系统配置** | `/system/dictionaries` | 厂商/类型/角色/状态/协议字典维护，支持 Tag 颜色与 JSON 扩展元数据 | `/api/v1/dictionaries/*` |
| **系统配置** | `/system/sites` | 物理机房/园区站点管理与关联设备删除保护 | `/api/v1/sites/*` |
| **系统配置** | `/system/departments` | 多级部门组织架构管理与子部门/设备删除保护 | `/api/v1/departments/*` |
| **安全审计** | `/system/audit-logs` | 全链路操作审计日志检索，展示 `Request-ID`、可信来源 IP 与脱敏参数 | `/api/v1/logs/operations` |

---

## 五、网络设备自动采集与定时巡检模块

### 1. 模块分层架构

* **采集驱动层（`app/collectors/`）**：
  * `CollectorFactory` 依据任务指定的 `collection_method`（`auto` / `netmiko_textfsm` / `snmp_v2c` / `snmp_v3`）、设备管理协议与关联凭据类型动态路由驱动。
  * **Netmiko + TextFSM（`netmiko_collector.py`）**：通过 `registry.py` 映射华为（`huawei`）、华三（`hp_comware`）、思科（`cisco_ios`）、锐捷（`ruijie_os`）驱动与候选命令；解析层优先调用 `ntc-templates`，并以 `collectors/templates/<vendor>/` 下 14 个自定义 TextFSM 模板兜底补齐缺失字段；`finally` 块强制断开 SSH 会话并清理临时 `0600` 私钥文件。
  * **PySNMP 7（`snmp_collector.py`）**：支持 SNMPv2c 与 SNMPv3 异步采集，先探测标准 MIB-2 确认在线状态，再按 `vendor + model_pattern + software_pattern` 匹配 `oids/` 下的 `VendorOIDProfile`；单项 OID 缺失时降级为 `partial`（部分成功）而非整体失败。
* **异步任务与并发互斥层（`app/tasks/`、`app/core/device_lock.py`）**：
  * `execute_collection_job_task` 仅接收 `job_id` 与并发/超时/重试参数，不向 Redis Broker 传入明文凭据；Worker 内部采用受控 `ThreadPoolExecutor` 并发执行，每台设备使用独立数据库会话与设备级分布式互斥锁（带 TTL 与 Lua 安全释放）。
  * **Celery Beat 数据库驱动调度**：`dispatch_due_schedules_task` 每 30 秒扫描 `device_collection_schedules` 中 `enabled=true AND next_run_at <= now` 的策略，利用 `croniter` + `ZoneInfo`（默认 `Asia/Shanghai`）推进下次执行时间，并检查同策略是否存在运行中任务以防止重叠堆积；`cleanup_expired_metrics_task` 每日 03:30 自动清理超过 `COLLECTION_METRIC_RETENTION_DAYS`（默认 90 天）的 `device_metrics` 记录。
* **数据落库与保护策略（`app/services/device_collection_service.py`）**：
  * **在线状态判定**：连接/响应成功置 `online` 并刷新 `last_seen_at`；仅在连接超时或不可达时置 `offline`；认证失败或解析异常保留原有效指标，不直接判离线。
  * **字段来源保护**：`network_devices.field_sources`（JSON）记录 `model`、`software_version`、`serial_number`、`hardware_version` 的 `manual` / `auto` 来源；默认（`COLLECTION_ALLOW_OVERWRITE_MANUAL_ASSET=false`）不覆盖人工录入值，仅对自动字段变更走乐观锁并写入 `asset_change_logs`。

### 2. 新增 API 接口清单（前缀 `/api/v1/device-collection`）

| 方法与路径 | 所需权限 | 功能说明 |
| :--- | :--- | :--- |
| `GET /overview` | `device_collection:read` | 获取采集概览统计（总数、在线/离线、成功/失败、高负载数、运行任务与启用策略数） |
| `POST /devices/{device_id}/run` | `device_collection:run` | 触发单台设备异步采集（已有排队/运行中任务时返回 `409` 防重） |
| `POST /batch` | `device_collection:run` | 触发多台指定设备批量异步采集（支持并发度、超时与重试参数） |
| `POST /all/run` | `device_collection:run` | 触发全量或按厂商/设备类型/站点过滤范围的异步采集 |
| `GET /jobs` | `device_collection:read` | 分页查询采集批次任务列表（支持按状态、任务类型筛选） |
| `GET /jobs/{job_id}` | `device_collection:read` | 查询单条批次任务实时状态、计数与百分比进度 |
| `GET /jobs/{job_id}/items` | `device_collection:read` | 分页查询批次任务下每台设备的执行状态、指标、耗时与错误原因 |
| `POST /jobs/{job_id}/cancel` | `device_collection:cancel` | 取消等待中/运行中的采集任务并撤销 Celery 队列任务 |
| `GET /devices/{device_id}/history` | `device_collection:read` | 按时间窗口分页查询单台设备的 CPU、内存与在线状态历史点位 |
| `GET /schedules` / `POST /schedules` | `read` / `manage` | 分页查询或新增定时巡检策略（支持 `interval` / `daily` / `cron` 与设备范围） |
| `GET /schedules/{id}` / `PUT /schedules/{id}` / `DELETE /schedules/{id}` | `read` / `manage` | 查询、编辑或删除指定定时巡检策略 |
| `POST /schedules/{id}/enable` / `POST /schedules/{id}/disable` | `device_collection:manage` | 启用或停用定时巡检策略并重新计算 `next_run_at` |
| `POST /schedules/{id}/run` | `device_collection:run` | 立即手动触发一次指定定时策略（含防重叠校验） |

---

## 六、本地开发快速启动

### 环境要求

* **Python**：3.11 或以上
* **Node.js**：20 LTS 或以上（已验证 Node.js v24）

### 1. 启动后端服务

```powershell
cd backend

# 创建并激活虚拟环境（如已创建可跳过）
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 安装依赖
pip install -r requirements.txt

# 复制环境变量配置并填入安全的 JWT_SECRET_KEY 与 CREDENTIAL_ENCRYPTION_KEY
copy .env.example .env

# 首次初始化数据库（需通过环境变量提供至少 8 位管理员初始密码；如需演示设备可临时设 SEED_DEMO_DATA=true）
$env:INIT_ADMIN_PASSWORD="YourStrongAdminPassword!2026"
python scripts/init_db.py

# 启动 FastAPI 开发服务器（务必在 backend/ 目录下运行）
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

### 2. 启动 Celery Worker 与 Beat（自动采集与定时巡检）

如需在本地测试异步自动采集与定时巡检，请先确保本地 Redis 已运行并在 `backend/.env` 中配置 `REDIS_URL`（或 `CELERY_BROKER_URL` / `CELERY_RESULT_BACKEND`），再新开两个终端在 `backend/` 目录下分别启动：

```powershell
# 启动 Celery Worker（Windows 环境下建议使用 --pool=solo 或 --pool=threads）
celery -A app.tasks.celery_app:celery_app worker --loglevel=INFO --pool=solo

# 启动 Celery Beat 定时调度器（单实例运行，每 30 秒扫描到期策略）
celery -A app.tasks.celery_app:celery_app beat --loglevel=INFO
```

> 若本地未启动 Redis 与独立 Worker，可在 `backend/.env` 中临时设置 `CELERY_TASK_ALWAYS_EAGER=true` 进行同步调试（生产环境禁止开启）。

> 生成安全密钥参考命令：
> * `python -c "import secrets; print(secrets.token_hex(32))"`（用于 `JWT_SECRET_KEY`）
> * `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`（用于 `CREDENTIAL_ENCRYPTION_KEY`）

### 3. 启动前端服务

新开一个终端窗口：

```powershell
cd frontend
npm install
npm run dev
```

* **前端地址**：浏览器访问 `localhost:5173`（Vite 自动代理 `/api` 与 `/health` 至 `8000` 端口）
* **后端文档**：浏览器访问 `127.0.0.1:8000/docs`（生产模式 `APP_ENV=production` 自动关闭）
* **首次登录**：使用 `admin` 与初始化时设置的 `INIT_ADMIN_PASSWORD` 登录（需输入图形验证码），首次登录后系统将强制弹出改密窗口。

---

## 七、Docker Compose 生产环境部署

项目根目录已提供完整的生产容器编排文件 `docker-compose.yml`（包含 **PostgreSQL 16 + Redis 7 + FastAPI 4 Workers + Celery Worker + Celery Beat + Nginx** 共 6 个服务），数据库、Redis、后端 API 与 Celery 服务均运行在内部隔离网段 `172.28.0.0/16`，不向宿主机直接暴露端口。

### 1. 准备生产环境变量

```bash
cp .env.prod.example .env.prod
```

编辑 `.env.prod`，务必替换全部 `CHANGE_ME` 占位符，并按实际域名与采集规模配置：
* `POSTGRES_PASSWORD` / `REDIS_PASSWORD`：高强度随机密码
* `JWT_SECRET_KEY`：至少 32 位随机 Hex 字符串
* `CREDENTIAL_ENCRYPTION_KEY`：合法 Fernet 密钥
* `CORS_ORIGINS`：实际前端 HTTPS 域名白名单，如 `["https://netops.yourcompany.com"]`
* `TRUSTED_PROXIES`：默认已包含 Compose 内部网段 `172.28.0.0/16`；若前端 Nginx 之前还有企业负载均衡/HTTPS 网关，请同步加入上游网关网段并调整 `frontend/nginx.conf` 中的 `X-Forwarded-For` 策略
* 采集与 Celery 调优变量：`CELERY_WORKER_CONCURRENCY`（默认 `4`）、`COLLECTION_DEFAULT_CONCURRENCY`（默认 `10`）、`COLLECTION_MAX_CONCURRENCY`（默认 `50`）、`COLLECTION_DEVICE_TIMEOUT`（默认 `60` 秒）、`COLLECTION_METRIC_RETENTION_DAYS`（默认 `90` 天）

### 2. 构建并启动服务

```bash
docker compose --env-file .env.prod up -d --build
```

后端容器启动时会自动执行 `alembic upgrade head` 完成全部 18 张表的创建或增量迁移（`0001_initial_schema` -> `0002_device_collection`），待 `backend` 健康检查通过后，自动启动 `celery-worker`（内置 `celery inspect ping` 健康检查）、单实例 `celery-beat` 及对外服务的 `frontend` Nginx。

> **扩展说明**：如需横向扩容采集吞吐，可仅增加 `celery-worker` 副本数或调高 `CELERY_WORKER_CONCURRENCY`；**`celery-beat` 必须保持单实例运行**，避免重复扫描定时任务表。

### 3. 首次初始化超级管理员与基础字典

仅在首次空库部署时执行一次（密码通过一次性环境变量传入，不写入 `.env.prod`）；存量库升级后也可重复执行以幂等补齐新增的 `device_collection:*` 权限：

```bash
docker compose --env-file .env.prod exec \
  -e INIT_ADMIN_PASSWORD='YourStrongProdPassword!2026' \
  backend python scripts/init_db.py
```

* 生产环境下脚本强制关闭演示数据（不创建演示设备与演示凭据），且重复执行不会重置已有管理员密码。
* 首次登录 Web 端后，系统会自动弹出不可跳过的「修改初始密码」窗口。

### 4. 查看运行状态与健康检查

```bash
docker compose --env-file .env.prod ps
curl -i localhost/health
docker compose --env-file .env.prod logs -f celery-worker celery-beat
```

> **HTTPS 说明**：生产环境建议在 `frontend` 容器前置企业级 TLS 终结网关（或为 `nginx.conf` 挂载 SSL 证书并监听 `443`），以配合 `COOKIE_SECURE=true` 安全下发 `HttpOnly` Refresh Cookie。

---

## 八、默认角色与权限体系

系统内置 4 大角色与 **18 项**细粒度权限（包含 4 项新增自动采集权限）：

* `device_collection:read`：查看采集概览、批次任务、执行明细、定时策略与设备历史指标曲线
* `device_collection:run`：触发单台、批量、全量采集或立即执行定时策略
* `device_collection:cancel`：取消排队中或执行中的采集任务
* `device_collection:manage`：新增、编辑、启停与删除定时巡检策略

| 角色编码 | 角色名称 | 默认权限范围 |
| :--- | :--- | :--- |
| `super_admin` | 超级管理员 | 系统全量权限（内置保护，自动放行） |
| `network_admin` | 网络管理员 | 仪表盘、设备增删改查、Excel 导入导出、**管理全部导入任务 (`import:manage_all`)**、**设备自动采集全量权限 (`device_collection:read/run/manage/cancel`)**、加密凭据、字典/站点/部门管理、日志审计 |
| `network_operator` | 网络运维人员 | 仪表盘、设备查询/编辑/导出、**设备采集查看与触发 (`device_collection:read/run`)**、日志查看 |
| `normal_user` | 普通用户 | 仅仪表盘与设备资产只读查询（不含采集任务与指标管理权限） |

---

## 九、测试与构建验证

### 后端自动化测试

```powershell
cd backend
pytest app/tests -v
```

当前覆盖 7 个测试模块共 **32 项自动化用例**，涵盖双 Token HttpOnly Cookie 认证（响应体零泄露）、Refresh Token 并发原子轮换与事务回滚、JWT `iss`/`aud` 强校验、Redis Fail-Closed 与多 Worker 限流、生产 CORS 白名单、可信代理 XFF 解析、生产初始化无默认口令与演示数据隔离、数据库原子乐观锁与主数据校验、Excel 导入任务隔离/过期原子抢占/并发抢占/ZIP 防护与游标流式导出、Fernet 凭据脱敏、以及**多厂商 TextFSM 解析、SNMP OID Profile 部分成功容错、字段来源保护与设备级互斥锁、异步采集任务与定时巡检防重叠调度**。

### 前端类型检查与生产构建

```powershell
cd frontend
npm run typecheck
npm run build
```
