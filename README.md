# 企业级网络设备资产管理系统 (NetOps Asset Management)

基于 **FastAPI + React 19 + TypeScript + Ant Design 6** 构建的企业级全栈网络设备资产管理平台，面向多厂商（Huawei / H3C / Cisco / Ruijie 等）企业网络基础设施，提供资产全生命周期台账、RBAC 细粒度权限控制、Fernet 加密凭据隔离、字段级资产变更 Diff 追踪、Excel 两阶段预检导入与防公式注入流式导出、以及可视化统计仪表盘。

---

## 一、核心特性

* **可视化资产统计仪表盘**：实时展示设备总数、在线率、30 天内维保到期预警、近 7 天变更次数，以及 5 组自适应 ECharts 多维图表（厂商占比环形图、设备类型柱状图、资产/在线状态切换条形图、站点/区域分布图、近 7 天变更趋势折线图）与近期变更快照。
* **多厂商网络设备台账**：支持 13 维组合筛选（主机名、管理 IP、厂商、型号、类型、角色、站点、区域、部门、状态、在线状态、责任人、创建时间范围）、白名单安全排序、分页查询、软删除、批量删除与**乐观锁（`version`）并发更新保护**。
* **Excel 两阶段安全导入与流式导出**：
  * 动态生成带必填高亮、隐藏字典下拉验证与填表说明的 `.xlsx` 标准模板。
  * 先执行预检查（格式校验、IPv4/IPv6 校验、文件内与数据库双维度查重，预检阶段不落库），确认后按 `reject`（整批拒绝）/ `skip`（跳过重复）/ `update`（覆盖更新）三种策略正式入库，并支持下载行级错误报告。
  * 支持按当前筛选条件或全量流式导出 `.xlsx`，自动中和 `=` / `+` / `-` / `@` 等公式注入载荷，且严禁导出任何凭据字段。
* **加密凭据模板与安全隔离**：设备资产表不存储任何明文密码；独立 `device_credentials` 表采用 `Fernet (AES-128-CBC + HMAC-SHA256)` 加密存储 SSH 密码、Enable 密码、SSH 私钥、SNMP Community 与 SNMPv3 密钥，API 与前端仅展示 `has_*` 脱敏配置状态。
* **全链路审计与字段级 Diff 追踪**：每次资产增删改与批量导入均自动写入 `asset_change_logs`，前端支持字段级红绿前后对比表格与原始 JSON 快照双视图；所有业务接口均记录带 `Request-ID` 与客户端 IP 的操作审计日志，并自动对密码与 Token 字段递归脱敏。
* **双 Token 无感认证与 RBAC 权限**：JWT Access/Refresh 双 Token 认证机制，前端 Axios 拦截器内置 401 并发锁静默刷新队列；支持 4 大内置角色与 13 项细粒度权限，覆盖后端 API 依赖注入、前端路由守卫、浅色分组侧边栏动态菜单与按钮级权限控制。

---

## 二、技术栈

| 层级 | 核心技术 |
| :--- | :--- |
| **前端** | React 19、TypeScript 5.7、Vite 6、Ant Design 6（原生支持 React 19）、React Router 7、TanStack Query 5、Zustand 5、Axios、ECharts 5、Day.js |
| **后端** | Python 3.11+、FastAPI、SQLAlchemy 2.x、Pydantic v2、Alembic、PyJWT、Passlib (Bcrypt)、Cryptography (Fernet)、OpenPyXL、Pandas、Uvicorn |
| **数据库** | SQLite（本地开发默认）、PostgreSQL 16（生产环境推荐，双库类型兼容） |
| **测试与构建** | Pytest（后端内存 SQLite 隔离测试）、`tsc -b && vite build`（前端严格类型检查与分包构建） |

---

## 三、项目目录结构

```text
.
├── backend/                          # FastAPI 后端服务
│   ├── alembic/                      # Alembic 数据库版本迁移脚本
│   ├── app/
│   │   ├── api/
│   │   │   ├── deps.py               # JWT 鉴权与 require_permissions RBAC 依赖
│   │   │   └── v1/                   # RESTful API 路由（auth/dashboard/devices/import_export/credentials/dictionaries/sites/departments/users/roles/logs）
│   │   ├── core/                     # 配置、安全加解密、权限编码、异常处理、按天轮转日志
│   │   ├── db/                       # DeclarativeBase、双库适配类型、Session 管理
│   │   ├── models/                   # SQLAlchemy 2.x ORM 模型（13 张核心表）
│   │   ├── repositories/             # 数据仓储层（13 维筛选、白名单排序、统计聚合）
│   │   ├── schemas/                  # Pydantic v2 请求校验与脱敏响应模型
│   │   ├── services/                 # 核心业务层（认证、设备 Diff、Excel 引擎、审计）
│   │   ├── utils/                    # Excel 模板/错误报告/防公式注入流式导出工具
│   │   └── tests/                    # Pytest 自动化测试套件（11 项全量用例）
│   ├── scripts/init_db.py            # 幂等初始化脚本（角色、权限、字典、超管、演示设备）
│   ├── requirements.txt
│   ├── .env.example
│   └── README.md                     # 后端专项说明文档
│
├── frontend/                         # React 19 + TypeScript 前端应用
│   ├── src/
│   │   ├── api/                      # Axios 实例（401 无感刷新）与分模块 API 封装
│   │   ├── components/               # 路由/按钮权限守卫、ECharts 封装、三步 Excel 导入弹窗
│   │   ├── hooks/                    # usePermission、useDict（字典缓存 Hook）
│   │   ├── layouts/                  # BasicLayout（浅色极简分组侧边栏 + 顶部导航 + 个人中心）
│   │   ├── pages/
│   │   │   ├── login/                # 登录页
│   │   │   ├── dashboard/            # 资产统计仪表盘
│   │   │   ├── assets/               # 设备台账、加密凭据模板、全局资产变更记录
│   │   │   ├── system/               # 用户、角色权限、数据字典、物理站点、部门组织、操作审计日志
│   │   │   └── exception/            # 403 / 404 异常页
│   │   ├── router/                   # 懒加载路由与分组菜单配置
│   │   ├── stores/                   # Zustand 持久化认证态与应用布局态
│   │   ├── types/                    # TypeScript 接口契约定义
│   │   └── utils/                    # Blob 流下载与中文文件名解析工具
│   ├── vite.config.ts                # Vite 代理（/api、/health -> 8000）与生产拆包配置
│   ├── package.json
│   ├── .env.example
│   └── README.md                     # 前端专项说明文档
│
└── README.md                         # 项目总览与全栈使用指南（本文件）
```

---

## 四、功能模块与页面一览

前端采用浅色极简分组导航布局，依据当前用户 RBAC 权限动态渲染菜单与路由：

| 侧边栏分组 | 页面路由 | 功能说明 | 对应后端接口前缀 |
| :--- | :--- | :--- | :--- |
| **全局总览** | `/dashboard` | KPI 指标卡片、5 组 ECharts 图表、近期变更动态与快照抽屉 | `/api/v1/dashboard/*` |
| **网络资产** | `/assets/devices` | 13 维组合筛选、排序分页、新增/编辑抽屉（乐观锁）、详情时间轴、批量删除、Excel 导入导出 | `/api/v1/devices/*`, `/api/v1/import-export/*` |
| **网络资产** | `/assets/credentials` | 加密凭据模板 CRUD（仅展示脱敏状态，编辑留空保持原密文） | `/api/v1/credentials/*` |
| **网络资产** | `/assets/change-history` | 全局资产变更检索、字段级前后 Diff 对比表格与原始 JSON 快照 | `/api/v1/logs/asset-changes` |
| **系统配置** | `/system/users` | 系统用户管理、即时启停开关、多角色分配、管理员密码重置 | `/api/v1/users/*` |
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

# 初始化数据库（本地默认使用 SQLite: netops_dev.db）
python scripts/init_db.py

# 启动 FastAPI 开发服务器（监听 8000 端口）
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
  * 密码：`Admin@NetOps2026!`（由 `backend/.env` 中 `INIT_ADMIN_PASSWORD` 控制，首次登录后建议通过侧边栏底部「个人中心」或右上角菜单修改密码）

---

## 六、默认角色与权限体系

| 角色编码 | 角色名称 | 默认权限范围 |
| :--- | :--- | :--- |
| `super_admin` | 超级管理员 | 系统全量权限（内置保护，自动放行） |
| `network_admin` | 网络管理员 | 仪表盘、设备增删改查、Excel 导入导出、加密凭据、字典/站点/部门管理、日志审计 |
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

当前覆盖 5 个测试模块共 11 项自动化用例（健康检查、双 Token 认证与 RBAC 越权、设备 CRUD 与乐观锁/筛选排序/仪表盘、Excel 预检三策略与公式注入防护、主数据与 Fernet 凭据加密脱敏）。

### 前端类型检查与生产构建

```powershell
cd frontend
npm run typecheck
npm run build
```

生产构建产物输出至 `frontend/dist/`，已配置按 `react-vendor` / `antd-vendor` / `query-vendor` / `chart-vendor` 与路由级懒加载拆包。

---

## 八、生产环境部署建议

1. **数据库切换至 PostgreSQL 16**：在 `backend/.env` 中配置 `DATABASE_URL=postgresql+psycopg://...`，并使用 Alembic 执行版本迁移：
   ```bash
   alembic revision --autogenerate -m "0001_initial_schema"
   alembic upgrade head
   python scripts/init_db.py
   ```
2. **前后端反向代理**：使用 Nginx 托管 `frontend/dist/` 静态资源，配置 `try_files $uri $uri/ /index.html;` 支持前端 SPA 路由，并将 `/api/` 与 `/health` 反向代理至 Uvicorn/Gunicorn 后端进程。
3. **密钥与运行模式**：生产环境务必设置 `APP_ENV=production`，并妥善保管 `JWT_SECRET_KEY` 与 `CREDENTIAL_ENCRYPTION_KEY`（更换加密主密钥前需对已有凭据执行密钥轮换）。
