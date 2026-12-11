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
  * **数据库共享暂存与并发防重**：预检数据存入 `import_tasks.staging_data`（支持多实例共享，默认 24 小时自动过期清理），确认阶段通过原子状态抢占（`previewed -> processing`）防止并发重复导入；按操作人隔离导入任务（支持 `import:manage_all` 跨用户管理），前端弹窗支持执行中防关闭与超时/断网状态恢复查询。
  * **游标分批流式导出**：按主键倒序游标分批读取设备并流式输出 `.xlsx`，自动中和 `=` / `+` / `-` / `@` 等公式注入载荷，且严禁导出任何凭据字段。
* **加密凭据模板与安全隔离**：设备资产表不存储任何明文密码；独立 `device_credentials` 表采用 `Fernet (AES-128-CBC + HMAC-SHA256)` 加密存储 SSH 密码、Enable 密码、SSH 私钥、SNMP Community 与 SNMPv3 密钥，API 与前端仅展示 `has_*` 脱敏配置状态。
* **企业级认证与会话安全**：
  * **内存短期 Access Token + HttpOnly Refresh Cookie**：Access Token 有效期 15 分钟且仅存前端内存（不落 `localStorage`），Refresh Token 存放于 `HttpOnly + Secure + SameSite` Cookie，刷新接口强制 Double-Submit CSRF 校验（`X-CSRF-Token`）。
  * **Refresh Token 持久化轮换与重放吊销**：`refresh_tokens` 表持久化 SHA-256 哈希，刷新采用一次性轮换；检测到旧 Token 重放时级联吊销整个会话家族；退出登录、改密或禁用账号立即撤销服务端会话。
  * **JWT 声明与登录防爆破**：强制签发并校验 `iss`/`aud`/`jti`/`sub`/`exp`/`iat`；内置一次性 SVG 图形验证码与账号/IP 双维度登录失败频率限制（`HTTP 429`），支持 Redis 多 Worker 共享存储与本地内存自动回退；全站启用 CSP 内容安全策略与安全响应头。
* **全链路审计与字段级 Diff 追踪**：每次资产增删改与批量导入均自动写入 `asset_change_logs`，前端支持字段级红绿前后对比表格与原始 JSON 快照双视图；所有业务接口均记录带 `Request-ID` 与客户端 IP 的操作审计日志，并自动对密码与 Token 字段递归脱敏。

---

## 二、技术栈

| 层级 | 核心技术 |
| :--- | :--- |
| **前端** | React 19、TypeScript 5.7、Vite 6、Ant Design 6（原生支持 React 19）、React Router 7、TanStack Query 5、Zustand 5、Axios、ECharts 5、Day.js |
| **后端** | Python 3.11+、FastAPI、SQLAlchemy 2.x、Pydantic v2、Alembic、python-jose、Passlib (Bcrypt)、Cryptography (Fernet)、OpenPyXL、Redis 5、Uvicorn |
| **数据库与缓存** | SQLite（本地开发默认）、PostgreSQL 16（生产环境推荐，已内置正式初始迁移脚本）；Redis 7（生产多 Worker 共享验证码与登录限流） |
| **测试与构建** | Pytest（21 项后端内存 SQLite 隔离自动化用例）、Alembic 升降级验证、`tsc -b && vite build`（前端严格类型检查与分包构建） |

---

## 三、项目目录结构

```text
.
├── backend/                          # FastAPI 后端服务
│   ├── alembic/
│   │   ├── env.py
│   │   └── versions/
│   │       └── 0001_initial_schema.py # 生产可用初始迁移脚本（完整 14 张核心表与索引）
│   ├── app/
│   │   ├── api/
│   │   │   ├── deps.py               # JWT 鉴权与 require_permissions RBAC 依赖
│   │   │   └── v1/                   # RESTful API 路由（auth/dashboard/devices/import_export/credentials/dictionaries/sites/departments/users/roles/logs）
│   │   ├── core/                     # 配置、JWT/Fernet 安全、Redis/内存验证码与限流、权限编码、异常处理、按天轮转日志
│   │   ├── db/                       # DeclarativeBase、双库适配类型、Session 管理
│   │   ├── models/                   # SQLAlchemy 2.x ORM 模型（14 张核心表，含 refresh_tokens）
│   │   ├── repositories/             # 数据仓储层（13 维筛选、原子乐观锁、游标导出、任务抢占与隔离）
│   │   ├── schemas/                  # Pydantic v2 请求校验与脱敏响应模型
│   │   ├── services/                 # 核心业务层（会话轮换认证、设备 Diff、Excel 引擎、审计）
│   │   ├── utils/                    # Excel 模板/错误报告/防公式注入流式导出工具
│   │   └── tests/                    # Pytest 自动化测试套件（21 项全量用例）
│   ├── scripts/init_db.py            # 幂等初始化脚本（4 角色、14 权限、字典、超管、演示设备）
│   ├── requirements.txt
│   ├── .env.example
│   └── README.md                     # 后端专项说明文档
│
├── frontend/                         # React 19 + TypeScript 前端应用
│   ├── index.html                    # SPA 入口 HTML（含 CSP 内容安全策略）
│   ├── src/
│   │   ├── api/                      # Axios 实例（withCredentials + CSRF + 401 无感刷新）与分模块 API
│   │   ├── components/               # 路由/按钮权限守卫、ECharts 封装、三步防重/可恢复 Excel 导入弹窗
│   │   ├── hooks/                    # usePermission、useDict（字典缓存 Hook）
│   │   ├── layouts/                  # BasicLayout（浅色极简分组侧边栏 + 顶部导航 + 个人中心）
│   │   ├── pages/
│   │   │   ├── login/                # 左右分栏动态拓扑背景登录页（集成一次性图形验证码）
│   │   │   ├── dashboard/            # 资产统计仪表盘
│   │   │   ├── assets/               # 设备台账、加密凭据模板、全局资产变更记录
│   │   │   ├── system/               # 用户、角色权限、数据字典、物理站点、部门组织、操作审计日志
│   │   │   └── exception/            # 403 / 404 异常页
│   │   ├── router/                   # 懒加载路由与分组菜单配置
│   │   ├── stores/                   # Zustand 内存认证态（不存 localStorage）与应用布局态
│   │   ├── types/                    # TypeScript 接口契约定义
│   │   └── utils/                    # Blob 流下载与中文文件名解析工具
│   ├── vite.config.ts                # Vite 代理（/api、/health -> 8000）与生产拆包配置
│   ├── package.json
│   ├── .env.example
│   └── README.md                     # 前端专项说明文档
│
├── .gitignore
└── README.md                         # 项目总览与全栈使用指南（本文件）
```

---

## 四、功能模块与页面一览

前端采用浅色极简分组导航布局，依据当前用户 RBAC 权限动态渲染菜单与路由：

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
| **安全审计** | `/system/audit-logs` | 全链路操作审计日志检索，展示 `Request-ID`、来源 IP 与脱敏参数 | `/api/v1/logs/operations` |

---

## 五、快速启动指南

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

# 初始化数据库（本地默认使用 SQLite: netops_dev.db，或执行 alembic upgrade head）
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

# 安装依赖
npm install

# 启动 Vite 开发服务器（监听 5173 端口，自动代理 /api 与 /health 至 8000 端口）
npm run dev
```

### 3. 访问地址与默认账号

* **前端 Web 系统**：浏览器打开 `localhost:5173`（或 `127.0.0.1:5173`）
* **后端 Swagger 文档**：浏览器打开 `127.0.0.1:8000/docs`（生产模式 `APP_ENV=production` 自动关闭）
* **后端健康检查**：`GET 127.0.0.1:8000/health`
* **默认超级管理员账号**：
  * 用户名：`admin`
  * 密码：`Admin@NetOps2026!`（由 `backend/.env` 中 `INIT_ADMIN_PASSWORD` 控制，登录需输入图形验证码；首次登录后建议通过侧边栏底部「个人中心」修改密码）

---

## 六、默认角色与权限体系

系统内置 4 大角色与 14 项细粒度权限：

| 角色编码 | 角色名称 | 默认权限范围 |
| :--- | :--- | :--- |
| `super_admin` | 超级管理员 | 系统全量权限（内置保护，自动放行） |
| `network_admin` | 网络管理员 | 仪表盘、设备增删改查、Excel 导入导出、**管理全部导入任务 (`import:manage_all`)**、加密凭据、字典/站点/部门管理、日志审计 |
| `network_operator` | 网络运维人员 | 仪表盘、设备查询/编辑/导出、日志查看 |
| `normal_user` | 普通用户 | 仅仪表盘与设备台账只读查询 |

---

## 七、测试与生产构建

### 后端自动化测试

测试套件基于独立内存 SQLite 运行，不会影响本地开发库：

```powershell
cd backend
pytest app/tests -v
```

当前覆盖 5 个测试模块共 **21 项自动化用例**（健康检查、图形验证码防重放、Refresh Token 轮换与家族吊销、HttpOnly Cookie + CSRF + 安全响应头、JWT `iss`/`aud` 强校验、账号/IP 双维度登录限流、RBAC 越权、设备 CRUD 与数据库级原子乐观锁/唯一性冲突/主数据与字典校验、导入任务隔离与 `import:manage_all`、导入原子抢占与暂存过期清理、ZIP 炸弹与分块大小拦截、游标流式导出与公式注入防护、Fernet 凭据加密脱敏）。

### 前端类型检查与生产构建

```powershell
cd frontend
npm run typecheck
npm run build
```

生产构建产物输出至 `frontend/dist/`，已配置按 `react-vendor` / `antd-vendor` / `query-vendor` / `chart-vendor` 与路由级懒加载拆包。

---

## 八、生产环境部署建议

1. **数据库切换至 PostgreSQL 16**：在 `backend/.env` 中配置 `DATABASE_URL=postgresql+psycopg://...`，直接执行已提交的正式 Alembic 迁移脚本初始化全部 14 张表与种子数据：
   ```bash
   cd backend
   alembic upgrade head
   python scripts/init_db.py
   ```
2. **多 Worker 部署启用 Redis**：若以 `uvicorn app.main:app --workers 4` 等多进程模式部署，务必在 `backend/.env` 中配置 `REDIS_URL=redis://...`，以确保图形验证码与账号/IP 登录频率限制跨进程共享。
3. **前后端反向代理与 HTTPS**：使用 Nginx 托管 `frontend/dist/` 静态资源并开启 HTTPS，配置 `client_max_body_size 12m;` 前置限制上传体积，配置 `try_files $uri $uri/ /index.html;` 支持前端 SPA 路由，并将 `/api/` 与 `/health` 反向代理至后端进程。
4. **密钥与运行模式**：生产环境务必设置 `APP_ENV=production`（自动开启 `COOKIE_SECURE=true` 并关闭 `/docs`），妥善保管 `JWT_SECRET_KEY` 与 `CREDENTIAL_ENCRYPTION_KEY`。
