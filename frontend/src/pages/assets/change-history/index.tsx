import { useMemo, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import {
  Button,
  Card,
  Col,
  DatePicker,
  Descriptions,
  Drawer,
  Empty,
  Form,
  Input,
  InputNumber,
  Row,
  Select,
  Space,
  Table,
  Tabs,
  Tag,
  Typography,
} from 'antd';
import type { ColumnsType, TablePaginationConfig } from 'antd/es/table';
import { DiffOutlined, ReloadOutlined, SearchOutlined } from '@ant-design/icons';
import dayjs, { type Dayjs } from 'dayjs';
import { logsApi, type AssetChangeLogParams } from '@/api/logs';
import type { AssetChangeLog } from '@/types/dashboard';

const { RangePicker } = DatePicker;

const CHANGE_TYPE_OPTIONS = [
  { label: '新增入库 (CREATE)', value: 'CREATE', color: 'green' },
  { label: '信息变更 (UPDATE)', value: 'UPDATE', color: 'blue' },
  { label: '状态变更 (STATUS)', value: 'STATUS', color: 'orange' },
  { label: '批量导入 (IMPORT)', value: 'IMPORT', color: 'purple' },
  { label: '报废删除 (DELETE)', value: 'DELETE', color: 'red' },
];

const CHANGE_TYPE_META = Object.fromEntries(
  CHANGE_TYPE_OPTIONS.map((item) => [item.value, item]),
);

const FIELD_LABEL_MAP: Record<string, string> = {
  hostname: '设备名称',
  management_ip: '管理 IP',
  vendor: '设备厂商',
  model: '设备型号',
  device_type: '设备类型',
  device_role: '设备角色',
  site_id: '站点 ID',
  site: '所属站点',
  region: '所属区域',
  building: '所属建筑',
  room: '所属机房',
  rack: '所属机柜',
  rack_position: '机柜 U 位',
  serial_number: '设备序列号',
  software_version: '软件版本',
  hardware_version: '硬件版本',
  management_protocol: '管理协议',
  management_port: '管理端口',
  automation_platform: '自动化驱动',
  credential_id: '绑定凭据 ID',
  status: '资产状态',
  online_status: '在线状态',
  purchase_date: '采购日期',
  warranty_expiry_date: '保修到期日期',
  responsible_person: '责任人',
  department_id: '部门 ID',
  department: '所属部门',
  description: '设备描述',
  extra_data: '扩展属性',
  is_deleted: '软删除标记',
};

interface FilterValues {
  hostname?: string;
  device_id?: number;
  change_type?: string;
  operator_name?: string;
  time_range?: [Dayjs, Dayjs];
}

interface DiffRow {
  field: string;
  label: string;
  beforeVal: string;
  afterVal: string;
  changed: boolean;
}

function formatDiffValue(val: unknown): string {
  if (val === undefined || val === null || val === '') return '（空）';
  if (typeof val === 'boolean') return val ? 'true' : 'false';
  if (typeof val === 'object') return JSON.stringify(val);
  return String(val);
}

export default function AssetChangeHistoryPage() {
  const [filterForm] = Form.useForm<FilterValues>();
  const [queryParams, setQueryParams] = useState<AssetChangeLogParams>({
    page: 1,
    page_size: 20,
  });
  const [selectedLog, setSelectedLog] = useState<AssetChangeLog | null>(null);

  const logsQuery = useQuery({
    queryKey: ['logs', 'asset-changes', queryParams],
    queryFn: () => logsApi.listAssetChanges(queryParams),
    placeholderData: (prev) => prev,
  });

  const handleSearch = (values: FilterValues) => {
    setQueryParams({
      hostname: values.hostname?.trim() || undefined,
      device_id: values.device_id ?? undefined,
      change_type: values.change_type || undefined,
      operator_name: values.operator_name?.trim() || undefined,
      start_time: values.time_range?.[0]?.startOf('day').toISOString(),
      end_time: values.time_range?.[1]?.endOf('day').toISOString(),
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

  const diffRows = useMemo<DiffRow[]>(() => {
    if (!selectedLog) return [];
    const before = selectedLog.before_data || {};
    const after = selectedLog.after_data || {};
    const keys =
      selectedLog.changed_fields && selectedLog.changed_fields.length > 0
        ? selectedLog.changed_fields
        : Array.from(new Set([...Object.keys(before), ...Object.keys(after)]));

    return keys.map((field) => {
      const beforeStr = formatDiffValue(before[field]);
      const afterStr = formatDiffValue(after[field]);
      return {
        field,
        label: FIELD_LABEL_MAP[field] || field,
        beforeVal: beforeStr,
        afterVal: afterStr,
        changed: beforeStr !== afterStr,
      };
    });
  }, [selectedLog]);

  const columns: ColumnsType<AssetChangeLog> = [
    {
      title: '变更时间',
      dataIndex: 'created_at',
      width: 170,
      render: (val: string) => dayjs(val).format('YYYY-MM-DD HH:mm:ss'),
    },
    {
      title: '设备 ID',
      dataIndex: 'device_id',
      width: 85,
    },
    {
      title: '设备名称',
      dataIndex: 'device_hostname',
      width: 180,
      ellipsis: true,
      render: (val: string) => <Typography.Text strong>{val}</Typography.Text>,
    },
    {
      title: '管理 IP',
      dataIndex: 'device_ip',
      width: 140,
      render: (val: string) => <Typography.Text code>{val}</Typography.Text>,
    },
    {
      title: '变更类型',
      dataIndex: 'change_type',
      width: 135,
      render: (val: string) => {
        const meta = CHANGE_TYPE_META[val];
        return <Tag color={meta?.color || 'default'}>{meta?.label || val}</Tag>;
      },
    },
    {
      title: '变更字段',
      dataIndex: 'changed_fields',
      width: 240,
      render: (fields: string[] | null) => {
        if (!fields || fields.length === 0) return '-';
        return (
          <Space size={[4, 4]} wrap>
            {fields.slice(0, 4).map((f) => (
              <Tag key={f}>{FIELD_LABEL_MAP[f] || f}</Tag>
            ))}
            {fields.length > 4 && <Tag color="processing">+{fields.length - 4}</Tag>}
          </Space>
        );
      },
    },
    {
      title: '操作人',
      dataIndex: 'operator_name',
      width: 115,
    },
    {
      title: '变更原因',
      dataIndex: 'change_reason',
      ellipsis: true,
      render: (val: string | null) => val || '-',
    },
    {
      title: '操作',
      key: 'actions',
      fixed: 'right',
      width: 110,
      render: (_, record) => (
        <Button
          type="link"
          size="small"
          icon={<DiffOutlined />}
          onClick={() => setSelectedLog(record)}
        >
          Diff 对比
        </Button>
      ),
    },
  ];

  const diffColumns: ColumnsType<DiffRow> = [
    {
      title: '字段名称',
      dataIndex: 'label',
      width: 150,
      render: (label: string, row) => (
        <Space direction="vertical" size={0}>
          <Typography.Text strong>{label}</Typography.Text>
          <Typography.Text type="secondary" style={{ fontSize: 11 }}>
            {row.field}
          </Typography.Text>
        </Space>
      ),
    },
    {
      title: '变更前 (Before)',
      dataIndex: 'beforeVal',
      render: (val: string, row) => (
        <div
          style={{
            padding: '4px 8px',
            borderRadius: 4,
            backgroundColor: row.changed ? '#fff1f0' : 'transparent',
            color: row.changed ? '#cf1322' : undefined,
            textDecoration: row.changed && val !== '（空）' ? 'line-through' : 'none',
            wordBreak: 'break-all',
          }}
        >
          {val}
        </div>
      ),
    },
    {
      title: '变更后 (After)',
      dataIndex: 'afterVal',
      render: (val: string, row) => (
        <div
          style={{
            padding: '4px 8px',
            borderRadius: 4,
            backgroundColor: row.changed ? '#f6ffed' : 'transparent',
            color: row.changed ? '#389e0d' : undefined,
            fontWeight: row.changed ? 500 : 400,
            wordBreak: 'break-all',
          }}
        >
          {val}
        </div>
      ),
    },
  ];

  return (
    <div className="netops-page-container">
      <Card size="small" className="netops-filter-card">
        <Form<FilterValues> form={filterForm} onFinish={handleSearch} layout="vertical">
          <Row gutter={[12, 0]}>
            <Col xs={24} sm={12} md={5}>
              <Form.Item name="hostname" label="设备名称">
                <Input placeholder="主机名模糊查询" allowClear />
              </Form.Item>
            </Col>
            <Col xs={24} sm={12} md={3}>
              <Form.Item name="device_id" label="设备 ID">
                <InputNumber placeholder="精确 ID" min={1} style={{ width: '100%' }} />
              </Form.Item>
            </Col>
            <Col xs={24} sm={12} md={4}>
              <Form.Item name="change_type" label="变更类型">
                <Select
                  placeholder="全部类型"
                  allowClear
                  options={CHANGE_TYPE_OPTIONS.map((o) => ({ label: o.label, value: o.value }))}
                />
              </Form.Item>
            </Col>
            <Col xs={24} sm={12} md={4}>
              <Form.Item name="operator_name" label="操作人">
                <Input placeholder="姓名模糊查询" allowClear />
              </Form.Item>
            </Col>
            <Col xs={24} sm={12} md={5}>
              <Form.Item name="time_range" label="变更时间范围">
                <RangePicker style={{ width: '100%' }} />
              </Form.Item>
            </Col>
            <Col xs={24} sm={12} md={3}>
              <Form.Item label=" ">
                <Space>
                  <Button type="primary" htmlType="submit" icon={<SearchOutlined />}>
                    查询
                  </Button>
                  <Button onClick={handleReset}>重置</Button>
                </Space>
              </Form.Item>
            </Col>
          </Row>
        </Form>
      </Card>

      <Card
        size="small"
        className="netops-table-card"
        title={
          <Space>
            <span>全局资产变更记录</span>
            <Tag color="blue">共 {logsQuery.data?.total ?? 0} 条</Tag>
          </Space>
        }
        extra={
          <Button
            icon={<ReloadOutlined />}
            loading={logsQuery.isFetching}
            onClick={() => void logsQuery.refetch()}
          >
            刷新
          </Button>
        }
      >
        <Table<AssetChangeLog>
          rowKey="id"
          size="middle"
          loading={logsQuery.isLoading || logsQuery.isFetching}
          columns={columns}
          dataSource={logsQuery.data?.items || []}
          scroll={{ x: 1300 }}
          onChange={handleTableChange}
          pagination={{
            current: queryParams.page,
            pageSize: queryParams.page_size,
            total: logsQuery.data?.total || 0,
            showSizeChanger: true,
            showQuickJumper: true,
            showTotal: (t) => `共 ${t} 条记录`,
          }}
        />
      </Card>

      <Drawer
        title="字段级资产变更 Diff 对比"
        open={Boolean(selectedLog)}
        onClose={() => setSelectedLog(null)}
        width={760}
        destroyOnClose
      >
        {selectedLog && (
          <Space direction="vertical" size={16} style={{ width: '100%' }}>
            <Descriptions bordered size="small" column={2}>
              <Descriptions.Item label="设备名称">{selectedLog.device_hostname}</Descriptions.Item>
              <Descriptions.Item label="管理 IP">
                <Typography.Text code>{selectedLog.device_ip}</Typography.Text>
              </Descriptions.Item>
              <Descriptions.Item label="变更类型">
                <Tag color={CHANGE_TYPE_META[selectedLog.change_type]?.color || 'default'}>
                  {CHANGE_TYPE_META[selectedLog.change_type]?.label || selectedLog.change_type}
                </Tag>
              </Descriptions.Item>
              <Descriptions.Item label="操作人">{selectedLog.operator_name}</Descriptions.Item>
              <Descriptions.Item label="变更时间" span={2}>
                {dayjs(selectedLog.created_at).format('YYYY-MM-DD HH:mm:ss')}
              </Descriptions.Item>
              <Descriptions.Item label="变更原因 / 工单" span={2}>
                {selectedLog.change_reason || '-'}
              </Descriptions.Item>
            </Descriptions>

            <Tabs
              defaultActiveKey="diff"
              items={[
                {
                  key: 'diff',
                  label: `字段级前后对比 (${diffRows.length})`,
                  children:
                    diffRows.length > 0 ? (
                      <Table<DiffRow>
                        rowKey="field"
                        size="small"
                        columns={diffColumns}
                        dataSource={diffRows}
                        pagination={false}
                      />
                    ) : (
                      <Empty description="无字段变更明细" />
                    ),
                },
                {
                  key: 'raw',
                  label: '原始 JSON 快照',
                  children: (
                    <Row gutter={12}>
                      <Col span={12}>
                        <Card size="small" title="变更前 (Before)">
                          <pre
                            style={{
                              margin: 0,
                              maxHeight: 380,
                              overflow: 'auto',
                              fontSize: 12,
                              background: '#fff1f0',
                              padding: 12,
                              borderRadius: 6,
                            }}
                          >
                            {selectedLog.before_data
                              ? JSON.stringify(selectedLog.before_data, null, 2)
                              : 'null'}
                          </pre>
                        </Card>
                      </Col>
                      <Col span={12}>
                        <Card size="small" title="变更后 (After)">
                          <pre
                            style={{
                              margin: 0,
                              maxHeight: 380,
                              overflow: 'auto',
                              fontSize: 12,
                              background: '#f6ffed',
                              padding: 12,
                              borderRadius: 6,
                            }}
                          >
                            {selectedLog.after_data
                              ? JSON.stringify(selectedLog.after_data, null, 2)
                              : 'null'}
                          </pre>
                        </Card>
                      </Col>
                    </Row>
                  ),
                },
              ]}
            />
          </Space>
        )}
      </Drawer>
    </div>
  );
}
