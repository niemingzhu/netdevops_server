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
import { departmentsApi } from '@/api/system';
import type { DepartmentCreate, DepartmentRecord, DepartmentUpdate } from '@/types/system';

interface FilterValues {
  keyword?: string;
  is_active?: boolean;
}

export default function DepartmentsPage() {
  const queryClient = useQueryClient();
  const [filterForm] = Form.useForm<FilterValues>();
  const [drawerForm] = Form.useForm<DepartmentCreate>();

  const [queryParams, setQueryParams] = useState<{
    keyword?: string;
    is_active?: boolean;
    page: number;
    page_size: number;
  }>({ page: 1, page_size: 50 });

  const [drawerOpen, setDrawerOpen] = useState(false);
  const [editingDept, setEditingDept] = useState<DepartmentRecord | null>(null);

  const listQuery = useQuery({
    queryKey: ['system', 'departments', queryParams],
    queryFn: () => departmentsApi.list(queryParams),
    placeholderData: (prev) => prev,
  });

  const invalidateDepts = () => {
    void queryClient.invalidateQueries({ queryKey: ['system', 'departments'] });
    void queryClient.invalidateQueries({ queryKey: ['lookup', 'departments'] });
  };

  const createMutation = useMutation({
    mutationFn: (payload: DepartmentCreate) => departmentsApi.create(payload),
    onSuccess: () => {
      message.success('部门创建成功');
      setDrawerOpen(false);
      invalidateDepts();
    },
  });

  const updateMutation = useMutation({
    mutationFn: ({ id, payload }: { id: number; payload: DepartmentUpdate }) =>
      departmentsApi.update(id, payload),
    onSuccess: () => {
      message.success('部门更新成功');
      setDrawerOpen(false);
      setEditingDept(null);
      invalidateDepts();
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (id: number) => departmentsApi.remove(id),
    onSuccess: () => {
      message.success('部门已删除');
      invalidateDepts();
    },
  });

  useEffect(() => {
    if (!drawerOpen) return;
    if (editingDept) {
      drawerForm.setFieldsValue({
        parent_id: editingDept.parent_id,
        code: editingDept.code,
        name: editingDept.name,
        leader: editingDept.leader || '',
        sort_order: editingDept.sort_order,
        is_active: editingDept.is_active,
      });
    } else {
      drawerForm.resetFields();
      drawerForm.setFieldsValue({ sort_order: 10, is_active: true });
    }
  }, [drawerOpen, editingDept, drawerForm]);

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
      page_size: pagination.pageSize || 50,
    }));
  };

  const handleSubmit = async () => {
    const values = await drawerForm.validateFields();
    if (editingDept) {
      updateMutation.mutate({
        id: editingDept.id,
        payload: {
          parent_id: values.parent_id ?? null,
          name: values.name.trim(),
          leader: values.leader?.trim() || null,
          sort_order: values.sort_order,
          is_active: values.is_active,
        },
      });
    } else {
      createMutation.mutate({
        parent_id: values.parent_id ?? null,
        code: values.code.trim(),
        name: values.name.trim(),
        leader: values.leader?.trim() || null,
        sort_order: values.sort_order ?? 0,
        is_active: values.is_active ?? true,
      });
    }
  };

  const allDepts = listQuery.data?.items || [];
  const deptNameMap = Object.fromEntries(allDepts.map((d) => [d.id, d.name]));

  const columns: ColumnsType<DepartmentRecord> = [
    {
      title: '部门编码',
      dataIndex: 'code',
      width: 150,
      render: (val: string) => <Typography.Text code>{val}</Typography.Text>,
    },
    {
      title: '部门名称',
      dataIndex: 'name',
      width: 200,
      render: (val: string) => <Typography.Text strong>{val}</Typography.Text>,
    },
    {
      title: '上级部门',
      dataIndex: 'parent_id',
      width: 170,
      render: (pid: number | null) => (pid ? deptNameMap[pid] || `#${pid}` : '顶级部门'),
    },
    { title: '负责人', dataIndex: 'leader', width: 120, render: (v) => v || '-' },
    { title: '排序', dataIndex: 'sort_order', width: 80 },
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
              setEditingDept(record);
              setDrawerOpen(true);
            }}
          >
            编辑
          </Button>
          <Popconfirm
            title={`确认删除部门「${record.name}」？`}
            description="若存在子部门或关联设备，系统将自动拦截删除。"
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
            <Input placeholder="部门编码 / 名称" allowClear style={{ width: 200 }} />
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
            <span>部门组织管理</span>
            <Tag color="blue">共 {listQuery.data?.total ?? 0} 个部门</Tag>
          </Space>
        }
        extra={
          <Space>
            <Button
              type="primary"
              icon={<PlusOutlined />}
              onClick={() => {
                setEditingDept(null);
                setDrawerOpen(true);
              }}
            >
              新增部门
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
        <Table<DepartmentRecord>
          rowKey="id"
          loading={listQuery.isLoading || listQuery.isFetching}
          columns={columns}
          dataSource={allDepts}
          scroll={{ x: 1050 }}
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
        title={editingDept ? `编辑部门 — ${editingDept.name}` : '新增部门'}
        open={drawerOpen}
        onClose={() => {
          setDrawerOpen(false);
          setEditingDept(null);
        }}
        width={480}
        destroyOnClose
        extra={
          <Space>
            <Button
              onClick={() => {
                setDrawerOpen(false);
                setEditingDept(null);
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
        <Form<DepartmentCreate> form={drawerForm} layout="vertical">
          <Form.Item name="parent_id" label="上级部门">
            <Select
              placeholder="留空为顶级部门"
              allowClear
              showSearch
              optionFilterProp="label"
              options={allDepts
                .filter((d) => !editingDept || d.id !== editingDept.id)
                .map((d) => ({ label: `${d.name} (${d.code})`, value: d.id }))}
            />
          </Form.Item>
          <Form.Item
            name="code"
            label="部门编码"
            rules={[{ required: true, message: '请输入部门编码' }]}
          >
            <Input placeholder="如：NETOPS" disabled={Boolean(editingDept)} maxLength={64} />
          </Form.Item>
          <Form.Item
            name="name"
            label="部门名称"
            rules={[{ required: true, message: '请输入部门名称' }]}
          >
            <Input placeholder="如：网络运维部" maxLength={64} />
          </Form.Item>
          <Form.Item name="leader" label="部门负责人">
            <Input placeholder="负责人姓名" maxLength={64} />
          </Form.Item>
          <Form.Item name="sort_order" label="排序序号">
            <InputNumber min={0} style={{ width: '100%' }} />
          </Form.Item>
          <Form.Item name="is_active" label="启用状态" valuePropName="checked">
            <Switch />
          </Form.Item>
        </Form>
      </Drawer>
    </div>
  );
}
