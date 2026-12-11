import { useEffect, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  Alert,
  Button,
  Card,
  Col,
  Drawer,
  Form,
  Input,
  Popconfirm,
  Row,
  Select,
  Space,
  Table,
  Tag,
  Typography,
  message,
} from 'antd';
import type { ColumnsType, TablePaginationConfig } from 'antd/es/table';
import {
  CheckCircleOutlined,
  DeleteOutlined,
  EditOutlined,
  KeyOutlined,
  LockOutlined,
  PlusOutlined,
  ReloadOutlined,
  SearchOutlined,
} from '@ant-design/icons';
import dayjs from 'dayjs';
import { credentialsApi } from '@/api/credentials';
import type {
  CredentialAuthType,
  CredentialListParams,
  DeviceCredential,
  DeviceCredentialCreate,
  DeviceCredentialUpdate,
} from '@/types/credential';

const AUTH_TYPE_OPTIONS: Array<{ label: string; value: CredentialAuthType; color: string }> = [
  { label: 'SSH 密码认证', value: 'ssh_password', color: 'blue' },
  { label: 'SSH 密钥认证', value: 'ssh_key', color: 'cyan' },
  { label: 'SNMP v2c', value: 'snmp_v2c', color: 'purple' },
  { label: 'SNMP v3', value: 'snmp_v3', color: 'geekblue' },
  { label: 'NETCONF', value: 'netconf', color: 'green' },
];

const AUTH_TYPE_MAP = Object.fromEntries(
  AUTH_TYPE_OPTIONS.map((item) => [item.value, item]),
) as Record<CredentialAuthType, { label: string; value: CredentialAuthType; color: string }>;

interface FilterValues {
  keyword?: string;
  auth_type?: string;
}

export default function CredentialsPage() {
  const queryClient = useQueryClient();
  const [filterForm] = Form.useForm<FilterValues>();
  const [drawerForm] = Form.useForm<DeviceCredentialCreate>();

  const [queryParams, setQueryParams] = useState<CredentialListParams>({
    page: 1,
    page_size: 20,
  });
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [editingCred, setEditingCred] = useState<DeviceCredential | null>(null);

  const authTypeWatch = Form.useWatch('auth_type', drawerForm);

  const listQuery = useQuery({
    queryKey: ['credentials', queryParams],
    queryFn: () => credentialsApi.list(queryParams),
    placeholderData: (prev) => prev,
  });

  const invalidateAll = () => {
    void queryClient.invalidateQueries({ queryKey: ['credentials'] });
    void queryClient.invalidateQueries({ queryKey: ['lookup', 'credentials'] });
  };

  const createMutation = useMutation({
    mutationFn: (payload: DeviceCredentialCreate) => credentialsApi.create(payload),
    onSuccess: () => {
      message.success('加密凭据模板创建成功');
      setDrawerOpen(false);
      setEditingCred(null);
      invalidateAll();
    },
  });

  const updateMutation = useMutation({
    mutationFn: ({ id, payload }: { id: number; payload: DeviceCredentialUpdate }) =>
      credentialsApi.update(id, payload),
    onSuccess: () => {
      message.success('加密凭据模板更新成功');
      setDrawerOpen(false);
      setEditingCred(null);
      invalidateAll();
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (id: number) => credentialsApi.remove(id),
    onSuccess: () => {
      message.success('凭据模板已删除');
      invalidateAll();
    },
  });

  useEffect(() => {
    if (!drawerOpen) return;
    if (editingCred) {
      drawerForm.resetFields();
      drawerForm.setFieldsValue({
        name: editingCred.name,
        auth_type: editingCred.auth_type,
        username: editingCred.username || '',
        description: editingCred.description || '',
      });
    } else {
      drawerForm.resetFields();
      drawerForm.setFieldsValue({
        auth_type: 'ssh_password',
      });
    }
  }, [drawerOpen, editingCred, drawerForm]);

  const handleSearch = (values: FilterValues) => {
    setQueryParams({
      keyword: values.keyword?.trim() || undefined,
      auth_type: values.auth_type || undefined,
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
    if (editingCred) {
      const payload: DeviceCredentialUpdate = {
        name: values.name.trim(),
        auth_type: values.auth_type,
        username: values.username?.trim() || null,
        description: values.description?.trim() || null,
      };
      // 敏感字段仅在用户输入新值时提交覆盖，留空则后端保留原密文
      if (values.password?.trim()) payload.password = values.password.trim();
      if (values.enable_secret?.trim()) payload.enable_secret = values.enable_secret.trim();
      if (values.ssh_private_key?.trim()) payload.ssh_private_key = values.ssh_private_key.trim();
      if (values.snmp_community?.trim()) payload.snmp_community = values.snmp_community.trim();
      if (values.snmp_v3_auth?.trim()) payload.snmp_v3_auth = values.snmp_v3_auth.trim();

      updateMutation.mutate({ id: editingCred.id, payload });
    } else {
      createMutation.mutate({
        name: values.name.trim(),
        auth_type: values.auth_type,
        username: values.username?.trim() || null,
        password: values.password?.trim() || null,
        enable_secret: values.enable_secret?.trim() || null,
        ssh_private_key: values.ssh_private_key?.trim() || null,
        snmp_community: values.snmp_community?.trim() || null,
        snmp_v3_auth: values.snmp_v3_auth?.trim() || null,
        description: values.description?.trim() || null,
      });
    }
  };

  const columns: ColumnsType<DeviceCredential> = [
    {
      title: '凭据模板名称',
      dataIndex: 'name',
      width: 220,
      render: (val: string) => (
        <Space>
          <KeyOutlined style={{ color: '#1677ff' }} />
          <Typography.Text strong>{val}</Typography.Text>
        </Space>
      ),
    },
    {
      title: '认证方式',
      dataIndex: 'auth_type',
      width: 130,
      render: (val: CredentialAuthType) => {
        const meta = AUTH_TYPE_MAP[val];
        return <Tag color={meta?.color || 'default'}>{meta?.label || val}</Tag>;
      },
    },
    {
      title: '登录用户名',
      dataIndex: 'username',
      width: 140,
      render: (val: string | null) => (val ? <Typography.Text code>{val}</Typography.Text> : '-'),
    },
    {
      title: '已加密配置项（脱敏状态）',
      key: 'secrets',
      width: 310,
      render: (_, record) => {
        const badges: Array<{ label: string; ok: boolean }> = [
          { label: '登录密码', ok: record.has_password },
          { label: 'Enable 密码', ok: record.has_enable_secret },
          { label: 'SSH 私钥', ok: record.has_ssh_private_key },
          { label: 'SNMP 团体字', ok: record.has_snmp_community },
          { label: 'SNMPv3 密钥', ok: record.has_snmp_v3_auth },
        ].filter((b) => b.ok);

        if (badges.length === 0) {
          return <Typography.Text type="secondary">未配置密钥</Typography.Text>;
        }
        return (
          <Space size={[4, 4]} wrap>
            {badges.map((b) => (
              <Tag key={b.label} color="success" icon={<CheckCircleOutlined />}>
                {b.label}
              </Tag>
            ))}
          </Space>
        );
      },
    },
    {
      title: '密钥版本',
      dataIndex: 'key_version',
      width: 95,
      render: (val: string) => <Tag>{val}</Tag>,
    },
    {
      title: '适用范围说明',
      dataIndex: 'description',
      ellipsis: true,
      render: (val: string | null) => val || '-',
    },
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
      width: 135,
      render: (_, record) => (
        <Space size={4}>
          <Button
            type="link"
            size="small"
            icon={<EditOutlined />}
            onClick={() => {
              setEditingCred(record);
              setDrawerOpen(true);
            }}
          >
            编辑
          </Button>
          <Popconfirm
            title={`确认删除凭据模板「${record.name}」？`}
            description="若仍有活跃设备绑定此凭据，系统将自动拦截删除。"
            okText="删除"
            okButtonProps={{ danger: true }}
            cancelText="取消"
            onConfirm={() => deleteMutation.mutate(record.id)}
          >
            <Button type="link" size="small" danger icon={<DeleteOutlined />}>
              删除
            </Button>
          </Popconfirm>
        </Space>
      ),
    },
  ];

  const isSshType = authTypeWatch === 'ssh_password' || authTypeWatch === 'ssh_key' || authTypeWatch === 'netconf';
  const isSnmpV2 = authTypeWatch === 'snmp_v2c';
  const isSnmpV3 = authTypeWatch === 'snmp_v3';

  return (
    <div className="netops-page-container">
      <Alert
        type="info"
        showIcon
        icon={<LockOutlined />}
        message="安全隔离与脱敏机制"
        description="所有设备登录密码、Enable 特权密码、SSH 私钥与 SNMP 密钥均通过后端 Fernet (AES-128-CBC + HMAC-SHA256) 认证加密存储。本页面与 API 仅展示配置状态，绝不返回任何明文或密文。"
      />

      <Card size="small" className="netops-filter-card">
        <Form<FilterValues> form={filterForm} onFinish={handleSearch} layout="inline">
          <Form.Item name="keyword" label="关键字">
            <Input placeholder="凭据名称 / 用户名" allowClear style={{ width: 220 }} />
          </Form.Item>
          <Form.Item name="auth_type" label="认证方式">
            <Select
              placeholder="全部方式"
              allowClear
              style={{ width: 170 }}
              options={AUTH_TYPE_OPTIONS.map((o) => ({ label: o.label, value: o.value }))}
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
            <span>加密凭据模板列表</span>
            <Tag color="blue">共 {listQuery.data?.total ?? 0} 套</Tag>
          </Space>
        }
        extra={
          <Space>
            <Button
              type="primary"
              icon={<PlusOutlined />}
              onClick={() => {
                setEditingCred(null);
                setDrawerOpen(true);
              }}
            >
              新增凭据模板
            </Button>
            <Button
              icon={<ReloadOutlined />}
              loading={listQuery.isFetching}
              onClick={() => void listQuery.refetch()}
            >
              刷新
            </Button>
          </Space>
        }
      >
        <Table<DeviceCredential>
          rowKey="id"
          loading={listQuery.isLoading || listQuery.isFetching}
          columns={columns}
          dataSource={listQuery.data?.items || []}
          scroll={{ x: 1180 }}
          onChange={handleTableChange}
          pagination={{
            current: queryParams.page,
            pageSize: queryParams.page_size,
            total: listQuery.data?.total || 0,
            showSizeChanger: true,
            showTotal: (t) => `共 ${t} 条记录`,
          }}
        />
      </Card>

      <Drawer
        title={editingCred ? `编辑加密凭据 — ${editingCred.name}` : '新增设备加密凭据模板'}
        open={drawerOpen}
        onClose={() => {
          setDrawerOpen(false);
          setEditingCred(null);
        }}
        width={580}
        destroyOnClose
        extra={
          <Space>
            <Button
              onClick={() => {
                setDrawerOpen(false);
                setEditingCred(null);
              }}
            >
              取消
            </Button>
            <Button
              type="primary"
              loading={createMutation.isPending || updateMutation.isPending}
              onClick={() => void handleSubmit()}
            >
              {editingCred ? '保存修改' : '加密保存'}
            </Button>
          </Space>
        }
      >
        {editingCred && (
          <Alert
            type="warning"
            showIcon
            style={{ marginBottom: 16 }}
            message="编辑模式说明：密码与密钥输入框留空将保留原加密值不变；仅在需要轮换密钥时输入新值。"
          />
        )}

        <Form<DeviceCredentialCreate> form={drawerForm} layout="vertical">
          <Row gutter={16}>
            <Col span={14}>
              <Form.Item
                name="name"
                label="凭据模板名称"
                rules={[{ required: true, message: '请输入凭据模板名称' }]}
              >
                <Input placeholder="如：广州总部核心区-SSH通用凭据" maxLength={100} />
              </Form.Item>
            </Col>
            <Col span={10}>
              <Form.Item
                name="auth_type"
                label="认证方式"
                rules={[{ required: true, message: '请选择认证方式' }]}
              >
                <Select
                  options={AUTH_TYPE_OPTIONS.map((o) => ({ label: o.label, value: o.value }))}
                />
              </Form.Item>
            </Col>
          </Row>

          {!isSnmpV2 && (
            <Form.Item name="username" label="登录用户名 / SNMPv3 用户名">
              <Input placeholder="如：netops_admin" maxLength={64} autoComplete="off" />
            </Form.Item>
          )}

          {isSshType && (
            <>
              <Form.Item
                name="password"
                label={
                  editingCred?.has_password
                    ? '登录密码（已配置，留空保持不变）'
                    : '登录密码'
                }
              >
                <Input.Password
                  placeholder={editingCred?.has_password ? '******（输入新密码以覆盖）' : '请输入登录密码'}
                  autoComplete="new-password"
                />
              </Form.Item>

              <Form.Item
                name="enable_secret"
                label={
                  editingCred?.has_enable_secret
                    ? 'Enable / 特权密码（已配置，留空保持不变）'
                    : 'Enable / 特权密码（可选）'
                }
              >
                <Input.Password
                  placeholder={
                    editingCred?.has_enable_secret ? '******（输入新值以覆盖）' : '思科/锐捷等设备提权密码'
                  }
                  autoComplete="new-password"
                />
              </Form.Item>
            </>
          )}

          {authTypeWatch === 'ssh_key' && (
            <Form.Item
              name="ssh_private_key"
              label={
                editingCred?.has_ssh_private_key
                  ? 'SSH 私钥内容（已配置，留空保持不变）'
                  : 'SSH 私钥内容 (PEM)'
              }
            >
              <Input.TextArea
                rows={4}
                placeholder="-----BEGIN OPENSSH PRIVATE KEY-----"
              />
            </Form.Item>
          )}

          {isSnmpV2 && (
            <Form.Item
              name="snmp_community"
              label={
                editingCred?.has_snmp_community
                  ? 'SNMP Community 团体字（已配置，留空保持不变）'
                  : 'SNMP Community 团体字'
              }
            >
              <Input.Password
                placeholder={
                  editingCred?.has_snmp_community ? '******（输入新值以覆盖）' : '请输入只读或读写团体字'
                }
                autoComplete="new-password"
              />
            </Form.Item>
          )}

          {isSnmpV3 && (
            <Form.Item
              name="snmp_v3_auth"
              label={
                editingCred?.has_snmp_v3_auth
                  ? 'SNMPv3 认证/加密参数 JSON（已配置，留空保持不变）'
                  : 'SNMPv3 认证/加密参数 (JSON)'
              }
            >
              <Input.TextArea
                rows={4}
                placeholder='{"auth_proto": "SHA256", "auth_key": "...", "priv_proto": "AES128", "priv_key": "..."}'
              />
            </Form.Item>
          )}

          <Form.Item name="description" label="适用范围与备注">
            <Input.TextArea rows={2} placeholder="说明该凭据模板适用于哪些园区、厂商或网络分区" maxLength={255} />
          </Form.Item>
        </Form>
      </Drawer>
    </div>
  );
}
