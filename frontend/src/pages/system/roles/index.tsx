import { useEffect, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  Button,
  Card,
  Checkbox,
  Col,
  Drawer,
  Form,
  Input,
  Popconfirm,
  Row,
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
  DeleteOutlined,
  EditOutlined,
  PlusOutlined,
  ReloadOutlined,
  SafetyCertificateOutlined,
  SearchOutlined,
} from '@ant-design/icons';
import dayjs from 'dayjs';
import { rolesApi } from '@/api/system';
import type { PermissionItem, RoleCreate, RoleItem, RoleUpdate } from '@/types/system';

interface FilterValues {
  keyword?: string;
  is_active?: boolean;
}

export default function RolesPage() {
  const queryClient = useQueryClient();
  const [filterForm] = Form.useForm<FilterValues>();
  const [drawerForm] = Form.useForm<RoleCreate>();

  const [queryParams, setQueryParams] = useState<{
    keyword?: string;
    is_active?: boolean;
    page: number;
    page_size: number;
  }>({ page: 1, page_size: 20 });

  const [drawerOpen, setDrawerOpen] = useState(false);
  const [editingRole, setEditingRole] = useState<RoleItem | null>(null);
  const [permRole, setPermRole] = useState<RoleItem | null>(null);
  const [checkedPermIds, setCheckedPermIds] = useState<number[]>([]);

  const rolesQuery = useQuery({
    queryKey: ['system', 'roles', queryParams],
    queryFn: () => rolesApi.list(queryParams),
    placeholderData: (prev) => prev,
  });

  const permsQuery = useQuery({
    queryKey: ['system', 'permissions'],
    queryFn: rolesApi.listPermissions,
    staleTime: 5 * 60 * 1000,
  });

  const invalidateRoles = () => {
    void queryClient.invalidateQueries({ queryKey: ['system', 'roles'] });
  };

  const createMutation = useMutation({
    mutationFn: (payload: RoleCreate) => rolesApi.create(payload),
    onSuccess: () => {
      message.success('角色创建成功');
      setDrawerOpen(false);
      invalidateRoles();
    },
  });

  const updateMutation = useMutation({
    mutationFn: ({ id, payload }: { id: number; payload: RoleUpdate }) =>
      rolesApi.update(id, payload),
    onSuccess: () => {
      message.success('角色更新成功');
      setDrawerOpen(false);
      setEditingRole(null);
      invalidateRoles();
    },
  });

  const assignPermMutation = useMutation({
    mutationFn: ({ id, permIds }: { id: number; permIds: number[] }) =>
      rolesApi.assignPermissions(id, permIds),
    onSuccess: () => {
      message.success('角色权限分配已保存');
      setPermRole(null);
      invalidateRoles();
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (id: number) => rolesApi.remove(id),
    onSuccess: () => {
      message.success('角色已删除');
      invalidateRoles();
    },
  });

  useEffect(() => {
    if (!drawerOpen) return;
    if (editingRole) {
      drawerForm.setFieldsValue({
        code: editingRole.code,
        name: editingRole.name,
        description: editingRole.description || '',
        is_active: editingRole.is_active,
        permission_ids: editingRole.permissions.map((p) => p.id),
      });
    } else {
      drawerForm.resetFields();
      drawerForm.setFieldsValue({ is_active: true, permission_ids: [] });
    }
  }, [drawerOpen, editingRole, drawerForm]);

  const handleSearch = (values: FilterValues) => {
    setQueryParams({
      keyword: values.keyword?.trim() || undefined,
      is_active: values.is_active,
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
    if (editingRole) {
      updateMutation.mutate({
        id: editingRole.id,
        payload: {
          name: values.name.trim(),
          description: values.description?.trim() || null,
          is_active: values.is_active,
        },
      });
    } else {
      createMutation.mutate({
        code: values.code.trim(),
        name: values.name.trim(),
        description: values.description?.trim() || null,
        is_active: values.is_active ?? true,
        permission_ids: values.permission_ids || [],
      });
    }
  };

  const allPerms: PermissionItem[] = permsQuery.data || [];

  const columns: ColumnsType<RoleItem> = [
    {
      title: '角色编码',
      dataIndex: 'code',
      width: 165,
      render: (val: string, record) => (
        <Space size={6}>
          <Typography.Text code>{val}</Typography.Text>
          {record.is_builtin && <Tag color="blue">内置</Tag>}
        </Space>
      ),
    },
    {
      title: '角色名称',
      dataIndex: 'name',
      width: 150,
      render: (val: string) => <Typography.Text strong>{val}</Typography.Text>,
    },
    {
      title: '已授权权限',
      dataIndex: 'permissions',
      width: 340,
      render: (perms: PermissionItem[]) =>
        perms.length > 0 ? (
          <Space size={[4, 4]} wrap>
            {perms.slice(0, 5).map((p) => (
              <Tag key={p.id} color="processing">
                {p.name}
              </Tag>
            ))}
            {perms.length > 5 && <Tag>+{perms.length - 5} 项</Tag>}
          </Space>
        ) : (
          <Typography.Text type="secondary">未分配权限</Typography.Text>
        ),
    },
    {
      title: '状态',
      dataIndex: 'is_active',
      width: 90,
      render: (active: boolean) => (
        <Tag color={active ? 'green' : 'default'}>{active ? '启用' : '禁用'}</Tag>
      ),
    },
    { title: '角色描述', dataIndex: 'description', ellipsis: true, render: (v) => v || '-' },
    {
      title: '更新时间',
      dataIndex: 'updated_at',
      width: 165,
      render: (val: string) => dayjs(val).format('YYYY-MM-DD HH:mm:ss'),
    },
    {
      title: '操作',
      key: 'actions',
      fixed: 'right',
      width: 220,
      render: (_, record) => (
        <Space size={4}>
          <Button
            type="link"
            size="small"
            icon={<SafetyCertificateOutlined />}
            onClick={() => {
              setPermRole(record);
              setCheckedPermIds(record.permissions.map((p) => p.id));
            }}
          >
            分配权限
          </Button>
          <Button
            type="link"
            size="small"
            icon={<EditOutlined />}
            onClick={() => {
              setEditingRole(record);
              setDrawerOpen(true);
            }}
          >
            编辑
          </Button>
          {!record.is_builtin && (
            <Popconfirm
              title={`确认删除角色「${record.name}」？`}
              okText="删除"
              okButtonProps={{ danger: true }}
              cancelText="取消"
              onConfirm={() => deleteMutation.mutate(record.id)}
            >
              <Button type="link" size="small" danger icon={<DeleteOutlined />}>
                删除
              </Button>
            </Popconfirm>
          )}
        </Space>
      ),
    },
  ];

  return (
    <div className="netops-page-container">
      <Card size="small" className="netops-filter-card">
        <Form<FilterValues> form={filterForm} onFinish={handleSearch} layout="inline">
          <Form.Item name="keyword" label="关键字">
            <Input placeholder="角色编码 / 名称" allowClear style={{ width: 200 }} />
          </Form.Item>
          <Form.Item name="is_active" label="状态">
            <Select
              placeholder="全部状态"
              allowClear
              style={{ width: 120 }}
              options={[
                { label: '启用', value: true },
                { label: '禁用', value: false },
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
            <span>角色与权限管理</span>
            <Tag color="blue">共 {rolesQuery.data?.total ?? 0} 个角色</Tag>
          </Space>
        }
        extra={
          <Space>
            <Button
              type="primary"
              icon={<PlusOutlined />}
              onClick={() => {
                setEditingRole(null);
                setDrawerOpen(true);
              }}
            >
              新增角色
            </Button>
            <Button
              icon={<ReloadOutlined />}
              loading={rolesQuery.isFetching}
              onClick={() => void rolesQuery.refetch()}
            >
              刷新
            </Button>
          </Space>
        }
      >
        <Table<RoleItem>
          rowKey="id"
          loading={rolesQuery.isLoading || rolesQuery.isFetching}
          columns={columns}
          dataSource={rolesQuery.data?.items || []}
          scroll={{ x: 1220 }}
          onChange={handleTableChange}
          pagination={{
            current: queryParams.page,
            pageSize: queryParams.page_size,
            total: rolesQuery.data?.total || 0,
            showSizeChanger: true,
            showTotal: (t) => `共 ${t} 条记录`,
          }}
        />
      </Card>

      <Drawer
        title={editingRole ? `编辑角色 — ${editingRole.name}` : '新增系统角色'}
        open={drawerOpen}
        onClose={() => {
          setDrawerOpen(false);
          setEditingRole(null);
        }}
        width={520}
        destroyOnClose
        extra={
          <Space>
            <Button
              onClick={() => {
                setDrawerOpen(false);
                setEditingRole(null);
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
        <Form<RoleCreate> form={drawerForm} layout="vertical">
          <Form.Item
            name="code"
            label="角色编码"
            rules={[
              { required: true, message: '请输入角色编码' },
              { pattern: /^[a-zA-Z0-9_:-]{2,50}$/, message: '2-50 位字母、数字、下划线或冒号' },
            ]}
          >
            <Input placeholder="如：net_auditor" disabled={Boolean(editingRole)} />
          </Form.Item>
          <Form.Item
            name="name"
            label="角色名称"
            rules={[{ required: true, message: '请输入角色名称' }]}
          >
            <Input placeholder="如：网络审计员" maxLength={64} />
          </Form.Item>
          <Form.Item name="description" label="职责描述">
            <Input.TextArea rows={3} placeholder="描述该角色的业务操作范围" maxLength={255} />
          </Form.Item>
          <Form.Item name="is_active" label="启用状态" valuePropName="checked">
            <Switch disabled={Boolean(editingRole?.is_builtin)} />
          </Form.Item>
          {!editingRole && (
            <Form.Item name="permission_ids" label="初始权限分配">
              <Checkbox.Group style={{ width: '100%' }}>
                <Row gutter={[8, 8]}>
                  {allPerms.map((p) => (
                    <Col span={12} key={p.id}>
                      <Checkbox value={p.id}>
                        {p.name} <Typography.Text type="secondary">({p.code})</Typography.Text>
                      </Checkbox>
                    </Col>
                  ))}
                </Row>
              </Checkbox.Group>
            </Form.Item>
          )}
        </Form>
      </Drawer>

      <Drawer
        title={`分配权限 — ${permRole?.name || ''}`}
        open={Boolean(permRole)}
        onClose={() => setPermRole(null)}
        width={560}
        destroyOnClose
        extra={
          <Space>
            <Button onClick={() => setCheckedPermIds(allPerms.map((p) => p.id))}>全选</Button>
            <Button onClick={() => setCheckedPermIds([])}>清空</Button>
            <Button
              type="primary"
              loading={assignPermMutation.isPending}
              onClick={() => {
                if (!permRole) return;
                assignPermMutation.mutate({ id: permRole.id, permIds: checkedPermIds });
              }}
            >
              保存权限
            </Button>
          </Space>
        }
      >
        <Checkbox.Group
          style={{ width: '100%' }}
          value={checkedPermIds}
          onChange={(vals) => setCheckedPermIds(vals as number[])}
        >
          <Row gutter={[12, 12]}>
            {allPerms.map((p) => (
              <Col span={12} key={p.id}>
                <Card size="small" styles={{ body: { padding: '8px 12px' } }}>
                  <Checkbox value={p.id}>
                    <Space direction="vertical" size={0}>
                      <Typography.Text strong>{p.name}</Typography.Text>
                      <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                        {p.code} · {p.perm_type}
                      </Typography.Text>
                    </Space>
                  </Checkbox>
                </Card>
              </Col>
            ))}
          </Row>
        </Checkbox.Group>
      </Drawer>
    </div>
  );
}
