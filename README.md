# 企业级网络设备资产管理系统 (NetOps Asset Management)

基于 **FastAPI + React 19 + TypeScript + Ant Design 6** 构建的企业级全栈网络设备资产管理平台，面向多厂商（Huawei / H3C / Cisco / Ruijie 等）企业网络基础设施，提供资产全生命周期台账、RBAC 细粒度权限控制、Fernet 加密凭据隔离、字段级资产变更 Diff 追踪、Excel 两阶段安全导入与游标流式导出、以及可视化统计仪表盘。

---

## 一、核心特性

* **可视化资产统计仪表盘**：实时展示设备总数、在线率、30 天内维保到期预警、近 7 天变更次数，以及 5 组自适应 ECharts 多维图表（厂商占比环形图、设备类型柱状图、资产/在线状态切换条形图、站点/区域分布图、近 7 天变更趋势折线图）与近期变更快照。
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
| **后端** | Python 3.11+、FastAPI、SQLAlchemy 2.x、Pydantic v2、Alembic、python-jose、Passlib (Bcrypt)、Cryptography (Fernet)、OpenPyXL、Redis 5、Uvicorn |
| **数据库与缓存** | SQLite（本地开发默认）、PostgreSQL 16（生产环境推荐，已内置正式初始迁移脚本）；Redis 7（生产多 Worker 共享验证码与登录限流） |
| **容器化与测试** | Docker Compose（PostgreSQL 16 + Redis 7 + Backend 4 Workers + Frontend Nginx）、Pytest（28 项自动化测试）、Alembic 升降级验证、`tsc -b && vite build` |

---

## 三、项目目录结构

```text
.
├── docker-compose.yml                # 生产环境容器编排（PostgreSQL 16 + Redis 7 + Backend + Nginx）
├── .env.prod.example                 # 生产环境 Docker Compose 变量模板
├── backend/                          # FastAPI 后端服务
│   ├── Dockerfile                    # Python 3.11 非 root 生产镜像（自动执行 Alembic 迁移）
│   ├── alembic/
│   │   ├── env.py
│   │   └── versions/
│   │       └── 0001_initial_schema.py # 正式初始迁移脚本（完整 14 张核心表与索引）
│   ├── app/
│   │   ├── api/
│   │   │   ├── deps.py               # JWT 鉴权、TRUSTED_PROXIES 可信 IP 解析与 RBAC 依赖
│   │   │   └── v1/                   # RESTful API 路由
│   │   ├── core/                     # 配置（含生产安全强校验）、JWT/Fernet、Redis Fail-Closed 验证码与限流、权限、日志
│   │   ├── db/                       # DeclarativeBase、双库适配类型、Session 管理
│   │   ├── models/                   # SQLAlchemy 2.x ORM 模型（14 张核心表）
│   │   ├── repositories/             # 数据仓储层（原子乐观锁、Token 原子抢占、导入过期原子抢占、游标导出）
│   │   ├── schemas/                  # Pydantic v2 请求校验与脱敏响应模型
│   │   ├── services/                 # 核心业务层（会话轮换认证、设备 Diff、Excel 引擎、审计）
│   │   ├── utils/                    # Excel 模板/错误报告/防公式注入流式导出工具
│   │   └── tests/                    # Pytest 自动化测试套件（28 项全量用例，含安全专项 T01-T14）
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
│   │   ├── api/                      # Axios 实例（withCredentials + CSRF + 401 单飞刷新）与分模块 API
│   │   ├── components/               # 路由/按钮权限守卫、ECharts 封装、三步防重/可恢复 Excel 导入弹窗
│   │   ├── hooks/                    # usePermission、useDict
│   │   ├── layouts/                  # BasicLayout（浅色分组侧边栏 + 首次登录强制改密弹窗）
│   │   ├── pages/                    # 登录页（拓扑背景+图形验证码）、仪表盘、设备台账、凭据、系统与审计页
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
| **网络资产** | `/assets/devices` | 13 维组合筛选、排序分页、新增/编辑抽屉（强制乐观锁）、详情时间轴、批量删除、Excel 导入导出 | `/api/v1/devices/*`, `/api/v1/import-export/*` |
| **网络资产** | `/assets/credentials` | 加密凭据模板 CRUD（仅展示脱敏状态，编辑留空保持原密文） | `/api/v1/credentials/*` |
| **网络资产** | `/assets/change-history` | 全局资产变更检索、字段级前后 Diff 对比表格与原始 JSON 快照 | `/api/v1/logs/asset-changes` |
| **系统配置** | `/system/users` | 系统用户管理、即时启停开关、多角色分配、管理员密码重置（自动撤销会话） | `/api/v1/users/*` |
| **系统配置** | `/system/roles` | 角色 CRUD、内置角色保护、卡片式细粒度权限分配抽屉 | `/api/v1/roles/*` |
| **系统配置** | `/system/dictionaries` | 厂商/类型/角色/状态/协议字典维护，支持 Tag 颜色与 JSON 扩展元数据 | `/api/v1/dictionaries/*` |
| **系统配置** | `/system/sites` | 物理机房/园区站点管理与关联设备删除保护 | `/api/v1/sites/*` |
| **系统配置** | `/system/departments` | 多级部门组织架构管理与子部门/设备删除保护 | `/api/v1/departments/*` |
| **安全审计** | `/system/audit-logs` | 全链路操作审计日志检索，展示 `Request-ID`、可信来源 IP 与脱敏参数 | `/api/v1/logs/operations` |

---

## 五、本地开发快速启动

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

> 生成安全密钥参考命令：
> * `python -c "import secrets; print(secrets.token_hex(32))"`（用于 `JWT_SECRET_KEY`）
> * `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`（用于 `CREDENTIAL_ENCRYPTION_KEY`）

### 2. 启动前端服务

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

## 六、Docker Compose 生产环境部署

项目根目录已提供完整的生产容器编排文件 `docker-compose.yml`（包含 **PostgreSQL 16 + Redis 7 + FastAPI 4 Workers + Nginx**），数据库、Redis 与后端 API 均运行在内部隔离网段 `172.28.0.0/16`，不向宿主机直接暴露端口。

### 1. 准备生产环境变量

```bash
cp .env.prod.example .env.prod
```

编辑 `.env.prod`，务必替换全部 `CHANGE_ME` 占位符，并按实际域名配置：
* `POSTGRES_PASSWORD` / `REDIS_PASSWORD`：高强度随机密码
* `JWT_SECRET_KEY`：至少 32 位随机 Hex 字符串
* `CREDENTIAL_ENCRYPTION_KEY`：合法 Fernet 密钥
* `CORS_ORIGINS`：实际前端 HTTPS 域名白名单，如 `["https://netops.yourcompany.com"]`
* `TRUSTED_PROXIES`：默认已包含 Compose 内部网段 `172.28.0.0/16`；若前端 Nginx 之前还有企业负载均衡/HTTPS 网关，请同步加入上游网关网段并调整 `frontend/nginx.conf` 中的 `X-Forwarded-For` 策略

### 2. 构建并启动服务

```bash
docker compose --env-file .env.prod up -d --build
```

后端容器启动时会自动执行 `alembic upgrade head` 完成全部 14 张表的创建或增量迁移，并在 `/health` 健康检查通过后由 Nginx 对外提供服务。

### 3. 首次初始化超级管理员与基础字典

仅在首次空库部署时执行一次（密码通过一次性环境变量传入，不写入 `.env.prod`）：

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
```

> **HTTPS 说明**：生产环境建议在 `frontend` 容器前置企业级 TLS 终结网关（或为 `nginx.conf` 挂载 SSL 证书并监听 `443`），以配合 `COOKIE_SECURE=true` 安全下发 `HttpOnly` Refresh Cookie。

---

## 七、默认角色与权限体系

系统内置 4 大角色与 14 项细粒度权限：

| 角色编码 | 角色名称 | 默认权限范围 |
| :--- | :--- | :--- |
| `super_admin` | 超级管理员 | 系统全量权限（内置保护，自动放行） |
| `network_admin` | 网络管理员 | 仪表盘、设备增删改查、Excel 导入导出、**管理全部导入任务 (`import:manage_all`)**、加密凭据、字典/站点/部门管理、日志审计 |
| `network_operator` | 网络运维人员 | 仪表盘、设备查询/编辑/导出、日志查看 |
| `normal_user` | 普通用户 | 仅仪表盘与设备资产只读查询 |

---

## 八、测试与构建验证

### 后端自动化测试

```powershell
cd backend
pytest app/tests -v
```

当前覆盖 6 个测试模块共 **28 项自动化用例**，涵盖双 Token HttpOnly Cookie 认证（响应体零泄露）、Refresh Token 并发原子轮换与事务回滚、JWT `iss`/`aud` 强校验、Redis Fail-Closed 与多 Worker 限流、生产 CORS 白名单、可信代理 XFF 解析、生产初始化无默认口令与演示数据隔离、数据库原子乐观锁与主数据校验、Excel 导入任务隔离/过期原子抢占/并发抢占/ZIP 防护与游标流式导出、以及 Fernet 凭据脱敏。

### 前端类型检查与生产构建

```powershell
cd frontend
npm run typecheck
npm run build
```
