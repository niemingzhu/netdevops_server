import { useMemo, useState } from 'react';
import { Outlet, useLocation, useNavigate } from 'react-router-dom';
import {
  Avatar,
  Breadcrumb,
  Button,
  Dropdown,
  Form,
  Input,
  Layout,
  Menu,
  Modal,
  Space,
  Tag,
  Tooltip,
  Typography,
  message,
  theme,
  type MenuProps,
} from 'antd';
import {
  ClusterOutlined,
  KeyOutlined,
  LogoutOutlined,
  MenuFoldOutlined,
  MenuUnfoldOutlined,
  UserOutlined,
} from '@ant-design/icons';
import { authApi } from '@/api/auth';
import { APP_MENU_ITEMS, findBreadcrumbTitles, type AppMenuItem } from '@/router/routes';
import { useAppStore } from '@/stores/useAppStore';
import { useAuthStore } from '@/stores/useAuthStore';

const { Header, Sider, Content } = Layout;

type AntdMenuItem = Required<MenuProps>['items'][number];

function filterMenuItems(
  items: AppMenuItem[],
  hasPermission: (code?: string | string[]) => boolean,
  collapsed: boolean,
): AntdMenuItem[] {
  const result: AntdMenuItem[] = [];
  for (const item of items) {
    if (item.permission && !hasPermission(item.permission)) {
      continue;
    }
    if (item.children && item.children.length > 0) {
      const visibleChildren = filterMenuItems(item.children, hasPermission, collapsed);
      if (visibleChildren.length === 0) continue;
      if (item.isGroup) {
        if (collapsed) {
          // 折叠态下平铺子菜单图标，避免 group 标题占位
          result.push(...visibleChildren);
        } else {
          result.push({
            type: 'group',
            key: item.key,
            label: item.label,
            children: visibleChildren,
          });
        }
      } else {
        result.push({
          key: item.key,
          icon: item.icon,
          label: item.label,
          children: visibleChildren,
        });
      }
    } else {
      result.push({
        key: item.key,
        icon: item.icon,
        label: item.label,
      });
    }
  }
  return result;
}

export function BasicLayout() {
  const navigate = useNavigate();
  const location = useLocation();
  const { token } = theme.useToken();

  const collapsed = useAppStore((s) => s.sidebarCollapsed);
  const toggleSidebar = useAppStore((s) => s.toggleSidebar);

  const user = useAuthStore((s) => s.user);
  const clearAuth = useAuthStore((s) => s.clearAuth);
  const hasPermission = useAuthStore((s) => s.hasPermission);

  const [pwdModalOpen, setPwdModalOpen] = useState(false);
  const [pwdLoading, setPwdLoading] = useState(false);
  const [pwdForm] = Form.useForm();
  const forceChangePwd = Boolean(user?.must_change_password);

  const menuItems = useMemo(
    () => filterMenuItems(APP_MENU_ITEMS, hasPermission, collapsed),
    [hasPermission, user, collapsed],
  );

  const breadcrumbs = useMemo(
    () => findBreadcrumbTitles(location.pathname),
    [location.pathname],
  );

  const handleLogout = async () => {
    try {
      await authApi.logout();
    } catch {
      // 忽略网络错误，强制清理本地会话
    } finally {
      clearAuth();
      message.success('已安全退出登录');
      navigate('/login', { replace: true });
    }
  };

  const handleChangePassword = async () => {
    try {
      const values = await pwdForm.validateFields();
      setPwdLoading(true);
      await authApi.changePassword({
        old_password: values.old_password,
        new_password: values.new_password,
      });
      message.success('密码修改成功，请重新登录');
      setPwdModalOpen(false);
      pwdForm.resetFields();
      clearAuth();
      navigate('/login', { replace: true });
    } catch {
      // 表单校验或接口错误已提示
    } finally {
      setPwdLoading(false);
    }
  };

  const userMenu: MenuProps['items'] = [
    {
      key: 'change-pwd',
      icon: <KeyOutlined />,
      label: '修改登录密码',
      onClick: () => setPwdModalOpen(true),
    },
    { type: 'divider' },
    {
      key: 'logout',
      icon: <LogoutOutlined />,
      label: '退出登录',
      danger: true,
      onClick: handleLogout,
    },
  ];

  return (
    <Layout style={{ minHeight: '100vh' }}>
      <Sider
        theme="light"
        trigger={null}
        collapsible
        collapsed={collapsed}
        width={232}
        className="netops-sider"
        style={{
          position: 'sticky',
          top: 0,
          height: '100vh',
          overflow: 'hidden',
        }}
      >
        <div
          style={{
            height: 60,
            flexShrink: 0,
            display: 'flex',
            alignItems: 'center',
            justifyContent: collapsed ? 'center' : 'flex-start',
            padding: collapsed ? '0' : '0 20px',
            gap: 10,
            borderBottom: '1px solid #f0f0f0',
            cursor: 'pointer',
          }}
          onClick={() => navigate('/dashboard')}
        >
          <div
            style={{
              width: 32,
              height: 32,
              borderRadius: 8,
              background: '#eef4ff',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              flexShrink: 0,
            }}
          >
            <ClusterOutlined style={{ fontSize: 18, color: '#1677ff' }} />
          </div>
          {!collapsed && (
            <Typography.Text
              strong
              style={{ color: '#1f2937', fontSize: 15, whiteSpace: 'nowrap', letterSpacing: 0.3 }}
            >
              NetOps 资产管理
            </Typography.Text>
          )}
        </div>

        <div className="netops-sider-scroll">
          <Menu
            theme="light"
            mode="inline"
            className="netops-sider-menu"
            selectedKeys={[location.pathname]}
            items={menuItems}
            onClick={({ key }) => navigate(key)}
          />
        </div>

        <div className="netops-sider-footer">
          <Tooltip title={collapsed ? '个人中心（修改密码）' : undefined} placement="right">
            <button
              type="button"
              className="netops-sider-footer-btn"
              style={{ justifyContent: collapsed ? 'center' : 'flex-start' }}
              onClick={() => setPwdModalOpen(true)}
            >
              <UserOutlined style={{ fontSize: 16 }} />
              {!collapsed && <span>个人中心</span>}
            </button>
          </Tooltip>
        </div>
      </Sider>

      <Layout>
        <Header
          style={{
            padding: '0 20px',
            height: 60,
            background: token.colorBgContainer,
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            borderBottom: `1px solid ${token.colorBorderSecondary}`,
          }}
        >
          <Space size={16}>
            <Button
              type="text"
              icon={collapsed ? <MenuUnfoldOutlined /> : <MenuFoldOutlined />}
              onClick={toggleSidebar}
              style={{ fontSize: 16 }}
            />
            <Breadcrumb
              items={breadcrumbs.map((title) => ({ title }))}
            />
          </Space>

          <Space size={12}>
            {user?.is_superuser && <Tag color="blue">超级管理员</Tag>}
            <Dropdown menu={{ items: userMenu }} placement="bottomRight">
              <Space style={{ cursor: 'pointer', padding: '4px 8px' }}>
                <Avatar size="small" icon={<UserOutlined />} style={{ backgroundColor: '#1677ff' }} />
                <Typography.Text>{user?.real_name || user?.username}</Typography.Text>
              </Space>
            </Dropdown>
          </Space>
        </Header>

        <Content
          className="netops-content"
          style={{
            margin: 16,
            padding: 16,
            background: token.colorBgContainer,
            borderRadius: token.borderRadiusLG,
            minHeight: 'calc(100vh - 92px)',
            display: 'flex',
            flexDirection: 'column',
          }}
        >
          <Outlet />
        </Content>
      </Layout>

      <Modal
        title={forceChangePwd ? '首次登录请修改初始密码' : '修改登录密码'}
        open={pwdModalOpen || forceChangePwd}
        onOk={handleChangePassword}
        closable={!forceChangePwd}
        maskClosable={!forceChangePwd}
        keyboard={!forceChangePwd}
        cancelButtonProps={forceChangePwd ? { style: { display: 'none' } } : undefined}
        onCancel={() => {
          if (forceChangePwd) return;
          setPwdModalOpen(false);
          pwdForm.resetFields();
        }}
        confirmLoading={pwdLoading}
        okText="确认修改"
        cancelText="取消"
      >
        <Form form={pwdForm} layout="vertical" style={{ marginTop: 16 }}>
          <Form.Item
            name="old_password"
            label="原密码"
            rules={[{ required: true, message: '请输入原密码' }]}
          >
            <Input.Password placeholder="请输入当前登录密码" />
          </Form.Item>
          <Form.Item
            name="new_password"
            label="新密码"
            rules={[
              { required: true, message: '请输入新密码' },
              { min: 8, message: '新密码长度不能少于 8 位' },
            ]}
          >
            <Input.Password placeholder="至少 8 位字符" />
          </Form.Item>
          <Form.Item
            name="confirm_password"
            label="确认新密码"
            dependencies={['new_password']}
            rules={[
              { required: true, message: '请再次输入新密码' },
              ({ getFieldValue }) => ({
                validator(_, value) {
                  if (!value || getFieldValue('new_password') === value) {
                    return Promise.resolve();
                  }
                  return Promise.reject(new Error('两次输入的新密码不一致'));
                },
              }),
            ]}
          >
            <Input.Password placeholder="请再次输入新密码" />
          </Form.Item>
        </Form>
      </Modal>
    </Layout>
  );
}
