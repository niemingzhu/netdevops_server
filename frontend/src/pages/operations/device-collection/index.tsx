import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  Button,
  Card,
  Col,
  Drawer,
  Form,
  Input,
  InputNumber,
  Modal,
  Popconfirm,
  Progress,
  Row,
  Select,
  Space,
  Statistic,
  Switch,
  Table,
  Tabs,
  Tag,
  Typography,
  message,
} from 'antd';
import type { ColumnsType } from 'antd/es/table';
import {
  ClockCircleOutlined,
  DeleteOutlined,
  EditOutlined,
  EyeOutlined,
  PlayCircleOutlined,
  PlusOutlined,
  ReloadOutlined,
  StopOutlined,
  SyncOutlined,
} from '@ant-design/icons';
import dayjs from 'dayjs';
import { deviceCollectionApi } from '@/api/deviceCollection';
import { lookupApi } from '@/api/devices';
import { PermissionButton } from '@/components/AuthGuard/PermissionButton';
import { MetricProgress } from '@/components/MetricProgress/MetricProgress';
import { useDict } from '@/hooks/useDict';
import { usePermission } from '@/hooks/usePermission';
import type {
  CollectionJob,
  CollectionJobItem,
  CollectionMethod,
  CollectionSchedule,
  SchedulePayload,
} from '@/types/deviceCollection';

const JOB_STATUS_META: Record<string, { label: string; color: string }> = {
  pending: { label: '等待执行', color: 'default' },
  running: { label: '正在执行', color: 'processing' },
  success: { label: '已完成', color: 'success' },
  partial: { label: '部分失败', color: 'warning' },
  failed: { label: '执行失败', color: 'error' },
  cancelled: { label: '已取消', color: 'default' },
};

const ITEM_STATUS_META: Record<string, { label: string; color: string }> = {
  pending: { label: '排队中', color: 'default' },
  running: { label: '采集中', color: 'processing' },
  success: { label: '成功', color: 'success' },
  partial: { label: '部分成功', color: 'warning' },
  failed: { label: '失败', color: 'error' },
  skipped: { label: '并发跳过', color: 'orange' },
  cancelled: { label: '已取消', color: 'default' },
};

const INTERVAL_PRESETS = [
  { label: '每 5 分钟', value: 300 },
  { label: '每 10 分钟', value: 600 },
  { label: '每 30 分钟', value: 1800 },
  { label: '每 1 小时', value: 3600 },
  { label: '每 6 小时', value: 21600 },
  { label: '每 12 小时', value: 43200 },
];

const METHOD_OPTIONS: Array<{ label: string; value: CollectionMethod }> = [
  { label: '自动选择 (auto)', value: 'auto' },
  { label: 'SSH + TextFSM (netmiko_textfsm)', value: 'netmiko_textfsm' },
  { label: 'SNMP v2c (snmp_v2c)', value: 'snmp_v2c' },
  { label: 'SNMP v3 (snmp_v3)', value: 'snmp_v3' },
];

interface ScheduleFormValues {
  name: string;
  description?: string;
  enabled: boolean;
  schedule_type: 'interval' | 'daily' | 'cron';
  interval_seconds?: number;
  daily_time?: string;
  cron_expression?: string;
  timezone: string;
  collection_method: CollectionMethod;
  scope_type: 'all' | 'vendor' | 'device_type' | 'site' | 'device_ids';
  scope_vendor?: string;
  scope_device_type?: string;
  scope_site_id?: number;
  scope_device_ids_text?: string;
  max_concurrency: number;
  timeout_seconds: number;
  retry_times: number;
}

export default function DeviceCollectionPage() {
  const queryClient = useQueryClient();
  const { hasPermission } = usePermission();
  const vendorDict = useDict('vendor');
  const typeDict = useDict('device_type');

  const [jobPage, setJobPage] = useState(1);
  const [jobStatusFilter, setJobStatusFilter] = useState<string | undefined>();
  const [detailJob, setDetailJob] = useState<CollectionJob | null>(null);

  const [schedulePage, setSchedulePage] = useState(1);
  const [scheduleModalOpen, setScheduleModalOpen] = useState(false);
  const [editingSchedule, setEditingSchedule] = useState<CollectionSchedule | null>(null);
  const [scheduleForm] = Form.useForm<ScheduleFormValues>();

  const overviewQuery = useQuery({
    queryKey: ['device-collection', 'overview'],
    queryFn: () => deviceCollectionApi.getOverview(),
    refetchInterval: 15_000,
  });

  const sitesQuery = useQuery({
    queryKey: ['lookup', 'sites'],
    queryFn: () => lookupApi.listSites(),
  });

  const jobsQuery = useQuery({
    queryKey: ['device-collection', 'jobs', jobPage, jobStatusFilter],
    queryFn: () =>
      deviceCollectionApi.listJobs({ status: jobStatusFilter, page: jobPage, page_size: 15 }),
    refetchInterval: (q) => {
      const items = q.state.data?.items || [];
      return items.some((j) => j.status === 'pending' || j.status === 'running') ? 3000 : false;
    },
  });

  const jobItemsQuery = useQuery({
    queryKey: ['device-collection', 'job-items', detailJob?.id],
    queryFn: () => deviceCollectionApi.listJobItems(detailJob!.id, { page: 1, page_size: 200 }),
    enabled: Boolean(detailJob),
    refetchInterval: () =>
      detailJob && (detailJob.status === 'pending' || detailJob.status === 'running') ? 3000 : false,
  });

  const schedulesQuery = useQuery({
    queryKey: ['device-collection', 'schedules', schedulePage],
    queryFn: () => deviceCollectionApi.listSchedules({ page: schedulePage, page_size: 20 }),
  });

  const invalidateAll = () => {
    void queryClient.invalidateQueries({ queryKey: ['device-collection'] });
    void queryClient.invalidateQueries({ queryKey: ['devices'] });
  };

  const runAllMutation = useMutation({
    mutationFn: () => deviceCollectionApi.runAll({ collection_method: 'auto' }),
    onSuccess: (job) => {
      message.success(`已创建全量采集任务 ${job.task_id}`);
      invalidateAll();
    },
  });

  const cancelJobMutation = useMutation({
    mutationFn: (jobId: number) => deviceCollectionApi.cancelJob(jobId),
    onSuccess: () => {
      message.success('任务已取消');
      invalidateAll();
    },
  });

  const saveScheduleMutation = useMutation({
    mutationFn: async (values: ScheduleFormValues) => {
      let cronExpr = values.cron_expression?.trim() || undefined;
      if (values.schedule_type === 'daily') {
        const [hh = '02', mm = '00'] = (values.daily_time || '02:00').split(':');
        cronExpr = `${Number(mm)} ${Number(hh)} * * *`;
      }
      const parsedIds =
        values.scope_type === 'device_ids' && values.scope_device_ids_text
          ? values.scope_device_ids_text
              .split(/[,，\s]+/)
              .map((s) => Number(s.trim()))
              .filter((n) => Number.isInteger(n) && n > 0)
          : undefined;

      const payload: SchedulePayload = {
        name: values.name.trim(),
        description: values.description?.trim() || null,
        enabled: values.enabled,
        schedule_type: values.schedule_type,
        interval_seconds: values.schedule_type === 'interval' ? values.interval_seconds : null,
        cron_expression: values.schedule_type === 'interval' ? null : cronExpr || null,
        timezone: values.timezone || 'Asia/Shanghai',
        collection_method: values.collection_method,
        device_scope: {
          scope_type: values.scope_type,
          vendor: values.scope_type === 'vendor' ? values.scope_vendor : undefined,
          device_type: values.scope_type === 'device_type' ? values.scope_device_type : undefined,
          site_id: values.scope_type === 'site' ? values.scope_site_id : undefined,
          device_ids: parsedIds,
        },
        max_concurrency: values.max_concurrency,
        timeout_seconds: values.timeout_seconds,
        retry_times: values.retry_times,
      };

      if (editingSchedule) {
        return deviceCollectionApi.updateSchedule(editingSchedule.id, payload);
      }
      return deviceCollectionApi.createSchedule(payload);
    },
    onSuccess: () => {
      message.success(editingSchedule ? '定时策略已更新' : '定时策略创建成功');
      setScheduleModalOpen(false);
      setEditingSchedule(null);
      scheduleForm.resetFields();
      invalidateAll();
    },
  });

  const toggleScheduleMutation = useMutation({
    mutationFn: ({ id, enabled }: { id: number; enabled: boolean }) =>
      enabled ? deviceCollectionApi.enableSchedule(id) : deviceCollectionApi.disableSchedule(id),
    onSuccess: () => {
      message.success('定时策略状态已更新');
      invalidateAll();
    },
  });

  const deleteScheduleMutation = useMutation({
    mutationFn: (id: number) => deviceCollectionApi.deleteSchedule(id),
    onSuccess: () => {
      message.success('定时策略已删除');
      invalidateAll();
    },
  });

  const runScheduleMutation = useMutation({
    mutationFn: (id: number) => deviceCollectionApi.runScheduleNow(id),
    onSuccess: (job) => {
      message.success(`已立即触发巡检任务 ${job.task_id}`);
      invalidateAll();
    },
  });

  const openCreateSchedule = () => {
    setEditingSchedule(null);
    scheduleForm.resetFields();
    scheduleForm.setFieldsValue({
      enabled: true,
      schedule_type: 'interval',
      interval_seconds: 1800,
      daily_time: '02:00',
      timezone: 'Asia/Shanghai',
      collection_method: 'auto',
      scope_type: 'all',
      max_concurrency: 10,
      timeout_seconds: 60,
      retry_times: 1,
    });
    setScheduleModalOpen(true);
  };

  const openEditSchedule = (rec: CollectionSchedule) => {
    setEditingSchedule(rec);
    scheduleForm.setFieldsValue({
      name: rec.name,
      description: rec.description || undefined,
      enabled: rec.enabled,
      schedule_type: rec.schedule_type,
      interval_seconds: rec.interval_seconds || 1800,
      cron_expression: rec.cron_expression || undefined,
      daily_time: '02:00',
      timezone: rec.timezone,
      collection_method: rec.collection_method,
      scope_type: rec.device_scope?.scope_type || 'all',
      scope_vendor: rec.device_scope?.vendor || undefined,
      scope_device_type: rec.device_scope?.device_type || undefined,
      scope_site_id: rec.device_scope?.site_id || undefined,
      scope_device_ids_text: rec.device_scope?.device_ids?.join(', '),
      max_concurrency: rec.max_concurrency,
      timeout_seconds: rec.timeout_seconds,
      retry_times: rec.retry_times,
    });
    setScheduleModalOpen(true);
  };

  const jobColumns: ColumnsType<CollectionJob> = [
    {
      title: '任务名称 / 编号',
      dataIndex: 'task_name',
      width: 220,
      render: (val: string, rec) => (
        <div>
          <div style={{ fontWeight: 500 }}>{val}</div>
          <Typography.Text type="secondary" style={{ fontSize: 12 }}>
            {rec.task_id}
          </Typography.Text>
        </div>
      ),
    },
    {
      title: '类型',
      dataIndex: 'task_type',
      width: 90,
      render: (val: string) => {
        const map: Record<string, string> = {
          single: '单台',
          batch: '批量',
          all: '全量',
          scheduled: '定时',
        };
        return <Tag>{map[val] || val}</Tag>;
      },
    },
    {
      title: '采集范围',
      dataIndex: 'scope_summary',
      width: 180,
      ellipsis: true,
      render: (v: string | null) => v || '-',
    },
    {
      title: '状态',
      dataIndex: 'status',
      width: 100,
      render: (st: string) => {
        const meta = JOB_STATUS_META[st] || { label: st, color: 'default' };
        return <Tag color={meta.color}>{meta.label}</Tag>;
      },
    },
    {
      title: '进度 (成功 / 失败 / 总数)',
      key: 'progress',
      width: 210,
      render: (_, rec) => (
        <div>
          <Progress
            percent={Math.round(rec.progress)}
            size="small"
            status={rec.status === 'failed' ? 'exception' : rec.status === 'success' ? 'success' : 'active'}
          />
          <Typography.Text type="secondary" style={{ fontSize: 12 }}>
            成功 {rec.success_count} · 失败 {rec.failed_count} · 共 {rec.total_count} 台
          </Typography.Text>
        </div>
      ),
    },
    { title: '创建人', dataIndex: 'created_by_name', width: 100 },
    {
      title: '开始 / 完成时间',
      key: 'time',
      width: 170,
      render: (_, rec) => (
        <div style={{ fontSize: 12 }}>
          <div>起：{rec.started_at ? dayjs(rec.started_at).format('MM-DD HH:mm:ss') : '-'}</div>
          <div>止：{rec.finished_at ? dayjs(rec.finished_at).format('MM-DD HH:mm:ss') : '-'}</div>
        </div>
      ),
    },
    {
      title: '操作',
      key: 'actions',
      fixed: 'right',
      width: 150,
      render: (_, rec) => (
        <Space size={4}>
          <Button type="link" size="small" icon={<EyeOutlined />} onClick={() => setDetailJob(rec)}>
            明细
          </Button>
          {hasPermission('device_collection:cancel') &&
            (rec.status === 'pending' || rec.status === 'running') && (
              <Popconfirm
                title="确认取消该采集任务？"
                onConfirm={() => cancelJobMutation.mutate(rec.id)}
              >
                <Button type="link" size="small" danger icon={<StopOutlined />}>
                  取消
                </Button>
              </Popconfirm>
            )}
        </Space>
      ),
    },
  ];

  const jobItemColumns: ColumnsType<CollectionJobItem> = [
    { title: '设备名称', dataIndex: 'hostname', width: 150 },
    {
      title: '管理 IP',
      dataIndex: 'management_ip',
      width: 130,
      render: (v: string) => <Typography.Text code>{v}</Typography.Text>,
    },
    { title: '协议', dataIndex: 'collection_method', width: 120 },
    {
      title: '状态',
      dataIndex: 'status',
      width: 95,
      render: (st: string) => {
        const meta = ITEM_STATUS_META[st] || { label: st, color: 'default' };
        return <Tag color={meta.color}>{meta.label}</Tag>;
      },
    },
    {
      title: 'CPU',
      dataIndex: 'cpu_usage',
      width: 110,
      render: (v: number | null, r) => (
        <MetricProgress value={v} lastCollectionAt={r.collected_at} label="CPU" />
      ),
    },
    {
      title: '内存',
      dataIndex: 'memory_usage',
      width: 110,
      render: (v: number | null, r) => (
        <MetricProgress value={v} lastCollectionAt={r.collected_at} label="内存" />
      ),
    },
    { title: '耗时', dataIndex: 'duration_ms', width: 80, render: (v: number) => `${v}ms` },
    {
      title: '失败原因',
      dataIndex: 'error_message',
      ellipsis: true,
      render: (v: string | null) => v || '-',
    },
  ];

  const scheduleColumns: ColumnsType<CollectionSchedule> = [
    {
      title: '策略名称',
      dataIndex: 'name',
      width: 180,
      render: (v: string, rec) => (
        <div>
          <div style={{ fontWeight: 500 }}>{v}</div>
          {rec.description && (
            <Typography.Text type="secondary" style={{ fontSize: 12 }}>
              {rec.description}
            </Typography.Text>
          )}
        </div>
      ),
    },
    {
      title: '调度周期',
      key: 'schedule',
      width: 160,
      render: (_, rec) =>
        rec.schedule_type === 'interval' ? (
          <Tag icon={<ClockCircleOutlined />} color="blue">
            每 {Math.round((rec.interval_seconds || 0) / 60)} 分钟
          </Tag>
        ) : (
          <Tag icon={<ClockCircleOutlined />} color="purple">
            {rec.cron_expression}
          </Tag>
        ),
    },
    { title: '协议', dataIndex: 'collection_method', width: 120 },
    {
      title: '采集范围',
      key: 'scope',
      width: 150,
      render: (_, rec) => {
        const s = rec.device_scope;
        if (!s || s.scope_type === 'all') return '全部活跃设备';
        if (s.scope_type === 'vendor') return `厂商: ${s.vendor}`;
        if (s.scope_type === 'device_type') return `类型: ${s.device_type}`;
        if (s.scope_type === 'site') return `站点ID: ${s.site_id}`;
        return `指定 ${s.device_ids?.length || 0} 台`;
      },
    },
    {
      title: '启用状态',
      dataIndex: 'enabled',
      width: 95,
      render: (enabled: boolean, rec) => (
        <Switch
          checked={enabled}
          disabled={!hasPermission('device_collection:manage')}
          onChange={(checked) => toggleScheduleMutation.mutate({ id: rec.id, enabled: checked })}
        />
      ),
    },
    {
      title: '最近 / 下次执行',
      key: 'runs',
      width: 175,
      render: (_, rec) => (
        <div style={{ fontSize: 12 }}>
          <div>上次：{rec.last_run_at ? dayjs(rec.last_run_at).format('MM-DD HH:mm') : '-'}</div>
          <div>下次：{rec.next_run_at ? dayjs(rec.next_run_at).format('MM-DD HH:mm') : '-'}</div>
        </div>
      ),
    },
    {
      title: '操作',
      key: 'actions',
      fixed: 'right',
      width: 210,
      render: (_, rec) => (
        <Space size={4}>
          {hasPermission('device_collection:run') && (
            <Button
              type="link"
              size="small"
              icon={<PlayCircleOutlined />}
              onClick={() => runScheduleMutation.mutate(rec.id)}
            >
              立即执行
            </Button>
          )}
          {hasPermission('device_collection:manage') && (
            <>
              <Button
                type="link"
                size="small"
                icon={<EditOutlined />}
                onClick={() => openEditSchedule(rec)}
              >
                编辑
              </Button>
              <Popconfirm
                title={`确认删除定时策略「${rec.name}」？`}
                onConfirm={() => deleteScheduleMutation.mutate(rec.id)}
              >
                <Button type="link" size="small" danger icon={<DeleteOutlined />}>
                  删除
                </Button>
              </Popconfirm>
            </>
          )}
        </Space>
      ),
    },
  ];

  const ov = overviewQuery.data;
  const watchScheduleType = Form.useWatch('schedule_type', scheduleForm);
  const watchScopeType = Form.useWatch('scope_type', scheduleForm);

  return (
    <div className="netops-page-container">
      {/* 采集概览 KPI 卡片 */}
      <Row gutter={[12, 12]} style={{ marginBottom: 12 }}>
        <Col xs={12} sm={8} lg={4}>
          <Card size="small">
            <Statistic title="活跃设备总数" value={ov?.total_devices ?? 0} />
          </Card>
        </Col>
        <Col xs={12} sm={8} lg={4}>
          <Card size="small">
            <Statistic
              title="在线 / 离线"
              value={ov?.online_devices ?? 0}
              suffix={`/ ${ov?.offline_devices ?? 0}`}
              valueStyle={{ color: '#52c41a' }}
            />
          </Card>
        </Col>
        <Col xs={12} sm={8} lg={4}>
          <Card size="small">
            <Statistic
              title="最近采集成功"
              value={ov?.last_success_devices ?? 0}
              valueStyle={{ color: '#1677ff' }}
            />
          </Card>
        </Col>
        <Col xs={12} sm={8} lg={4}>
          <Card size="small">
            <Statistic
              title="最近采集失败"
              value={ov?.last_failed_devices ?? 0}
              valueStyle={{ color: (ov?.last_failed_devices ?? 0) > 0 ? '#ff4d4f' : undefined }}
            />
          </Card>
        </Col>
        <Col xs={12} sm={8} lg={4}>
          <Card size="small">
            <Statistic
              title="CPU 高负载 (>=80%)"
              value={ov?.high_cpu_devices ?? 0}
              valueStyle={{ color: (ov?.high_cpu_devices ?? 0) > 0 ? '#ff4d4f' : undefined }}
            />
          </Card>
        </Col>
        <Col xs={12} sm={8} lg={4}>
          <Card size="small">
            <Statistic
              title="内存高负载 (>=80%)"
              value={ov?.high_memory_devices ?? 0}
              valueStyle={{ color: (ov?.high_memory_devices ?? 0) > 0 ? '#ff4d4f' : undefined }}
            />
          </Card>
        </Col>
      </Row>

      <Card
        size="small"
        className="netops-table-card"
        extra={
          <Space>
            <PermissionButton
              permission="device_collection:run"
              type="primary"
              icon={<SyncOutlined />}
              loading={runAllMutation.isPending}
              onClick={() => runAllMutation.mutate()}
            >
              立即全量采集
            </PermissionButton>
            <PermissionButton
              permission="device_collection:manage"
              icon={<PlusOutlined />}
              onClick={openCreateSchedule}
            >
              新增定时巡检
            </PermissionButton>
            <Button icon={<ReloadOutlined />} onClick={invalidateAll}>
              刷新
            </Button>
          </Space>
        }
      >
        <Tabs
          items={[
            {
              key: 'jobs',
              label: `采集任务记录 (${jobsQuery.data?.total ?? 0})`,
              children: (
                <Space direction="vertical" size={12} style={{ width: '100%' }}>
                  <Space>
                    <Select
                      placeholder="按任务状态筛选"
                      allowClear
                      style={{ width: 160 }}
                      value={jobStatusFilter}
                      onChange={(v) => {
                        setJobStatusFilter(v);
                        setJobPage(1);
                      }}
                      options={Object.entries(JOB_STATUS_META).map(([k, m]) => ({
                        label: m.label,
                        value: k,
                      }))}
                    />
                  </Space>
                  <Table<CollectionJob>
                    rowKey="id"
                    size="middle"
                    loading={jobsQuery.isLoading}
                    columns={jobColumns}
                    dataSource={jobsQuery.data?.items || []}
                    scroll={{ x: 1150 }}
                    pagination={{
                      current: jobPage,
                      pageSize: 15,
                      total: jobsQuery.data?.total || 0,
                      onChange: setJobPage,
                      showTotal: (t) => `共 ${t} 条任务`,
                    }}
                  />
                </Space>
              ),
            },
            {
              key: 'schedules',
              label: `定时巡检策略 (${schedulesQuery.data?.total ?? 0})`,
              children: (
                <Table<CollectionSchedule>
                  rowKey="id"
                  size="middle"
                  loading={schedulesQuery.isLoading}
                  columns={scheduleColumns}
                  dataSource={schedulesQuery.data?.items || []}
                  scroll={{ x: 1080 }}
                  pagination={{
                    current: schedulePage,
                    pageSize: 20,
                    total: schedulesQuery.data?.total || 0,
                    onChange: setSchedulePage,
                  }}
                />
              ),
            },
          ]}
        />
      </Card>

      {/* 任务设备明细抽屉 */}
      <Drawer
        title={detailJob ? `采集任务明细 — ${detailJob.task_id}` : '任务明细'}
        open={Boolean(detailJob)}
        onClose={() => setDetailJob(null)}
        width={960}
        destroyOnClose
      >
        <Table<CollectionJobItem>
          rowKey="id"
          size="small"
          loading={jobItemsQuery.isLoading}
          columns={jobItemColumns}
          dataSource={jobItemsQuery.data?.items || []}
          scroll={{ x: 880 }}
          pagination={{ pageSize: 20 }}
        />
      </Drawer>

      {/* 新增/编辑定时巡检策略弹窗 */}
      <Modal
        title={editingSchedule ? '编辑定时巡检策略' : '新增定时巡检策略'}
        open={scheduleModalOpen}
        width={680}
        onCancel={() => {
          setScheduleModalOpen(false);
          setEditingSchedule(null);
        }}
        onOk={() => scheduleForm.submit()}
        confirmLoading={saveScheduleMutation.isPending}
        destroyOnClose
      >
        <Form<ScheduleFormValues>
          form={scheduleForm}
          layout="vertical"
          onFinish={(vals) => saveScheduleMutation.mutate(vals)}
        >
          <Row gutter={12}>
            <Col span={16}>
              <Form.Item
                name="name"
                label="策略名称"
                rules={[{ required: true, message: '请输入策略名称' }]}
              >
                <Input placeholder="例如：核心交换机每 30 分钟巡检" maxLength={100} />
              </Form.Item>
            </Col>
            <Col span={8}>
              <Form.Item name="enabled" label="是否启用" valuePropName="checked">
                <Switch checkedChildren="启用" unCheckedChildren="停用" />
              </Form.Item>
            </Col>
          </Row>

          <Form.Item name="description" label="策略描述">
            <Input.TextArea rows={2} placeholder="可选：说明巡检目的与告警关注点" maxLength={500} />
          </Form.Item>

          <Row gutter={12}>
            <Col span={8}>
              <Form.Item name="schedule_type" label="调度类型" rules={[{ required: true }]}>
                <Select
                  options={[
                    { label: '固定时间间隔', value: 'interval' },
                    { label: '每天指定时间', value: 'daily' },
                    { label: 'Cron 表达式', value: 'cron' },
                  ]}
                />
              </Form.Item>
            </Col>
            {watchScheduleType === 'interval' && (
              <Col span={8}>
                <Form.Item
                  name="interval_seconds"
                  label="执行周期"
                  rules={[{ required: true, message: '请选择周期' }]}
                >
                  <Select options={INTERVAL_PRESETS} />
                </Form.Item>
              </Col>
            )}
            {watchScheduleType === 'daily' && (
              <Col span={8}>
                <Form.Item
                  name="daily_time"
                  label="每日时间 (HH:mm)"
                  rules={[{ required: true, message: '请输入如 02:30' }]}
                >
                  <Input placeholder="02:00" />
                </Form.Item>
              </Col>
            )}
            {watchScheduleType === 'cron' && (
              <Col span={8}>
                <Form.Item
                  name="cron_expression"
                  label="Cron 表达式 (5位)"
                  rules={[{ required: true, message: '请输入合法 Cron 表达式' }]}
                >
                  <Input placeholder="*/15 * * * *" />
                </Form.Item>
              </Col>
            )}
            <Col span={8}>
              <Form.Item name="timezone" label="时区">
                <Input placeholder="Asia/Shanghai" />
              </Form.Item>
            </Col>
          </Row>

          <Row gutter={12}>
            <Col span={12}>
              <Form.Item name="collection_method" label="采集协议">
                <Select options={METHOD_OPTIONS} />
              </Form.Item>
            </Col>
            <Col span={12}>
              <Form.Item name="scope_type" label="采集范围">
                <Select
                  options={[
                    { label: '全部活跃设备', value: 'all' },
                    { label: '按厂商筛选', value: 'vendor' },
                    { label: '按设备类型筛选', value: 'device_type' },
                    { label: '按物理站点筛选', value: 'site' },
                    { label: '指定设备 ID 列表', value: 'device_ids' },
                  ]}
                />
              </Form.Item>
            </Col>
          </Row>

          {watchScopeType === 'vendor' && (
            <Form.Item
              name="scope_vendor"
              label="目标厂商"
              rules={[{ required: true, message: '请选择厂商' }]}
            >
              <Select options={vendorDict.options} placeholder="选择厂商" />
            </Form.Item>
          )}
          {watchScopeType === 'device_type' && (
            <Form.Item
              name="scope_device_type"
              label="目标设备类型"
              rules={[{ required: true, message: '请选择设备类型' }]}
            >
              <Select options={typeDict.options} placeholder="选择设备类型" />
            </Form.Item>
          )}
          {watchScopeType === 'site' && (
            <Form.Item
              name="scope_site_id"
              label="目标站点"
              rules={[{ required: true, message: '请选择站点' }]}
            >
              <Select
                placeholder="选择物理站点"
                options={(sitesQuery.data?.items || []).map((s) => ({ label: s.name, value: s.id }))}
              />
            </Form.Item>
          )}
          {watchScopeType === 'device_ids' && (
            <Form.Item
              name="scope_device_ids_text"
              label="设备 ID 列表（逗号分隔）"
              rules={[{ required: true, message: '请输入设备 ID' }]}
            >
              <Input placeholder="例如：1, 2, 3" />
            </Form.Item>
          )}

          <Row gutter={12}>
            <Col span={8}>
              <Form.Item name="max_concurrency" label="最大并发数">
                <InputNumber min={1} max={50} style={{ width: '100%' }} />
              </Form.Item>
            </Col>
            <Col span={8}>
              <Form.Item name="timeout_seconds" label="单设备超时 (秒)">
                <InputNumber min={10} max={300} style={{ width: '100%' }} />
              </Form.Item>
            </Col>
            <Col span={8}>
              <Form.Item name="retry_times" label="失败重试次数">
                <InputNumber min={0} max={5} style={{ width: '100%' }} />
              </Form.Item>
            </Col>
          </Row>
        </Form>
      </Modal>
    </div>
  );
}
