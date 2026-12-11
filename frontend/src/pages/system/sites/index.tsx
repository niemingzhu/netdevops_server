import { useEffect, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  Button,
  Card,
  Drawer,
  Form,
  Input,
  Popconfirm,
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
  SearchOutlined,
} from '@ant-design/icons';
import dayjs from 'dayjs';
import { sitesApi } from '@/api/system';
import type { SiteCreate, SiteRecord, SiteUpdate } from '@/types/system';

interface FilterValues {
  keyword?: string;
  region?: string;
  is_active?: boolean;
}

export default function SitesPage() {
  const queryClient = useQueryClient();
  const [filterForm] = Form.useForm<FilterValues>();
  const [drawerForm] = Form.useForm<SiteCreate>();

  const [queryParams, setQueryParams] = useState<{
    keyword?: string;
    region?: string;
    is_active?: boolean;
    page: number;
    page_size: number;
  }>({ page: 1, page_size: 20 });

  const [drawerOpen, setDrawerOpen] = useState(false);
  const [editingSite, setEditingSite] = useState<SiteRecord | null>(null);

  const listQuery = useQuery({
    queryKey: ['system', 'sites', queryParams],
    queryFn: () => sitesApi.list(queryParams),
    placeholderData: (prev) => prev,
  });

  const invalidateSites = () => {
    void queryClient.invalidateQueries({ queryKey: ['system', 'sites'] });
    void queryClient.invalidateQueries({ queryKey: ['lookup', 'sites'] });
  };

  const createMutation = useMutation({
    mutationFn: (payload: SiteCreate) => sitesApi.create(payload),
    onSuccess: () => {
      message.success('站点创建成功');
      setDrawerOpen(false);
      invalidateSites();
    },
  });

  const updateMutation = useMutation({
    mutationFn: ({ id, payload }: { id: number; payload: SiteUpdate }) =>
      sitesApi.update(id, payload),
    onSuccess: () => {
      message.success('站点更新成功');
      setDrawerOpen(false);
      setEditingSite(null);
      invalidateSites();
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (id: number) => sitesApi.remove(id),
    onSuccess: () => {
      message.success('站点已删除');
      invalidateSites();
    },
  });

  useEffect(() => {
    if (!drawerOpen) return;
    if (editingSite) {
      drawerForm.setFieldsValue({
        code: editingSite.code,
        name: editingSite.name,
        region: editingSite.region || '',
        address: editingSite.address || '',
        contact_person: editingSite.contact_person || '',
        contact_phone: editingSite.contact_phone || '',
        is_active: editingSite.is_active,
        description: editingSite.description || '',
      });
    } else {
      drawerForm.resetFields();
      drawerForm.setFieldsValue({ is_active: true });
    }
  }, [drawerOpen, editingSite, drawerForm]);

  const handleSearch = (values: FilterValues) => {
    setQueryParams({
      keyword: values.keyword?.trim() || undefined,
      region: values.region?.trim() || undefined,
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
    if (editingSite) {
      updateMutation.mutate({
        id: editingSite.id,
        payload: {
          name: values.name.trim(),
          region: values.region?.trim() || null,
          address: values.address?.trim() || null,
          contact_person: values.contact_person?.trim() || null,
          contact_phone: values.contact_phone?.trim() || null,
          is_active: values.is_active,
          description: values.description?.trim() || null,
        },
      });
    } else {
      createMutation.mutate({
        code: values.code.trim(),
        name: values.name.trim(),
        region: values.region?.trim() || null,
        address: values.address?.trim() || null,
        contact_person: values.contact_person?.trim() || null,
        contact_phone: values.contact_phone?.trim() || null,
        is_active: values.is_active ?? true,
        description: values.description?.trim() || null,
      });
    }
  };

  const columns: ColumnsType<SiteRecord> = [
    {
      title: '站点编码',
      dataIndex: 'code',
      width: 140,
      render: (val: string) => <Typography.Text code>{val}</Typography.Text>,
    },
    {
      title: '站点名称',
      dataIndex: 'name',
      width: 185,
      render: (val: string) => <Typography.Text strong>{val}</Typography.Text>,
    },
    { title: '所属区域', dataIndex: 'region', width: 120, render: (v) => v || '-' },
    { title: '详细地址', dataIndex: 'address', ellipsis: true, render: (v) => v || '-' },
    { title: '联系人', dataIndex: 'contact_person', width: 105, render: (v) => v || '-' },
    { title: '联系电话', dataIndex: 'contact_phone', width: 130, render: (v) => v || '-' },
    {
      title: '状态',
      dataIndex: 'is_active',
      width: 85,
      render: (active: boolean) => (
        <Tag color={active ? 'green' : 'default'}>{active ? '启用' : '停用'}</Tag>
      ),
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
              setEditingSite(record);
              setDrawerOpen(true);
            }}
          >
            编辑
          </Button>
          <Popconfirm
            title={`确认删除站点「${record.name}」？`}
            description="若站点下仍有活跃设备，系统将自动拦截删除。"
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

  return (
    <div className="netops-page-container">
      <Card size="small" className="netops-filter-card">
        <Form<FilterValues> form={filterForm} onFinish={handleSearch} layout="inline">
          <Form.Item name="keyword" label="关键字">
            <Input placeholder="编码 / 名称 / 地址" allowClear style={{ width: 200 }} />
          </Form.Item>
          <Form.Item name="region" label="所属区域">
            <Input placeholder="如：华南区" allowClear style={{ width: 140 }} />
          </Form.Item>
          <Form.Item name="is_active" label="状态">
            <Select
              placeholder="全部"
              allowClear
              style={{ width: 110 }}
              options={[
                { label: '启用', value: true },
                { label: '停用', value: false },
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
            <span>物理站点管理</span>
            <Tag color="blue">共 {listQuery.data?.total ?? 0} 个站点</Tag>
          </Space>
        }
        extra={
          <Space>
            <Button
              type="primary"
              icon={<PlusOutlined />}
              onClick={() => {
                setEditingSite(null);
                setDrawerOpen(true);
              }}
            >
              新增站点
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
        <Table<SiteRecord>
          rowKey="id"
          loading={listQuery.isLoading || listQuery.isFetching}
          columns={columns}
          dataSource={listQuery.data?.items || []}
          scroll={{ x: 1150 }}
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
        title={editingSite ? `编辑站点 — ${editingSite.name}` : '新增物理站点'}
        open={drawerOpen}
        onClose={() => {
          setDrawerOpen(false);
          setEditingSite(null);
        }}
        width={520}
        destroyOnClose
        extra={
          <Space>
            <Button
              onClick={() => {
                setDrawerOpen(false);
                setEditingSite(null);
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
        <Form<SiteCreate> form={drawerForm} layout="vertical">
          <Form.Item
            name="code"
            label="站点编码"
            rules={[{ required: true, message: '请输入站点编码' }]}
          >
            <Input placeholder="如：GZ-HQ-DC1" disabled={Boolean(editingSite)} maxLength={64} />
          </Form.Item>
          <Form.Item
            name="name"
            label="站点名称"
            rules={[{ required: true, message: '请输入站点名称' }]}
          >
            <Input placeholder="如：广州总部数据中心" maxLength={64} />
          </Form.Item>
          <Form.Item name="region" label="所属区域">
            <Input placeholder="如：华南区" maxLength={64} />
          </Form.Item>
          <Form.Item name="address" label="详细地址">
            <Input placeholder="机房或园区物理地址" maxLength={255} />
          </Form.Item>
          <Form.Item name="contact_person" label="站点联系人">
            <Input placeholder="值班或机房负责人" maxLength={64} />
          </Form.Item>
          <Form.Item name="contact_phone" label="联系电话">
            <Input placeholder="座机或手机号" maxLength={32} />
          </Form.Item>
          <Form.Item name="description" label="备注说明">
            <Input.TextArea rows={2} />
          </Form.Item>
          <Form.Item name="is_active" label="启用状态" valuePropName="checked">
            <Switch />
          </Form.Item>
        </Form>
      </Drawer>
    </div>
  );
}
