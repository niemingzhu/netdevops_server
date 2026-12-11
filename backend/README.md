# 企业级网络设备资产管理系统 — 后端服务 (NetOps Asset Management API)

基于 **Python 3.11+ / FastAPI / SQLAlchemy 2.x / Pydantic v2 / Alembic / PostgreSQL** 构建的企业级网络设备资产管理后端服务，支持多厂商（Huawei / H3C / Cisco / Ruijie 等）网络设备全生命周期管理、RBAC 细粒度权限控制、加密凭据隔离、资产字段级变更追踪、Excel 预检导入与防公式注入流式导出。

---

## 一、目录结构

```text
backend/
├── alembic/                      # Alembic 数据库版本迁移脚本
│   ├── env.py
│   └── script.py.mako
├── alembic.ini
├── scripts/
│   └── init_db.py                # 幂等初始化脚本（4大角色、13项权限、字典、超管、测试设备）
├── app/
│   ├── main.py                   # FastAPI 应用入口、中间件（Request-ID / CORS / 耗时）
│   ├── core/
│   │   ├── config.py             # Pydantic Settings 环境变量配置（禁止占位符密钥）
│   │   ├── security.py           # JWT Access/Refresh、Bcrypt 密码哈希、Fernet 凭据加解密
│   │   ├── permissions.py        # RBAC 权限编码常量与校验器
│   │   ├── exception_handlers.py # 统一业务异常与全局 JSON 异常处理器
│   │   └── logging.py            # 按天轮转结构化日志（app.log / error.log）
│   ├── db/
│   │   ├── base.py               # DeclarativeBase、PG/SQLite 双库适配类型、软删除 Mixin
│   │   └── session.py            # Engine、SessionLocal 与 get_db 依赖注入
│   ├── models/                   # SQLAlchemy 2.x ORM 模型（13 张核心表）
│   ├── schemas/                  # Pydantic v2 请求校验与脱敏响应模型
│   ├── repositories/             # 数据仓储层（多条件筛选、白名单排序、统计聚合）
│   ├── services/                 # 核心业务逻辑层（认证、设备 Diff、Excel 引擎、审计）
│   ├── utils/
│   │   └── excel_helper.py       # Excel 模板生成、公式注入防护、流式导出工具
│   ├── api/
│   │   ├── deps.py               # JWT 鉴权与 require_permissions RBAC 依赖注入
│   │   └── v1/                   # RESTful API 路由（auth/devices/dashboard/import_export/...）
│   └── tests/                    # Pytest 自动化测试套件
├── requirements.txt
└── .env.example
```

---

## 二、快速启动

### 1. 安装依赖

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 2. 配置环境变量

复制 `.env.example` 为 `.env` 并生成安全密钥（**生产环境请将 `DATABASE_URL` 指向 PostgreSQL**）：

```powershell
copy .env.example .env

# 生成 JWT_SECRET_KEY
python -c "import secrets; print(secrets.token_hex(32))"

# 生成 CREDENTIAL_ENCRYPTION_KEY (Fernet 32-byte urlsafe base64)
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

### 3. 数据库迁移与初始化

**PostgreSQL 生产/测试环境（推荐 Alembic）：**

```powershell
alembic revision --autogenerate -m "0001_initial_schema"
alembic upgrade head
python scripts/init_db.py
```

**本地 SQLite 快速演示环境：**

直接将 `.env` 中 `DATABASE_URL` 设为 `sqlite:///./netops_dev.db`，运行：

```powershell
python scripts/init_db.py
```

默认初始化超管账号：`admin`（密码由 `.env` 中 `INIT_ADMIN_PASSWORD` 指定，默认 `Admin@NetOps2026!`）。

### 4. 启动服务

```powershell
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

* 健康检查端点：`GET /health`
* Swagger 在线文档：`/docs`（`APP_ENV=production` 时自动关闭）
* ReDoc 文档：`/redoc`

---

## 三、核心 API 模块一览（Prefix: `/api/v1`）

| 模块 | 路径前缀 | 核心能力 |
| :--- | :--- | :--- |
| **认证中心** | `/auth` | 登录签发双 Token、Refresh 换新、退出登录、当前用户信息与权限、修改个人密码 |
| **网络设备资产** | `/devices` | CRUD、13 维组合筛选与白名单排序、批量软删除、乐观锁 `version` 校验、多维统计 |
| **统计仪表盘** | `/dashboard` | KPI 概览、厂商/类型/状态/站点/区域分布、近 7 天变更趋势、近期变更动态 |
| **Excel 导入导出** | `/import-export` | 动态下拉模板下载、预检（不落库）、`skip`/`update`/`reject` 确认导入、任务查询、错误报告下载、防公式注入流式导出 |
| **加密凭据管理** | `/credentials` | Fernet 加密存储 SSH/Enable/SNMP 凭据，API 响应仅返回 `has_*` 布尔状态 |
| **基础主数据** | `/dictionaries`, `/sites`, `/departments` | 统一数据字典、物理站点、多级部门维护与删除保护 |
| **用户与角色** | `/users`, `/roles` | 用户启停/重置密码、4 大默认角色、权限分配与内置角色保护 |
| **审计与变更日志** | `/logs` | 全链路操作审计日志（敏感参数自动脱敏）、设备字段级前后 Diff 变更历史 |

---

## 四、默认角色与权限体系

| 角色编码 | 角色名称 | 默认权限范围 |
| :--- | :--- | :--- |
| `super_admin` | 超级管理员 | 拥有系统全部权限（自动放行） |
| `network_admin` | 网络管理员 | 设备增删改查、批量导入导出、凭据/字典/站点部门管理、日志与仪表盘 |
| `network_operator` | 网络运维人员 | 设备查询/修改/导出、日志与仪表盘 |
| `normal_user` | 普通用户 | 仅仪表盘与设备资产只读查询 |

---

## 五、安全机制要点

1. **凭据隔离与认证加密**：设备资产表不保存任何明文密码；独立 `device_credentials` 表使用 `Fernet (AES-128-CBC + HMAC-SHA256)` 加密落库，主密钥由环境变量 `CREDENTIAL_ENCRYPTION_KEY` 注入。
2. **审计脱敏**：`AuditService` 自动递归将 `password`、`enable_secret`、`snmp_community`、`token` 等字段替换为 `******`。
3. **防 SQL 注入**：全部查询采用 SQLAlchemy 2.x 参数绑定，动态排序字段经过 `ALLOWED_SORT_FIELDS` 白名单严格校验。
4. **防 Excel 公式注入**：导出与错误报告中对以 `=`、`+`、`-`、`@`、`\t`、`\r` 开头的字符串自动前置单引号中和。
5. **并发与软删除保护**：`network_devices` 内置乐观锁 `version` 字段与 PostgreSQL/SQLite 部分唯一索引（仅对 `is_deleted=false` 强制唯一）。

---

## 六、运行自动化测试

测试套件使用独立的内存 SQLite 实例，不会污染本地开发库：

```powershell
cd backend
pytest app/tests -v
```
