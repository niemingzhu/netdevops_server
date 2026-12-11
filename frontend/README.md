# 企业级网络设备资产管理系统 — 前端应用 (NetOps Asset Frontend)

基于 **React 19 + TypeScript 5.7 + Vite 6 + Ant Design 6** 构建的企业级网络设备资产管理前端应用。Ant Design 6 原生支持 React 19，无需额外安装 v5 的 React 19 兼容补丁。

---

## 一、技术栈与核心依赖

| 类别 | 选型 | 说明 |
| :--- | :--- | :--- |
| **核心框架** | React 19 + TypeScript 5.7 + Vite 6 | 严格模式 TypeScript 编译，Vite 6 热更新与按路由/依赖分包 |
| **UI 组件库** | Ant Design 6 (`antd ^6.7`) + `@ant-design/icons ^6.3` | 原生适配 React 19，中文语言包 + 浅色极简分组侧边栏 + 满高自适应列表布局 |
| **路由管理** | React Router 7 | `createBrowserRouter` 懒加载路由与 `RouteGuard` 静默会话恢复/权限守卫 |
| **服务端状态** | TanStack Query 5 (`@tanstack/react-query`) | 接口缓存、分页占位保留、字典 5 分钟全局缓存与变更后自动失效刷新 |
| **客户端状态** | Zustand 5 | 内存认证态（Access Token 仅存内存，不落 `localStorage`）与侧边栏折叠态 |
| **网络请求** | Axios | `withCredentials: true`，自动注入 Bearer Token 与 `X-CSRF-Token`，内置 401 并发锁无感刷新 |
| **数据可视化** | ECharts 5 | `BaseChart` 封装 `ResizeObserver` 自动响应式缩放 |
| **日期处理** | Day.js (`zh-cn`) | 统一中文时间格式化与范围选择器 |

---

## 二、目录结构

```text
frontend/
├── index.html                        # SPA 入口 HTML（含 CSP 内容安全策略）
├── package.json                      # 依赖与脚本配置
├── vite.config.ts                    # Vite 代理 (/api, /health -> 8000) 与分包配置
├── tsconfig.json / tsconfig.app.json # TypeScript 严格类型检查与 @/* 路径别名
├── .env.example                      # 环境变量模板
└── src/
    ├── main.tsx                      # 应用入口（React 19 StrictMode、Day.js 中文）
    ├── App.tsx                       # ConfigProvider 中文主题、AntdApp 与 QueryClientProvider
    ├── index.css                     # 全局样式、浅色分组侧边栏 (.netops-sider*) 与满高列表页布局 (.netops-page-container)
    ├── api/
    │   ├── client.ts                 # Axios 实例（withCredentials、CSRF Header、401 单飞刷新队列与统一错误提示）
    │   ├── auth.ts                   # 图形验证码、登录、登出（撤销服务端 Cookie 会话）、个人信息、修改密码接口
    │   ├── dashboard.ts              # 仪表盘概览、多维图表与近期变更接口
    │   ├── devices.ts                # 设备 CRUD、批量删除、Excel 模板/预检/确认/任务查询/错误报告/导出、下拉主数据
    │   ├── deviceCollection.ts       # 自动采集概览、单台/批量/全量采集、任务与明细查询、历史指标曲线、定时策略 API
    │   ├── credentials.ts            # 加密凭据模板 CRUD 接口
    │   ├── logs.ts                   # 资产变更日志与操作审计日志查询接口
    │   └── system.ts                 # 用户、角色、权限、数据字典、站点、部门管理接口
    ├── components/
    │   ├── AuthGuard/
    │   │   ├── RouteGuard.tsx        # 路由级登录与 RBAC 权限守卫（刷新页面自动通过 HttpOnly Cookie 恢复会话）
    │   │   └── PermissionButton.tsx  # 按钮级权限包裹组件（无权限自动隐藏或禁用）
    │   ├── Charts/
    │   │   └── BaseChart.tsx         # 响应式 ECharts 容器封装
    │   ├── MetricProgress/
    │   │   └── MetricProgress.tsx    # CPU/内存进度条组件（NULL 显示 `--`、阈值着色、悬停显示最近采集时间）
    │   └── ExcelImportModal/
    │       └── ExcelImportModal.tsx  # 三步式安全导入弹窗（执行中防关闭、状态机、超时/断网任务恢复查询）
    ├── hooks/
    │   ├── usePermission.ts          # 组件内权限码校验 Hook
    │   └── useDict.ts                # 数据字典查询与缓存 Hook（输出 options / labelMap / colorMap）
    ├── layouts/
    │   └── BasicLayout.tsx           # 浅色分组侧边栏、顶部面包屑、用户菜单与底部「个人中心」改密弹窗
    ├── pages/
    │   ├── login/                    # 左右分栏动态网络拓扑背景登录页（一次性图形验证码 + 记住账号）
    │   ├── dashboard/                # 资产统计仪表盘（KPI 卡片 + 5 组 ECharts 图表 + 近期变更快照）
    │   ├── assets/
    │   │   ├── devices/              # 网络设备台账（含 CPU/内存进度条与采集轮询）、DeviceFormDrawer、DeviceDetailDrawer（含 ECharts 历史趋势 Tab）
    │   │   ├── credentials/          # 加密凭据模板页（仅展示脱敏状态，编辑留空保留原密文）
    │   │   └── change-history/       # 全局资产变更记录页（字段级红绿 Diff 对比表格 + JSON 快照）
    │   ├── operations/
    │   │   └── device-collection/    # 自动采集与巡检中心（KPI 概览、批次任务与明细抽屉、定时巡检策略管理）
    │   ├── system/
    │   │   ├── users/                # 用户管理（即时启停开关、多角色分配、管理员重置密码）
    │   │   ├── roles/                # 角色与卡片式权限分配抽屉
    │   │   ├── dictionaries/         # 数据字典管理（Tag 颜色 + JSON 扩展元数据）
    │   │   ├── sites/                # 物理站点管理
    │   │   ├── departments/          # 多级部门组织管理
    │   │   └── audit-logs/           # 操作审计日志（可复制 Request-ID 与脱敏参数快照）
    │   └── exception/                # 403 无权限页与 404 未找到页
    ├── router/
    │   ├── routes.tsx                # 浅色分组侧边栏菜单配置与面包屑路径查找
    │   └── index.tsx                 # React Router 懒加载路由表
    ├── stores/
    │   ├── useAuthStore.ts           # 内存 Access Token、当前用户与权限校验 Store（不持久化 Token 至 localStorage）
    │   └── useAppStore.ts            # 侧边栏折叠状态 Store
    ├── types/                        # 对齐后端 Pydantic Schema 的 TypeScript 契约类型（含 deviceCollection.ts 与阈值常量）
    └── utils/
        └── download.ts               # Blob 文件流下载与 Content-Disposition 中文文件名解析
```

---

## 三、环境配置与常用命令

### 环境要求

* **Node.js**：20 LTS 或以上（当前已验证 Node.js v24 + npm 11）

### 环境变量（`.env`）

可按需复制 `.env.example` 为 `.env`：

```dotenv
# API 基础路径（开发环境下由 Vite Proxy 转发至后端服务）
VITE_API_BASE_URL=/api/v1

# 本地开发代理目标地址（默认指向 127.0.0.1:8000）
# VITE_API_PROXY_TARGET=http://127.0.0.1:8000
```

### 开发与构建命令

```powershell
cd frontend

# 安装依赖
npm install

# 启动本地开发服务器（默认监听 5173 端口，自动代理 /api 与 /health 至 8000 端口）
npm run dev

# 仅执行 TypeScript 严格类型检查
npm run typecheck

# 执行类型检查并构建生产产物（输出至 dist/）
npm run build

# 本地预览生产构建产物
npm run preview
```

---

## 四、关键安全与交互机制

1. **防 XSS 内存认证与 HttpOnly Cookie 无感刷新（`useAuthStore.ts`、`api/client.ts`、`RouteGuard.tsx`）**：
   * 短期 Access Token 仅存于 Zustand 内存态，不再写入 `localStorage`（并自动清理历史遗留键）；Refresh Token 由后端存放在 `HttpOnly + Secure + SameSite` Cookie 中，前端脚本不可读取。
   * 页面刷新（F5）或接口返回 `401` 时，Axios 携带 Cookie 与 `X-CSRF-Token` 请求头通过单飞并发锁调用 `/auth/refresh` 静默换新并重放请求；退出登录同步撤销服务端会话并清除 Cookie。
   * `index.html` 内置 CSP 内容安全策略，限制脚本来源与表单/内嵌对象行为。
2. **Excel 导入状态机与异常恢复（`ExcelImportModal.tsx`）**：
   * 上传预检、确认导入与状态查询期间自动锁定弹窗（禁止关闭、遮罩点击与 ESC）及重复提交按钮。
   * 对任务编号实施严格状态管理（`idle / previewed / processing / completed / failed / expired / network_unknown`），并在 `sessionStorage` 跟踪未决任务；若遇请求超时、网络中断或 `409` 冲突，支持一键「重新查询任务状态」核实后端真实进度并下载错误明细报告，完整展示总行数、新增、更新、跳过与失败明细。
3. **三级 RBAC 权限控制**：
   * **菜单级**：`BasicLayout.tsx` 按 `hasPermission` 动态过滤 4 大分组菜单（全局总览、网络资产、系统配置、安全审计），分组下无可见子项时自动隐藏整个分组。
   * **路由级**：`RouteGuard.tsx` 拦截未登录与越权访问（跳转 `/403`）。
   * **按钮级**：`PermissionButton.tsx` 精细控制「新增设备」「Excel 批量导入」「批量删除」等操作按钮显隐。
4. **并发乐观锁与防覆盖**：设备编辑抽屉（`DeviceFormDrawer.tsx`）强制提交当前设备的 `version` 字段，后端执行数据库级原子校验，冲突时返回 `409 Conflict` 并提示刷新台账获取最新版本。
5. **Excel 流式下载与中文文件名解析（`src/utils/download.ts`）**：针对 `/import-export/template`、`/error-report`、`/export` 等二进制接口使用 `responseType: 'blob'`，自动解析后端返回的 `filename*=UTF-8''...` 响应头，避免中文文件名乱码。
6. **设备自动采集与巡检页面交互（`MetricProgress.tsx`、`DeviceDetailDrawer.tsx`、`pages/operations/device-collection/`）**：
   * **指标展示与阈值配置**：CPU/内存使用率由 `MetricProgress` 统一渲染，未采集值（`null` / `undefined`）显示 `--` 而非 `0%`；告警颜色阈值统一维护在 `src/types/deviceCollection.ts` 的 `METRIC_THRESHOLDS`（`0~60%` 绿色、`60~80%` 橙色、`>=80%` 红色）。
   * **非阻塞轮询与自动停止**：在台账页触发单台、批量或全量采集，或在「自动采集与巡检中心」查看运行中任务时，TanStack Query 通过 `refetchInterval` 按 2.5s–3s 轮询进度；一旦任务进入终态（`success` / `partial` / `failed` / `cancelled`），自动停止轮询并支持一键刷新台账。
   * **历史指标曲线与时间窗口**：`DeviceDetailDrawer.tsx` 新增「运行指标历史」Tab，支持近 1h / 6h / 24h / 7d 与自定义时间范围查询，使用 `BaseChart`（ECharts）渲染 CPU 与内存双折线趋势图及近期在线状态时间轴。
   * **定时策略与细粒度按钮控制**：巡检中心依据 `device_collection:read` / `run` / `cancel` / `manage` 分别控制菜单可见性、采集触发、任务取消与定时策略（`interval` / `daily` / `cron`）的增删改启停操作。

### 巡检模块本地联调与调试说明

* **路由与权限确认**：登录账号需具备 `device_collection:read` 才会在侧边栏「网络资产」分组下看到「自动采集与巡检」入口（`/operations/device-collection`）；若存量库刚执行完 `0002_device_collection` 迁移，请先在 `backend/` 下重新执行 `python scripts/init_db.py` 补齐角色权限，然后重新登录刷新前端权限集合。
* **联调异步进度条**：后端需启动 Redis + Celery Worker（或在本地开发 `.env` 临时启用 `CELERY_TASK_ALWAYS_EAGER=true`）；前端通过 Vite 代理将 `/api/v1/device-collection/*` 转发至 `127.0.0.1:8000`，可在浏览器 DevTools Network 面板观察轮询请求与终态停轮行为。

---

## 五、生产部署说明（Nginx 示例）

执行 `npm run build` 后将 `dist/` 目录托管至 Nginx，并配置上传体大小前置限制、SPA 回退与后端 API 反向代理（生产环境建议开启 HTTPS 以配合 `Secure` Cookie）：

```nginx
server {
    listen 80;
    server_name _;

    # 前置限制上传文件大小（与后端 EXCEL_MAX_FILE_SIZE_MB=10 配套留出表单余量）
    client_max_body_size 12m;

    root /usr/share/nginx/html;
    index index.html;

    location / {
        try_files $uri $uri/ /index.html;
    }

    location /api/ {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }

    location /health {
        proxy_pass http://127.0.0.1:8000;
    }
}
```
