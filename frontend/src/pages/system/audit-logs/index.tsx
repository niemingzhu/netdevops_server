import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import {
  Button,
  Card,
  Col,
  DatePicker,
  Descriptions,
  Drawer,
  Form,
  Input,
  Row,
  Select,
  Space,
  Table,
  Tag,
  Typography,
} from 'antd';
import type { ColumnsType, TablePaginationConfig } from 'antd/es/table';
import { EyeOutlined, ReloadOutlined, SearchOutlined } from '@ant-design/icons';
import dayjs, { type Dayjs } from 'dayjs';
import { logsApi, type OperationLog, type OperationLogParams } from '@/api/logs';

const { RangePicker } = DatePicker;

const MODULE_OPTIONS = [
  '认证中心',
  '设备资产',
  'Excel导入',
  'Excel导出',
  '设备凭据',
  '用户管理',
  '角色管理',
  '数据字典',
  '站点管理',
  '部门管理',
].map((m) => ({ label: m, value: m }));

const METHOD_COLOR: Record<string, string> = {
  GET: 'blue',
  POST: 'green',
  PUT: 'orange',
  PATCH: 'cyan',
  DELETE: 'red',
};

interface FilterValues {
  username?: string;
  module?: string;
  action?: string;
  is_success?: boolean;
  time_range?: [Dayjs, Dayjs];
}

export default function AuditLogsPage() {
  const [filterForm] = Form.useForm<FilterValues>();
  const [queryParams, setQueryParams] = useState<OperationLogParams>({
    page: 1,
    page_size: 20,
  });
  const [selectedLog, setSelectedLog] = useState<OperationLog | null>(null);

  const logsQuery = useQuery({
    queryKey: ['logs', 'operations', queryParams],
    queryFn: () => logsApi.listOperations(queryParams),
    placeholderData: (prev) => prev,
  });

  const handleSearch = (values: FilterValues) => {
    setQueryParams({
      username: values.username?.trim() || undefined,
      module: values.module || undefined,
      action: values.action?.trim() || undefined,
      is_success: values.is_success,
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

  const columns: ColumnsType<OperationLog> = [
    {
      title: '操作时间',
      dataIndex: 'created_at',
      width: 170,
      render: (val: string) => dayjs(val).format('YYYY-MM-DD HH:mm:ss'),
    },
    {
      title: '操作账号',
      dataIndex: 'username',
      width: 115,
      render: (v: string | null) => v || '-',
    },
    {
      title: '功能模块',
      dataIndex: 'module',
      width: 110,
      render: (v: string) => <Tag color="geekblue">{v}</Tag>,
    },
    {
      title: '操作描述',
      dataIndex: 'action',
      width: 260,
      ellipsis: true,
    },
    {
      title: '方法 / 路径',
      key: 'endpoint',
      width: 240,
      ellipsis: true,
      render: (_, record) => (
        <Space size={6}>
          <Tag color={METHOD_COLOR[record.http_method] || 'default'}>{record.http_method}</Tag>
          <Typography.Text code style={{ fontSize: 12 }}>
            {record.request_path}
          </Typography.Text>
        </Space>
      ),
    },
    {
      title: '来源 IP',
      dataIndex: 'client_ip',
      width: 130,
      render: (v: string | null) => v || '-',
    },
    {
      title: '结果',
      dataIndex: 'is_success',
      width: 95,
      render: (ok: boolean, record) => (
        <Tag color={ok ? 'success' : 'error'}>
          {ok ? `成功 (${record.status_code})` : `失败 (${record.status_code})`}
        </Tag>
      ),
    },
    {
      title: '操作',
      key: 'detail',
      fixed: 'right',
      width: 85,
      render: (_, record) => (
        <Button
          type="link"
          size="small"
          icon={<EyeOutlined />}
          onClick={() => setSelectedLog(record)}
        >
          详情
        </Button>
      ),
    },
  ];

  return (
    <div className="netops-page-container">
      <Card size="small" className="netops-filter-card">
        <Form<FilterValues> form={filterForm} onFinish={handleSearch} layout="vertical">
          <Row gutter={[12, 0]}>
            <Col xs={24} sm={12} md={4}>
              <Form.Item name="username" label="操作账号">
                <Input placeholder="账号模糊查询" allowClear />
              </Form.Item>
            </Col>
            <Col xs={24} sm={12} md={4}>
              <Form.Item name="module" label="功能模块">
                <Select placeholder="全部模块" allowClear options={MODULE_OPTIONS} />
              </Form.Item>
            </Col>
            <Col xs={24} sm={12} md={4}>
              <Form.Item name="action" label="操作描述">
                <Input placeholder="关键字匹配" allowClear />
              </Form.Item>
            </Col>
            <Col xs={24} sm={12} md={3}>
              <Form.Item name="is_success" label="执行结果">
                <Select
                  placeholder="全部"
                  allowClear
                  options={[
                    { label: '成功', value: true },
                    { label: '失败', value: false },
                  ]}
                />
              </Form.Item>
            </Col>
            <Col xs={24} sm={12} md={6}>
              <Form.Item name="time_range" label="时间范围">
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
            <span>系统操作审计日志</span>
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
        <Table<OperationLog>
          rowKey="id"
          size="middle"
          loading={logsQuery.isLoading || logsQuery.isFetching}
          columns={columns}
          dataSource={logsQuery.data?.items || []}
          scroll={{ x: 1260 }}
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
        title="操作审计日志详情"
        open={Boolean(selectedLog)}
        onClose={() => setSelectedLog(null)}
        width={640}
        destroyOnClose
      >
        {selectedLog && (
          <Space direction="vertical" size={16} style={{ width: '100%' }}>
            <Descriptions bordered size="small" column={2}>
              <Descriptions.Item label="Request-ID" span={2}>
                <Typography.Text code copyable>
                  {selectedLog.request_id}
                </Typography.Text>
              </Descriptions.Item>
              <Descriptions.Item label="操作账号">{selectedLog.username || '-'}</Descriptions.Item>
              <Descriptions.Item label="来源 IP">{selectedLog.client_ip || '-'}</Descriptions.Item>
              <Descriptions.Item label="功能模块">
                <Tag color="geekblue">{selectedLog.module}</Tag>
              </Descriptions.Item>
              <Descriptions.Item label="执行结果">
                <Tag color={selectedLog.is_success ? 'success' : 'error'}>
                  {selectedLog.is_success ? '成功' : '失败'} (HTTP {selectedLog.status_code})
                </Tag>
              </Descriptions.Item>
              <Descriptions.Item label="请求接口" span={2}>
                <Tag color={METHOD_COLOR[selectedLog.http_method] || 'default'}>
                  {selectedLog.http_method}
                </Tag>
                <Typography.Text code>{selectedLog.request_path}</Typography.Text>
              </Descriptions.Item>
              <Descriptions.Item label="操作描述" span={2}>
                {selectedLog.action}
              </Descriptions.Item>
              <Descriptions.Item label="耗时">{selectedLog.duration_ms} ms</Descriptions.Item>
              <Descriptions.Item label="发生时间">
                {dayjs(selectedLog.created_at).format('YYYY-MM-DD HH:mm:ss')}
              </Descriptions.Item>
              {selectedLog.error_message && (
                <Descriptions.Item label="错误摘要" span={2}>
                  <Typography.Text type="danger">{selectedLog.error_message}</Typography.Text>
                </Descriptions.Item>
              )}
            </Descriptions>

            <Card size="small" title="请求参数快照（敏感字段已自动脱敏）">
              <pre
                style={{
                  margin: 0,
                  maxHeight: 360,
                  overflow: 'auto',
                  fontSize: 12,
                  background: '#fafafa',
                  padding: 12,
                  borderRadius: 6,
                }}
              >
                {selectedLog.request_params
                  ? JSON.stringify(selectedLog.request_params, null, 2)
                  : '（无参数记录）'}
              </pre>
            </Card>
          </Space>
        )}
      </Drawer>
    </div>
  );
}
