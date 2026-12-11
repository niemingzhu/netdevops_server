# 企业级网络设备资产管理系统 — 前端应用 (NetOps Asset Frontend)

基于 **React 19 + TypeScript 5.7 + Vite 6 + Ant Design 6** 构建的企业级网络设备资产管理前端应用。Ant Design 6 原生支持 React 19，无需额外安装 v5 的 React 19 兼容补丁。

---

## 一、技术栈与核心依赖

| 类别 | 选型 | 说明 |
| :--- | :--- | :--- |
| **核心框架** | React 19 + TypeScript 5.7 + Vite 6 | 严格模式 TypeScript 编译，Vite 6 热更新与按路由/依赖分包 |
| **UI 组件库** | Ant Design 6 (`antd ^6.7`) + `@ant-design/icons ^6.3` | 原生适配 React 19，中文语言包 + 浅色极简分组侧边栏主题 |
| **路由管理** | React Router 7 | `createBrowserRouter` 懒加载路由与 `RouteGuard` 权限守卫 |
| **服务端状态** | TanStack Query 5 (`@tanstack/react-query`) | 接口缓存、分页占位保留、字典 5 分钟全局缓存与变更后自动失效刷新 |
| **客户端状态** | Zustand 5 (`persist`) | 持久化登录态（Access/Refresh Token、用户信息、权限判断）与侧边栏折叠态 |
| **网络请求** | Axios | 请求自动注入 Bearer Token；响应拦截器内置 401 并发锁无感 Refresh 重放队列 |
| **数据可视化** | ECharts 5 | `BaseChart` 封装 `ResizeObserver` 自动响应式缩放 |
| **日期处理** | Day.js (`zh-cn`) | 统一中文时间格式化与范围选择器 |

---

## 二、目录结构

```text
frontend/
├── index.html                        # SPA 入口 HTML
├── package.json                      # 依赖与脚本配置
├── vite.config.ts                    # Vite 代理 (/api, /health -> 8000) 与分包配置
├── tsconfig.json / tsconfig.app.json # TypeScript 严格类型检查与 @/* 路径别名
├── .env.example                      # 环境变量模板
└── src/
    ├── main.tsx                      # 应用入口（React 19 StrictMode、Day.js 中文）
    ├── App.tsx                       # ConfigProvider 中文主题、AntdApp 与 QueryClientProvider
    ├── index.css                     # 全局样式与浅色极简分组侧边栏 (.netops-sider*)
    ├── api/
    │   ├── client.ts                 # Axios 实例、401 并发锁静默刷新队列与统一错误提示
    │   ├── auth.ts                   # 登录、登出、个人信息、修改密码接口
    │   ├── dashboard.ts              # 仪表盘概览、多维图表与近期变更接口
    │   ├── devices.ts                # 设备 CRUD、批量删除、Excel 模板/预检/确认/错误报告/导出、下拉主数据
    │   ├── credentials.ts            # 加密凭据模板 CRUD 接口
    │   ├── logs.ts                   # 资产变更日志与操作审计日志查询接口
    │   └── system.ts                 # 用户、角色、权限、数据字典、站点、部门管理接口
    ├── components/
    │   ├── AuthGuard/
    │   │   ├── RouteGuard.tsx        # 路由级登录与 RBAC 权限守卫（刷新页面自动拉取 /auth/me）
    │   │   └── PermissionButton.tsx  # 按钮级权限包裹组件（无权限自动隐藏或禁用）
    │   ├── Charts/
    │   │   └── BaseChart.tsx         # 响应式 ECharts 容器封装
    │   └── ExcelImportModal/
    │       └── ExcelImportModal.tsx  # 三步式安全导入弹窗（模板下载 -> 预检与策略 -> 导入结果/错误报告）
    ├── hooks/
    │   ├── usePermission.ts          # 组件内权限码校验 Hook
    │   └── useDict.ts                # 数据字典查询与缓存 Hook（输出 options / labelMap / colorMap）
    ├── layouts/
    │   └── BasicLayout.tsx           # 浅色分组侧边栏、顶部面包屑、用户菜单与底部「个人中心」改密弹窗
    ├── pages/
    │   ├── login/                    # 登录页（支持登录后回跳 redirect 路径）
    │   ├── dashboard/                # 资产统计仪表盘（KPI 卡片 + 5 组 ECharts 图表 + 近期变更快照）
    │   ├── assets/
    │   │   ├── devices/              # 网络设备台账、DeviceFormDrawer（乐观锁）、DeviceDetailDrawer（时间轴）
    │   │   ├── credentials/          # 加密凭据模板页（仅展示脱敏状态，编辑留空保留原密文）
    │   │   └── change-history/       # 全局资产变更记录页（字段级红绿 Diff 对比表格 + JSON 快照）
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
    │   ├── useAuthStore.ts           # JWT 双 Token、当前用户与权限校验 Store
    │   └── useAppStore.ts            # 侧边栏折叠状态 Store
    ├── types/                        # 对齐后端 Pydantic Schema 的 TypeScript 契约类型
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

## 四、关键实现机制

1. **401 无感刷新（`src/api/client.ts`）**：当 Access Token 过期返回 `401` 时，拦截器通过 `isRefreshing` 并发锁与 `pendingQueue` 队列仅发起一次 `/auth/refresh` 请求，刷新成功后自动重放挂起请求；若 Refresh Token 也失效，则清理本地态并携带当前路径跳转 `/login?redirect=...`。
2. **三级 RBAC 权限控制**：
   * **菜单级**：`BasicLayout.tsx` 按 `hasPermission` 动态过滤 4 大分组菜单（全局总览、网络资产、系统配置、安全审计），分组下无可见子项时自动隐藏整个分组。
   * **路由级**：`RouteGuard.tsx` 拦截未登录与越权访问（跳转 `/403`）。
   * **按钮级**：`PermissionButton.tsx` 精细控制「新增设备」「Excel 批量导入」「批量删除」等操作按钮显隐。
3. **Excel 流式下载与中文文件名解析（`src/utils/download.ts`）**：针对 `/import-export/template`、`/error-report`、`/export` 等二进制接口使用 `responseType: 'blob'`，自动解析后端返回的 `filename*=UTF-8''...` 响应头，避免中文文件名乱码。
4. **并发乐观锁与防覆盖**：设备编辑抽屉（`DeviceFormDrawer.tsx`）自动携带当前设备的 `version` 字段，若后端返回 `409 Conflict` 则提示刷新台账获取最新版本。

---

## 五、生产部署说明（Nginx 示例）

执行 `npm run build` 后将 `dist/` 目录托管至 Nginx，并配置 SPA 回退与后端 API 反向代理：

```nginx
server {
    listen 80;
    server_name _;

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
    }

    location /health {
        proxy_pass http://127.0.0.1:8000;
    }
}
```
