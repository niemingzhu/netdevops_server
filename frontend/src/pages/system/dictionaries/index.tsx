import { useEffect, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  Button,
  Card,
  Drawer,
  Form,
  Input,
  InputNumber,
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
import { dictionariesApi } from '@/api/system';
import type { DictionaryCreate, DictionaryRecord, DictionaryUpdate } from '@/types/system';

const DICT_TYPE_PRESETS = [
  { label: '设备厂商 (vendor)', value: 'vendor' },
  { label: '设备类型 (device_type)', value: 'device_type' },
  { label: '设备角色 (device_role)', value: 'device_role' },
  { label: '资产状态 (asset_status)', value: 'asset_status' },
  { label: '在线状态 (online_status)', value: 'online_status' },
  { label: '管理协议 (mgmt_protocol)', value: 'mgmt_protocol' },
];

const TAG_COLOR_OPTIONS = [
  'blue',
  'green',
  'red',
  'orange',
  'volcano',
  'gold',
  'cyan',
  'purple',
  'geekblue',
  'default',
].map((c) => ({ label: c, value: c }));

interface FilterValues {
  dict_type?: string;
  keyword?: string;
  is_active?: boolean;
}

interface DictFormValues {
  dict_type: string;
  dict_code: string;
  dict_label: string;
  tag_color?: string;
  extra_meta_text?: string;
  sort_order: number;
  is_default: boolean;
  is_active: boolean;
  description?: string;
}

export default function DictionariesPage() {
  const queryClient = useQueryClient();
  const [filterForm] = Form.useForm<FilterValues>();
  const [drawerForm] = Form.useForm<DictFormValues>();

  const [queryParams, setQueryParams] = useState<{
    dict_type?: string;
    keyword?: string;
    is_active?: boolean;
    page: number;
    page_size: number;
  }>({ page: 1, page_size: 50 });

  const [drawerOpen, setDrawerOpen] = useState(false);
  const [editingItem, setEditingItem] = useState<DictionaryRecord | null>(null);

  const listQuery = useQuery({
    queryKey: ['system', 'dictionaries', queryParams],
    queryFn: () => dictionariesApi.list(queryParams),
    placeholderData: (prev) => prev,
  });

  const invalidateDicts = () => {
    void queryClient.invalidateQueries({ queryKey: ['system', 'dictionaries'] });
    void queryClient.invalidateQueries({ queryKey: ['dict'] });
  };

  const createMutation = useMutation({
    mutationFn: (payload: DictionaryCreate) => dictionariesApi.create(payload),
    onSuccess: () => {
      message.success('字典项创建成功');
      setDrawerOpen(false);
      invalidateDicts();
    },
  });

  const updateMutation = useMutation({
    mutationFn: ({ id, payload }: { id: number; payload: DictionaryUpdate }) =>
      dictionariesApi.update(id, payload),
    onSuccess: () => {
      message.success('字典项更新成功');
      setDrawerOpen(false);
      setEditingItem(null);
      invalidateDicts();
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (id: number) => dictionariesApi.remove(id),
    onSuccess: () => {
      message.success('字典项已删除');
      invalidateDicts();
    },
  });

  useEffect(() => {
    if (!drawerOpen) return;
    if (editingItem) {
      drawerForm.setFieldsValue({
        dict_type: editingItem.dict_type,
        dict_code: editingItem.dict_code,
        dict_label: editingItem.dict_label,
        tag_color: editingItem.tag_color || undefined,
        extra_meta_text: editingItem.extra_meta
          ? JSON.stringify(editingItem.extra_meta, null, 2)
          : '',
        sort_order: editingItem.sort_order,
        is_default: editingItem.is_default,
        is_active: editingItem.is_active,
        description: editingItem.description || '',
      });
    } else {
      drawerForm.resetFields();
      drawerForm.setFieldsValue({
        dict_type: queryParams.dict_type || 'vendor',
        sort_order: 10,
        is_default: false,
        is_active: true,
      });
    }
  }, [drawerOpen, editingItem, drawerForm, queryParams.dict_type]);

  const handleSearch = (values: FilterValues) => {
    setQueryParams({
      dict_type: values.dict_type || undefined,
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
      page_size: pagination.pageSize || 50,
    }));
  };

  const handleSubmit = async () => {
    const values = await drawerForm.validateFields();
    let parsedMeta: Record<string, unknown> | null = null;
    if (values.extra_meta_text?.trim()) {
      try {
        parsedMeta = JSON.parse(values.extra_meta_text.trim()) as Record<string, unknown>;
      } catch {
        message.error('扩展属性 JSON 格式无效，请检查语法');
        return;
      }
    }

    if (editingItem) {
      updateMutation.mutate({
        id: editingItem.id,
        payload: {
          dict_label: values.dict_label.trim(),
          tag_color: values.tag_color || null,
          extra_meta: parsedMeta,
          sort_order: values.sort_order,
          is_default: values.is_default,
          is_active: values.is_active,
          description: values.description?.trim() || null,
        },
      });
    } else {
      createMutation.mutate({
        dict_type: values.dict_type.trim(),
        dict_code: values.dict_code.trim(),
        dict_label: values.dict_label.trim(),
        tag_color: values.tag_color || null,
        extra_meta: parsedMeta,
        sort_order: values.sort_order,
        is_default: values.is_default,
        is_active: values.is_active,
        description: values.description?.trim() || null,
      });
    }
  };

  const columns: ColumnsType<DictionaryRecord> = [
    {
      title: '字典类型',
      dataIndex: 'dict_type',
      width: 145,
      render: (val: string) => <Typography.Text code>{val}</Typography.Text>,
    },
    {
      title: '字典编码',
      dataIndex: 'dict_code',
      width: 145,
      render: (val: string) => <Typography.Text strong>{val}</Typography.Text>,
    },
    {
      title: '展示标签',
      dataIndex: 'dict_label',
      width: 165,
      render: (val: string, record) => <Tag color={record.tag_color || 'default'}>{val}</Tag>,
    },
    {
      title: '扩展属性',
      dataIndex: 'extra_meta',
      width: 220,
      ellipsis: true,
      render: (meta: Record<string, unknown> | null) =>
        meta ? <Typography.Text code>{JSON.stringify(meta)}</Typography.Text> : '-',
    },
    { title: '排序', dataIndex: 'sort_order', width: 75 },
    {
      title: '状态',
      dataIndex: 'is_active',
      width: 85,
      render: (active: boolean) => (
        <Tag color={active ? 'green' : 'default'}>{active ? '启用' : '停用'}</Tag>
      ),
    },
    { title: '说明', dataIndex: 'description', ellipsis: true, render: (v) => v || '-' },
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
              setEditingItem(record);
              setDrawerOpen(true);
            }}
          >
            编辑
          </Button>
          <Popconfirm
            title={`确认删除字典项「${record.dict_label}」？`}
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
          <Form.Item name="dict_type" label="字典类型">
            <Select
              placeholder="全部类型"
              allowClear
              style={{ width: 200 }}
              options={DICT_TYPE_PRESETS}
            />
          </Form.Item>
          <Form.Item name="keyword" label="关键字">
            <Input placeholder="编码 / 标签名称" allowClear style={{ width: 180 }} />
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
            <span>数据字典管理</span>
            <Tag color="blue">共 {listQuery.data?.total ?? 0} 项</Tag>
          </Space>
        }
        extra={
          <Space>
            <Button
              type="primary"
              icon={<PlusOutlined />}
              onClick={() => {
                setEditingItem(null);
                setDrawerOpen(true);
              }}
            >
              新增字典项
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
        <Table<DictionaryRecord>
          rowKey="id"
          loading={listQuery.isLoading || listQuery.isFetching}
          columns={columns}
          dataSource={listQuery.data?.items || []}
          scroll={{ x: 1200 }}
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
        title={editingItem ? `编辑字典项 — ${editingItem.dict_code}` : '新增字典项'}
        open={drawerOpen}
        onClose={() => {
          setDrawerOpen(false);
          setEditingItem(null);
        }}
        width={520}
        destroyOnClose
        extra={
          <Space>
            <Button
              onClick={() => {
                setDrawerOpen(false);
                setEditingItem(null);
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
        <Form<DictFormValues> form={drawerForm} layout="vertical">
          <Form.Item
            name="dict_type"
            label="字典类型"
            rules={[{ required: true, message: '请选择或输入字典类型' }]}
          >
            <Select
              disabled={Boolean(editingItem)}
              options={DICT_TYPE_PRESETS}
              showSearch
            />
          </Form.Item>
          <Form.Item
            name="dict_code"
            label="字典编码"
            rules={[{ required: true, message: '请输入字典编码' }]}
          >
            <Input placeholder="如：Huawei / switch / in_use" disabled={Boolean(editingItem)} />
          </Form.Item>
          <Form.Item
            name="dict_label"
            label="显示名称"
            rules={[{ required: true, message: '请输入显示名称' }]}
          >
            <Input placeholder="如：华为 Huawei" maxLength={100} />
          </Form.Item>
          <Form.Item name="tag_color" label="标签颜色">
            <Select placeholder="选择 AntD Tag 颜色" allowClear options={TAG_COLOR_OPTIONS} />
          </Form.Item>
          <Form.Item name="sort_order" label="排序序号">
            <InputNumber min={0} style={{ width: '100%' }} />
          </Form.Item>
          <Form.Item name="extra_meta_text" label="扩展属性 (JSON，可选)">
            <Input.TextArea
              rows={3}
              placeholder='如：{"default_platform": "huawei"} 或 {"default_port": 22}'
            />
          </Form.Item>
          <Form.Item name="description" label="备注说明">
            <Input.TextArea rows={2} maxLength={255} />
          </Form.Item>
          <Space size={32}>
            <Form.Item name="is_active" label="启用状态" valuePropName="checked">
              <Switch />
            </Form.Item>
            <Form.Item name="is_default" label="默认项" valuePropName="checked">
              <Switch />
            </Form.Item>
          </Space>
        </Form>
      </Drawer>
    </div>
  );
}
