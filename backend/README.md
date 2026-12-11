# 企业级网络设备资产管理系统 — 后端服务 (NetOps Asset Management API)

基于 **Python 3.11+ / FastAPI / SQLAlchemy 2.x / Pydantic v2 / Alembic / PostgreSQL / Redis** 构建的企业级网络设备资产管理后端服务，支持多厂商（Huawei / H3C / Cisco / Ruijie 等）网络设备全生命周期管理、RBAC 细粒度权限控制、加密凭据隔离、资产字段级变更追踪、Excel 两阶段安全导入与游标流式导出。

---

## 一、目录结构

```text
backend/
├── alembic/
│   ├── env.py
│   ├── script.py.mako
│   └── versions/
│       └── 0001_initial_schema.py # 正式初始迁移脚本（完整 14 张核心表、外键与部分唯一索引）
├── alembic.ini
├── scripts/
│   └── init_db.py                # 幂等初始化脚本（4大角色、14项权限、字典、超管、演示设备）
├── app/
│   ├── main.py                   # FastAPI 应用入口、中间件（Request-ID / CORS / CSP 与安全响应头 / 耗时）
│   ├── core/
│   │   ├── config.py             # Pydantic Settings 环境变量配置（JWT/Cookie/Redis/限流/Excel 防护阈值）
│   │   ├── security.py           # JWT (iss/aud/jti/sub)、Refresh Token SHA-256 哈希、Bcrypt、Fernet 凭据加解密
│   │   ├── captcha.py            # 一次性 SVG 图形验证码（Redis GETDEL/Lua 原子消费 + 内存回退）
│   │   ├── rate_limiter.py       # 账号 + IP 双维度登录失败频率限制（Redis 共享 + 内存回退）
│   │   ├── permissions.py        # RBAC 14 项权限编码常量与校验器（含 import:manage_all）
│   │   ├── exception_handlers.py # 统一业务异常与全局 JSON 异常处理器
│   │   └── logging.py            # 按天轮转结构化日志（app.log / error.log）
│   ├── db/
│   │   ├── base.py               # DeclarativeBase、PG/SQLite 双库适配类型、软删除 Mixin
│   │   └── session.py            # Engine、SessionLocal 与 get_db 依赖注入
│   ├── models/                   # SQLAlchemy 2.x ORM 模型（14 张核心表，含 refresh_tokens）
│   ├── schemas/                  # Pydantic v2 请求校验与脱敏响应模型
│   ├── repositories/             # 数据仓储层（13 维筛选、原子乐观锁、游标导出、任务原子抢占与过期清理）
│   ├── services/                 # 核心业务逻辑层（会话轮换认证、设备 Diff、Excel 引擎、审计）
│   ├── utils/
│   │   └── excel_helper.py       # Excel 模板生成、公式注入防护、流式导出工具
│   ├── api/
│   │   ├── deps.py               # JWT 鉴权与 require_permissions RBAC 依赖注入
│   │   └── v1/                   # RESTful API 路由（auth/devices/dashboard/import_export/...）
│   └── tests/                    # Pytest 自动化测试套件（21 项全量用例）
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

复制 `.env.example` 为 `.env` 并生成安全密钥（**生产环境请将 `DATABASE_URL` 指向 PostgreSQL，多 Worker 环境请配置 `REDIS_URL`**）：

```powershell
copy .env.example .env

# 生成 JWT_SECRET_KEY
python -c "import secrets; print(secrets.token_hex(32))"

# 生成 CREDENTIAL_ENCRYPTION_KEY (Fernet 32-byte urlsafe base64)
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

### 3. 数据库迁移与初始化

**PostgreSQL 生产/测试环境（直接执行已提交的正式 Alembic 迁移脚本）：**

```powershell
cd backend
alembic upgrade head
python scripts/init_db.py
```

**本地 SQLite 快速演示环境：**

将 `.env` 中 `DATABASE_URL` 设为 `sqlite:///./netops_dev.db`，运行：

```powershell
cd backend
python scripts/init_db.py
```

默认初始化超管账号：`admin`（密码由 `.env` 中 `INIT_ADMIN_PASSWORD` 指定，默认 `Admin@NetOps2026!`）。

### 4. 启动服务

务必在 `backend/` 目录下运行（确保正确加载 `app` 模块与 `.env`）：

```powershell
cd backend
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

* 健康检查端点：`GET /health`
* Swagger 在线文档：`/docs`（`APP_ENV=production` 时自动关闭）
* ReDoc 文档：`/redoc`

---

## 三、核心 API 模块一览（Prefix: `/api/v1`）

| 模块 | 路径前缀 | 核心能力 |
| :--- | :--- | :--- |
| **认证中心** | `/auth` | 一次性图形验证码 (`/captcha`)、登录签发短期 Access Token + HttpOnly Refresh Cookie + CSRF Cookie、Refresh 一次性轮换与重放家族吊销、退出撤销服务端会话、当前用户信息、修改密码 |
| **网络设备资产** | `/devices` | CRUD、13 维组合筛选与白名单排序、批量软删除、必填 `version` 数据库级原子乐观锁、主数据与字典强校验、多维统计 |
| **统计仪表盘** | `/dashboard` | KPI 概览、厂商/类型/状态/站点/区域分布、近 7 天变更趋势、近期变更动态 |
| **Excel 导入导出** | `/import-export` | 动态下拉模板下载、64 KiB 分块上传与 ZIP 安全预检、数据库共享暂存（24h TTL）、原子状态抢占确认导入（`skip`/`update`/`reject`）、按操作人隔离任务查询与错误报告下载、主键游标分批防公式注入流式导出 |
| **加密凭据管理** | `/credentials` | Fernet 加密存储 SSH/Enable/SNMP 凭据，API 响应仅返回 `has_*` 布尔状态 |
| **基础主数据** | `/dictionaries`, `/sites`, `/departments` | 统一数据字典、物理站点、多级部门维护与删除保护 |
| **用户与角色** | `/users`, `/roles` | 用户启停/重置密码（自动撤销历史会话）、4 大默认角色、14 项权限分配与内置角色保护 |
| **审计与变更日志** | `/logs` | 全链路操作审计日志（敏感参数自动脱敏）、设备字段级前后 Diff 变更历史 |

---

## 四、默认角色与权限体系

| 角色编码 | 角色名称 | 默认权限范围 |
| :--- | :--- | :--- |
| `super_admin` | 超级管理员 | 拥有系统全部权限（自动放行） |
| `network_admin` | 网络管理员 | 设备增删改查、批量导入导出、管理全部导入任务 (`import:manage_all`)、凭据/字典/站点部门管理、日志与仪表盘 |
| `network_operator` | 网络运维人员 | 设备查询/修改/导出、日志与仪表盘 |
| `normal_user` | 普通用户 | 仅仪表盘与设备资产只读查询 |

---

## 五、安全与高并发机制要点

1. **会话与认证安全**：
   * Access Token 默认 15 分钟短有效期；JWT 强制签发并验证 `iss`、`aud`、`jti`、`sub`、`exp`、`iat`。
   * Refresh Token 仅持久化 SHA-256 哈希至 `refresh_tokens` 表，下发为 `HttpOnly + Secure + SameSite` Cookie，刷新接口强制校验 Double-Submit CSRF Token（`X-CSRF-Token`），发现旧 Token 重放立即级联吊销同一 `family_id` 会话家族。
   * 退出登录、修改密码、管理员重置密码及禁用账号均立即撤销服务端对应会话。
2. **多 Worker 验证码与防爆破限流**：
   * 图形验证码采用一次性原子消费（Redis `GETDEL` / Lua 脚本），登录失败按账号（默认 5 次）与 IP（默认 15 次）双维度限流锁定（`HTTP 429`）；验证码错误仅计入 IP 维度防止恶意锁定他人账号。
3. **数据库级并发保护与完整性校验**：
   * 设备更新强制提交 `version` 并通过 `UPDATE ... WHERE id=:id AND is_deleted=false AND version=:v` 原子更新，影响 0 行返回 `HTTP 409`；并发写入触发 `IntegrityError` 统一回滚并转换为明确 `HTTP 409`。
   * 入库前主动校验站点/部门存在且启用、凭据存在、以及数据字典编码有效。
4. **Excel 导入导出安全与内存控制**：
   * 上传采用 64 KiB 分块读取并前置拦截超限文件（`HTTP 413`），校验 ZIP 完整性、路径遍历与解压总大小（防 ZIP 炸弹），使用 `openpyxl` `read_only=True` 流式解析并限制工作表数、行数与解析耗时。
   * 导入确认通过 `UPDATE import_tasks SET status='processing' WHERE task_no=:no AND status='previewed'` 防止并发重复执行；暂存数据存数据库并带 24 小时过期自动清理；导出采用主键倒序游标分批查询并及时 `expunge`，避免全表驻留内存。
5. **凭据隔离、审计脱敏与防注入**：
   * `device_credentials` 表使用 `Fernet (AES-128-CBC + HMAC-SHA256)` 加密落库；`AuditService` 递归脱敏密码与 Token；动态排序采用白名单；导出与错误报告自动中和公式注入载荷；全局响应注入 `CSP`、`X-Content-Type-Options`、`X-Frame-Options` 等安全头。

---

## 六、运行自动化测试与迁移验证

测试套件使用独立的内存 SQLite 实例，不会污染本地开发库：

```powershell
cd backend
pytest app/tests -v
```

当前共包含 **21 项全量自动化测试**，覆盖认证会话轮换、Cookie/CSRF、验证码与双维度限流、RBAC 隔离、数据库原子乐观锁与主数据校验、导入任务隔离/原子抢占/过期清理/ZIP 安全防护、游标流式导出以及 Fernet 凭据加密脱敏。
