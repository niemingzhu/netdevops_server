import { useEffect, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  Button,
  Card,
  Drawer,
  Form,
  Input,
  Modal,
  Select,
  Space,
  Switch,
  Table,
  Tag,
  Typography,
  message,
} from 'antd';
import type { ColumnsType, TablePaginationConfig } from 'antd/es/table';
import {
  EditOutlined,
  KeyOutlined,
  PlusOutlined,
  ReloadOutlined,
  SearchOutlined,
} from '@ant-design/icons';
import dayjs from 'dayjs';
import { departmentsApi, rolesApi, usersApi } from '@/api/system';
import { useAuthStore } from '@/stores/useAuthStore';
import type { UserCreate, UserItem, UserUpdate } from '@/types/system';

interface FilterValues {
  keyword?: string;
  is_active?: boolean;
  role_code?: string;
}

export default function UsersPage() {
  const queryClient = useQueryClient();
  const currentUser = useAuthStore((s) => s.user);
  const [filterForm] = Form.useForm<FilterValues>();
  const [drawerForm] = Form.useForm<UserCreate>();
  const [pwdForm] = Form.useForm<{ new_password: string; confirm_password: string }>();

  const [queryParams, setQueryParams] = useState<{
    keyword?: string;
    is_active?: boolean;
    role_code?: string;
    page: number;
    page_size: number;
  }>({ page: 1, page_size: 20 });

  const [drawerOpen, setDrawerOpen] = useState(false);
  const [editingUser, setEditingUser] = useState<UserItem | null>(null);
  const [resetPwdUser, setResetPwdUser] = useState<UserItem | null>(null);

  const usersQuery = useQuery({
    queryKey: ['system', 'users', queryParams],
    queryFn: () => usersApi.list(queryParams),
    placeholderData: (prev) => prev,
  });

  const rolesQuery = useQuery({
    queryKey: ['system', 'roles', 'all'],
    queryFn: () => rolesApi.list({ page: 1, page_size: 100 }),
    staleTime: 60_000,
  });

  const deptsQuery = useQuery({
    queryKey: ['system', 'departments', 'all'],
    queryFn: () => departmentsApi.list({ is_active: true, page: 1, page_size: 200 }),
    staleTime: 60_000,
  });

  const invalidateUsers = () => {
    void queryClient.invalidateQueries({ queryKey: ['system', 'users'] });
  };

  const createMutation = useMutation({
    mutationFn: (payload: UserCreate) => usersApi.create(payload),
    onSuccess: () => {
      message.success('用户创建成功');
      setDrawerOpen(false);
      invalidateUsers();
    },
  });

  const updateMutation = useMutation({
    mutationFn: ({ id, payload }: { id: number; payload: UserUpdate }) =>
      usersApi.update(id, payload),
    onSuccess: () => {
      message.success('用户信息更新成功');
      setDrawerOpen(false);
      setEditingUser(null);
      invalidateUsers();
    },
  });

  const statusMutation = useMutation({
    mutationFn: ({ id, isActive }: { id: number; isActive: boolean }) =>
      usersApi.updateStatus(id, isActive),
    onSuccess: (updated) => {
      message.success(`账号 ${updated.username} 已${updated.is_active ? '启用' : '禁用'}`);
      invalidateUsers();
    },
  });

  const resetPwdMutation = useMutation({
    mutationFn: ({ id, newPassword }: { id: number; newPassword: string }) =>
      usersApi.resetPassword(id, newPassword),
    onSuccess: () => {
      message.success('用户密码已重置');
      setResetPwdUser(null);
      pwdForm.resetFields();
    },
  });

  useEffect(() => {
    if (!drawerOpen) return;
    if (editingUser) {
      drawerForm.setFieldsValue({
        username: editingUser.username,
        real_name: editingUser.real_name,
        email: editingUser.email || '',
        phone: editingUser.phone || '',
        department_id: editingUser.department_id,
        is_active: editingUser.is_active,
        role_ids: editingUser.roles.map((r) => r.id),
      });
    } else {
      drawerForm.resetFields();
      drawerForm.setFieldsValue({
        is_active: true,
        role_ids: [],
      });
    }
  }, [drawerOpen, editingUser, drawerForm]);

  const handleSearch = (values: FilterValues) => {
    setQueryParams({
      keyword: values.keyword?.trim() || undefined,
      is_active: values.is_active,
      role_code: values.role_code || undefined,
      page: 1,
      page_size: queryParams.page_size,
    });
  };

  const handleReset = () => {
    filterForm.resetFields();
    setQueryParams({ page: 1, page_size: queryParams.page_size });
  };

  const handleTableChange = (pagination: TablePaginationConfig) => {
    setQueryParams((prev) => ({
      ...prev,
      page: pagination.current || 1,
      page_size: pagination.pageSize || 20,
    }));
  };

  const handleSubmit = async () => {
    const values = await drawerForm.validateFields();
    if (editingUser) {
      updateMutation.mutate({
        id: editingUser.id,
        payload: {
          real_name: values.real_name.trim(),
          email: values.email?.trim() || null,
          phone: values.phone?.trim() || null,
          department_id: values.department_id ?? null,
          is_active: values.is_active,
          role_ids: values.role_ids || [],
        },
      });
    } else {
      createMutation.mutate({
        username: values.username.trim(),
        password: values.password,
        real_name: values.real_name.trim(),
        email: values.email?.trim() || null,
        phone: values.phone?.trim() || null,
        department_id: values.department_id ?? null,
        is_active: values.is_active ?? true,
        role_ids: values.role_ids || [],
      });
    }
  };

  const handleResetPwdSubmit = async () => {
    if (!resetPwdUser) return;
    const values = await pwdForm.validateFields();
    resetPwdMutation.mutate({ id: resetPwdUser.id, newPassword: values.new_password });
  };

  const deptMap = Object.fromEntries(
    (deptsQuery.data?.items || []).map((d) => [d.id, d.name]),
  );

  const columns: ColumnsType<UserItem> = [
    {
      title: '登录账号',
      dataIndex: 'username',
      width: 140,
      render: (val: string, record) => (
        <Space size={6}>
          <Typography.Text strong>{val}</Typography.Text>
          {record.is_superuser && <Tag color="blue">超管</Tag>}
        </Space>
      ),
    },
    { title: '真实姓名', dataIndex: 'real_name', width: 120 },
    {
      title: '所属角色',
      dataIndex: 'roles',
      width: 220,
      render: (roles: UserItem['roles']) =>
        roles.length > 0 ? (
          <Space size={[4, 4]} wrap>
            {roles.map((r) => (
              <Tag key={r.id} color={r.is_active ? 'geekblue' : 'default'}>
                {r.name}
              </Tag>
            ))}
          </Space>
        ) : (
          '-'
        ),
    },
    {
      title: '所属部门',
      dataIndex: 'department_id',
      width: 140,
      render: (deptId: number | null) => (deptId ? deptMap[deptId] || `#${deptId}` : '-'),
    },
    { title: '邮箱', dataIndex: 'email', width: 180, ellipsis: true, render: (v) => v || '-' },
    { title: '手机号', dataIndex: 'phone', width: 130, render: (v) => v || '-' },
    {
      title: '启用状态',
      dataIndex: 'is_active',
      width: 100,
      render: (active: boolean, record) => (
        <Switch
          checked={active}
          size="small"
          disabled={record.is_superuser || record.id === currentUser?.id}
          loading={statusMutation.isPending && statusMutation.variables?.id === record.id}
          onChange={(checked) => statusMutation.mutate({ id: record.id, isActive: checked })}
        />
      ),
    },
    {
      title: '最后登录时间',
      dataIndex: 'last_login_at',
      width: 165,
      render: (val: string | null) => (val ? dayjs(val).format('YYYY-MM-DD HH:mm:ss') : '从未登录'),
    },
    {
      title: '操作',
      key: 'actions',
      fixed: 'right',
      width: 165,
      render: (_, record) => (
        <Space size={4}>
          <Button
            type="link"
            size="small"
            icon={<EditOutlined />}
            onClick={() => {
              setEditingUser(record);
              setDrawerOpen(true);
            }}
          >
            编辑
          </Button>
          <Button
            type="link"
            size="small"
            icon={<KeyOutlined />}
            onClick={() => {
              setResetPwdUser(record);
              pwdForm.resetFields();
            }}
          >
            重置密码
          </Button>
        </Space>
      ),
    },
  ];

  return (
    <div className="netops-page-container">
      <Card size="small" className="netops-filter-card">
        <Form<FilterValues> form={filterForm} onFinish={handleSearch} layout="inline">
          <Form.Item name="keyword" label="关键字">
            <Input placeholder="账号 / 姓名 / 邮箱" allowClear style={{ width: 200 }} />
          </Form.Item>
          <Form.Item name="role_code" label="角色">
            <Select
              placeholder="全部角色"
              allowClear
              style={{ width: 160 }}
              options={(rolesQuery.data?.items || []).map((r) => ({
                label: r.name,
                value: r.code,
              }))}
            />
          </Form.Item>
          <Form.Item name="is_active" label="状态">
            <Select
              placeholder="全部状态"
              allowClear
              style={{ width: 120 }}
              options={[
                { label: '已启用', value: true },
                { label: '已禁用', value: false },
              ]}
            />
          </Form.Item>
          <Form.Item>
            <Space>
              <Button type="primary" htmlType="submit" icon={<SearchOutlined />}>
                查询
              </Button>
              <Button onClick={handleReset}>重置</Button>
            </Space>
          </Form.Item>
        </Form>
      </Card>

      <Card
        size="small"
        className="netops-table-card"
        title={
          <Space>
            <span>系统用户管理</span>
            <Tag color="blue">共 {usersQuery.data?.total ?? 0} 人</Tag>
          </Space>
        }
        extra={
          <Space>
            <Button
              type="primary"
              icon={<PlusOutlined />}
              onClick={() => {
                setEditingUser(null);
                setDrawerOpen(true);
              }}
            >
              新增用户
            </Button>
            <Button
              icon={<ReloadOutlined />}
              loading={usersQuery.isFetching}
              onClick={() => void usersQuery.refetch()}
            >
              刷新
            </Button>
          </Space>
        }
      >
        <Table<UserItem>
          rowKey="id"
          loading={usersQuery.isLoading || usersQuery.isFetching}
          columns={columns}
          dataSource={usersQuery.data?.items || []}
          scroll={{ x: 1250 }}
          onChange={handleTableChange}
          pagination={{
            current: queryParams.page,
            pageSize: queryParams.page_size,
            total: usersQuery.data?.total || 0,
            showSizeChanger: true,
            showTotal: (t) => `共 ${t} 条记录`,
          }}
        />
      </Card>

      <Drawer
        title={editingUser ? `编辑用户 — ${editingUser.username}` : '新增系统用户'}
        open={drawerOpen}
        onClose={() => {
          setDrawerOpen(false);
          setEditingUser(null);
        }}
        width={520}
        destroyOnClose
        extra={
          <Space>
            <Button
              onClick={() => {
                setDrawerOpen(false);
                setEditingUser(null);
              }}
            >
              取消
            </Button>
            <Button
              type="primary"
              loading={createMutation.isPending || updateMutation.isPending}
              onClick={() => void handleSubmit()}
            >
              保存
            </Button>
          </Space>
        }
      >
        <Form<UserCreate> form={drawerForm} layout="vertical">
          <Form.Item
            name="username"
            label="登录账号"
            rules={[
              { required: true, message: '请输入登录账号' },
              { pattern: /^[a-zA-Z0-9_.-]{2,50}$/, message: '2-50 位字母、数字或 _ . -' },
            ]}
          >
            <Input placeholder="如：zhangsan" disabled={Boolean(editingUser)} />
          </Form.Item>

          {!editingUser && (
            <Form.Item
              name="password"
              label="初始密码"
              rules={[
                { required: true, message: '请输入初始密码' },
                { min: 8, message: '密码长度至少 8 位' },
              ]}
            >
              <Input.Password placeholder="至少 8 位字符" autoComplete="new-password" />
            </Form.Item>
          )}

          <Form.Item
            name="real_name"
            label="真实姓名"
            rules={[{ required: true, message: '请输入真实姓名' }]}
          >
            <Input placeholder="如：张工" maxLength={64} />
          </Form.Item>

          <Form.Item name="role_ids" label="分配角色">
            <Select
              mode="multiple"
              placeholder="选择一个或多个角色"
              options={(rolesQuery.data?.items || []).map((r) => ({
                label: `${r.name} (${r.code})`,
                value: r.id,
              }))}
            />
          </Form.Item>

          <Form.Item name="department_id" label="所属部门">
            <Select
              placeholder="选择所属部门"
              allowClear
              showSearch
              optionFilterProp="label"
              options={(deptsQuery.data?.items || []).map((d) => ({
                label: `${d.name} (${d.code})`,
                value: d.id,
              }))}
            />
          </Form.Item>

          <Form.Item name="email" label="邮箱">
            <Input placeholder="user@example.com" maxLength={120} />
          </Form.Item>

          <Form.Item name="phone" label="联系电话">
            <Input placeholder="手机或分机号" maxLength={20} />
          </Form.Item>

          <Form.Item name="is_active" label="启用账号" valuePropName="checked">
            <Switch disabled={Boolean(editingUser?.is_superuser)} />
          </Form.Item>
        </Form>
      </Drawer>

      <Modal
        title={`重置密码 — ${resetPwdUser?.username || ''}`}
        open={Boolean(resetPwdUser)}
        onOk={() => void handleResetPwdSubmit()}
        onCancel={() => {
          setResetPwdUser(null);
          pwdForm.resetFields();
        }}
        confirmLoading={resetPwdMutation.isPending}
        okText="确认重置"
        cancelText="取消"
      >
        <Form form={pwdForm} layout="vertical" style={{ marginTop: 16 }}>
          <Form.Item
            name="new_password"
            label="新密码"
            rules={[
              { required: true, message: '请输入新密码' },
              { min: 8, message: '新密码长度不能少于 8 位' },
            ]}
          >
            <Input.Password placeholder="至少 8 位字符" autoComplete="new-password" />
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
                  return Promise.reject(new Error('两次输入的密码不一致'));
                },
              }),
            ]}
          >
            <Input.Password placeholder="请再次输入新密码" autoComplete="new-password" />
          </Form.Item>
        </Form>
      </Modal>
    </div>
  );
}
