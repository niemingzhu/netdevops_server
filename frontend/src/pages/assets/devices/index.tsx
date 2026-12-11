import { useMemo, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  Alert,
  Button,
  Card,
  Col,
  DatePicker,
  Dropdown,
  Form,
  Input,
  Modal,
  Popconfirm,
  Progress,
  Row,
  Select,
  Space,
  Table,
  Tag,
  Typography,
  message,
  type MenuProps,
} from 'antd';
import type { ColumnsType, TablePaginationConfig } from 'antd/es/table';
import type { SorterResult } from 'antd/es/table/interface';
import {
  DeleteOutlined,
  DownOutlined,
  DownloadOutlined,
  EditOutlined,
  EyeOutlined,
  FileExcelOutlined,
  PlusOutlined,
  ReloadOutlined,
  SearchOutlined,
  SyncOutlined,
  ThunderboltOutlined,
  UpOutlined,
} from '@ant-design/icons';
import dayjs, { type Dayjs } from 'dayjs';
import { deviceCollectionApi } from '@/api/deviceCollection';
import { devicesApi, importExportApi } from '@/api/devices';
import { PermissionButton } from '@/components/AuthGuard/PermissionButton';
import { ExcelImportModal } from '@/components/ExcelImportModal/ExcelImportModal';
import { MetricProgress } from '@/components/MetricProgress/MetricProgress';
import { useDict } from '@/hooks/useDict';
import { usePermission } from '@/hooks/usePermission';
import { DeviceDetailDrawer } from '@/pages/assets/devices/DeviceDetailDrawer';
import { DeviceFormDrawer } from '@/pages/assets/devices/DeviceFormDrawer';
import type { DeviceListParams, NetworkDevice } from '@/types/device';

const { RangePicker } = DatePicker;

interface FilterFormValues {
  keyword?: string;
  vendor?: string;
  device_type?: string;
  device_role?: string;
  status?: string;
  online_status?: string;
  site?: string;
  region?: string;
  department?: string;
  responsible_person?: string;
  hostname?: string;
  management_ip?: string;
  model?: string;
  created_range?: [Dayjs, Dayjs];
}

export default function DevicesPage() {
  const queryClient = useQueryClient();
  const [filterForm] = Form.useForm<FilterFormValues>();
  const { hasPermission } = usePermission();

  const vendorDict = useDict('vendor');
  const typeDict = useDict('device_type');
  const roleDict = useDict('device_role');
  const statusDict = useDict('asset_status');
  const onlineDict = useDict('online_status');

  const [expandFilters, setExpandFilters] = useState(false);
  const [queryParams, setQueryParams] = useState<DeviceListParams>({
    page: 1,
    page_size: 20,
    sort_by: 'id',
    sort_order: 'desc',
  });

  const [selectedRowKeys, setSelectedRowKeys] = useState<React.Key[]>([]);
  const [formDrawerOpen, setFormDrawerOpen] = useState(false);
  const [editingDevice, setEditingDevice] = useState<NetworkDevice | null>(null);
  const [detailDevice, setDetailDevice] = useState<NetworkDevice | null>(null);
  const [importModalOpen, setImportModalOpen] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [activeJobId, setActiveJobId] = useState<number | null>(null);

  const devicesQuery = useQuery({
    queryKey: ['devices', queryParams],
    queryFn: () => devicesApi.list(queryParams),
    placeholderData: (prev) => prev,
  });

  const activeJobQuery = useQuery({
    queryKey: ['device-collection', 'job', activeJobId],
    queryFn: () => deviceCollectionApi.getJob(activeJobId!),
    enabled: Boolean(activeJobId),
    refetchInterval: (query) => {
      const st = query.state.data?.status;
      if (!st || st === 'pending' || st === 'running') {
        return 2500;
      }
      return false;
    },
  });

  const singleCollectMutation = useMutation({
    mutationFn: (deviceId: number) => deviceCollectionApi.runSingle(deviceId, { collection_method: 'auto' }),
    onSuccess: (job) => {
      setActiveJobId(job.id);
      message.success(`已提交采集任务 ${job.task_id}`);
    },
  });

  const batchCollectMutation = useMutation({
    mutationFn: (ids: number[]) =>
      deviceCollectionApi.runBatch({ device_ids: ids, collection_method: 'auto' }),
    onSuccess: (job) => {
      setActiveJobId(job.id);
      setSelectedRowKeys([]);
      message.success(`已提交批量采集任务 ${job.task_id}（共 ${job.total_count} 台）`);
    },
  });

  const allCollectMutation = useMutation({
    mutationFn: () => deviceCollectionApi.runAll({ collection_method: 'auto' }),
    onSuccess: (job) => {
      setActiveJobId(job.id);
      message.success(`已提交全量采集任务 ${job.task_id}（共 ${job.total_count} 台）`);
    },
  });

  const invalidateDevices = () => {
    void queryClient.invalidateQueries({ queryKey: ['devices'] });
    void queryClient.invalidateQueries({ queryKey: ['dashboard'] });
  };

  const deleteMutation = useMutation({
    mutationFn: (deviceId: number) => devicesApi.remove(deviceId, '台账单台删除'),
    onSuccess: () => {
      message.success('设备已删除');
      setSelectedRowKeys((prev) => prev.filter((k) => k !== deleteMutation.variables));
      invalidateDevices();
    },
  });

  const batchDeleteMutation = useMutation({
    mutationFn: (ids: number[]) =>
      devicesApi.batchDelete({ device_ids: ids, reason: '台账批量删除' }),
    onSuccess: (res) => {
      message.success(`批量删除完成，共删除 ${res.deleted_count} 台设备`);
      setSelectedRowKeys([]);
      invalidateDevices();
    },
  });

  const currentExportFilters = useMemo(() => {
    const { page: _p, page_size: _ps, sort_by: _sb, sort_order: _so, ...rest } = queryParams;
    return rest;
  }, [queryParams]);

  const handleSearch = (values: FilterFormValues) => {
    const { created_range, ...rest } = values;
    const cleaned: DeviceListParams = {
      ...rest,
      created_from: created_range?.[0]?.startOf('day').toISOString(),
      created_to: created_range?.[1]?.endOf('day').toISOString(),
      sort_by: queryParams.sort_by,
      sort_order: queryParams.sort_order,
      page: 1,
      page_size: queryParams.page_size,
    };
    setQueryParams(cleaned);
    setSelectedRowKeys([]);
  };

  const handleReset = () => {
    filterForm.resetFields();
    setQueryParams({
      page: 1,
      page_size: queryParams.page_size || 20,
      sort_by: 'id',
      sort_order: 'desc',
    });
    setSelectedRowKeys([]);
  };

  const handleTableChange = (
    pagination: TablePaginationConfig,
    _filters: Record<string, unknown>,
    sorter: SorterResult<NetworkDevice> | SorterResult<NetworkDevice>[],
  ) => {
    const singleSorter = Array.isArray(sorter) ? sorter[0] : sorter;
    const nextSortBy =
      singleSorter && singleSorter.order && typeof singleSorter.field === 'string'
        ? singleSorter.field
        : 'id';
    const nextSortOrder: 'asc' | 'desc' =
      singleSorter && singleSorter.order === 'ascend' ? 'asc' : 'desc';

    setQueryParams((prev) => ({
      ...prev,
      page: pagination.current || 1,
      page_size: pagination.pageSize || 20,
      sort_by: nextSortBy,
      sort_order: nextSortOrder,
    }));
  };

  const handleExport = async (exportAll: boolean) => {
    setExporting(true);
    try {
      await importExportApi.exportDevices(exportAll ? {} : currentExportFilters);
      message.success(exportAll ? '全量资产清单已开始导出' : '当前筛选结果已开始导出');
    } catch {
      // 拦截器已统一提示
    } finally {
      setExporting(false);
    }
  };

  const handleBatchDelete = () => {
    const ids = selectedRowKeys.map((k) => Number(k));
    if (ids.length === 0) return;
    Modal.confirm({
      title: `确认批量删除选中的 ${ids.length} 台网络设备？`,
      content: '删除采用软删除机制，历史资产与变更记录仍保留在数据库中。',
      okText: '确认删除',
      okButtonProps: { danger: true },
      cancelText: '取消',
      onOk: () => batchDeleteMutation.mutateAsync(ids),
    });
  };

  const exportMenuItems: MenuProps['items'] = [
    {
      key: 'filtered',
      label: '导出当前筛选结果 (.xlsx)',
      onClick: () => void handleExport(false),
    },
    {
      key: 'all',
      label: '导出全部活跃设备 (.xlsx)',
      onClick: () => void handleExport(true),
    },
  ];

  const columns: ColumnsType<NetworkDevice> = [
    {
      title: '设备名称',
      dataIndex: 'hostname',
      sorter: true,
      fixed: 'left',
      width: 185,
      ellipsis: true,
      render: (val: string, record) => (
        <Button
          type="link"
          size="small"
          style={{ padding: 0, fontWeight: 600 }}
          onClick={() => setDetailDevice(record)}
        >
          {val}
        </Button>
      ),
    },
    {
      title: '管理 IP',
      dataIndex: 'management_ip',
      sorter: true,
      width: 140,
      render: (val: string) => <Typography.Text code>{val}</Typography.Text>,
    },
    {
      title: '厂商',
      dataIndex: 'vendor',
      sorter: true,
      width: 115,
      render: (val: string) => (
        <Tag color={vendorDict.colorMap[val]}>{vendorDict.labelMap[val] || val}</Tag>
      ),
    },
    {
      title: '型号',
      dataIndex: 'model',
      sorter: true,
      width: 155,
      ellipsis: true,
    },
    {
      title: '设备类型',
      dataIndex: 'device_type',
      sorter: true,
      width: 105,
      render: (val: string) => typeDict.labelMap[val] || val,
    },
    {
      title: '设备角色',
      dataIndex: 'device_role',
      width: 115,
      render: (val: string | null) => (val ? roleDict.labelMap[val] || val : '-'),
    },
    {
      title: '站点 / 机柜',
      dataIndex: 'site',
      sorter: true,
      width: 170,
      ellipsis: true,
      render: (_: unknown, record) => {
        const parts = [record.site, record.rack].filter(Boolean);
        return parts.length > 0 ? parts.join(' · ') : '-';
      },
    },
    {
      title: '资产状态',
      dataIndex: 'status',
      sorter: true,
      width: 95,
      render: (val: string) => (
        <Tag color={statusDict.colorMap[val]}>{statusDict.labelMap[val] || val}</Tag>
      ),
    },
    {
      title: '在线状态',
      dataIndex: 'online_status',
      sorter: true,
      width: 90,
      render: (val: string) => (
        <Tag color={onlineDict.colorMap[val]}>{onlineDict.labelMap[val] || val}</Tag>
      ),
    },
    {
      title: 'CPU 使用率',
      dataIndex: 'cpu_usage',
      sorter: true,
      width: 122,
      render: (val: number | null, record) => (
        <MetricProgress value={val} lastCollectionAt={record.last_collection_at} label="CPU 使用率" />
      ),
    },
    {
      title: '内存使用率',
      dataIndex: 'memory_usage',
      sorter: true,
      width: 122,
      render: (val: number | null, record) => (
        <MetricProgress value={val} lastCollectionAt={record.last_collection_at} label="内存使用率" />
      ),
    },
    {
      title: '责任人 / 部门',
      dataIndex: 'responsible_person',
      width: 150,
      ellipsis: true,
      render: (_: unknown, record) =>
        [record.responsible_person, record.department].filter(Boolean).join(' / ') || '-',
    },
    {
      title: '更新时间',
      dataIndex: 'updated_at',
      sorter: true,
      width: 165,
      render: (val: string) => dayjs(val).format('YYYY-MM-DD HH:mm:ss'),
    },
    {
      title: '操作',
      key: 'actions',
      fixed: 'right',
      width: 248,
      render: (_, record) => (
        <Space size={4}>
          <Button
            type="link"
            size="small"
            icon={<EyeOutlined />}
            onClick={() => setDetailDevice(record)}
          >
            详情
          </Button>
          {hasPermission('device_collection:run') && (
            <Button
              type="link"
              size="small"
              icon={<ThunderboltOutlined />}
              loading={
                singleCollectMutation.isPending && singleCollectMutation.variables === record.id
              }
              onClick={() => singleCollectMutation.mutate(record.id)}
            >
              采集
            </Button>
          )}
          {hasPermission('device:update') && (
            <Button
              type="link"
              size="small"
              icon={<EditOutlined />}
              onClick={() => {
                setEditingDevice(record);
                setFormDrawerOpen(true);
              }}
            >
              编辑
            </Button>
          )}
          {hasPermission('device:delete') && (
            <Popconfirm
              title={`确认删除设备 ${record.hostname}？`}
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

  const dataSource = devicesQuery.data?.items || [];
  const total = devicesQuery.data?.total || 0;

  return (
    <div className="netops-page-container">
      {/* 多条件筛选区 */}
      <Card size="small" className="netops-filter-card">
        <Form<FilterFormValues> form={filterForm} onFinish={handleSearch} layout="vertical">
          <Row gutter={[12, 0]}>
            <Col xs={24} sm={12} md={6}>
              <Form.Item name="keyword" label="综合搜索">
                <Input placeholder="主机名 / 管理 IP / 型号 / SN" allowClear />
              </Form.Item>
            </Col>
            <Col xs={24} sm={12} md={4}>
              <Form.Item name="vendor" label="设备厂商">
                <Select placeholder="全部厂商" options={vendorDict.options} allowClear />
              </Form.Item>
            </Col>
            <Col xs={24} sm={12} md={4}>
              <Form.Item name="device_type" label="设备类型">
                <Select placeholder="全部类型" options={typeDict.options} allowClear />
              </Form.Item>
            </Col>
            <Col xs={24} sm={12} md={4}>
              <Form.Item name="status" label="资产状态">
                <Select placeholder="全部状态" options={statusDict.options} allowClear />
              </Form.Item>
            </Col>
            <Col xs={24} sm={12} md={6}>
              <Form.Item label=" ">
                <Space wrap>
                  <Button type="primary" htmlType="submit" icon={<SearchOutlined />}>
                    查询
                  </Button>
                  <Button onClick={handleReset}>重置</Button>
                  <Button
                    type="link"
                    size="small"
                    onClick={() => setExpandFilters((v) => !v)}
                    icon={expandFilters ? <UpOutlined /> : <DownOutlined />}
                  >
                    {expandFilters ? '收起' : '高级筛选'}
                  </Button>
                </Space>
              </Form.Item>
            </Col>
          </Row>

          {expandFilters && (
            <Row gutter={[12, 0]}>
              <Col xs={24} sm={12} md={4}>
                <Form.Item name="online_status" label="在线状态">
                  <Select placeholder="全部" options={onlineDict.options} allowClear />
                </Form.Item>
              </Col>
              <Col xs={24} sm={12} md={4}>
                <Form.Item name="device_role" label="设备角色">
                  <Select placeholder="全部角色" options={roleDict.options} allowClear />
                </Form.Item>
              </Col>
              <Col xs={24} sm={12} md={4}>
                <Form.Item name="site" label="所属站点">
                  <Input placeholder="模糊匹配站点" allowClear />
                </Form.Item>
              </Col>
              <Col xs={24} sm={12} md={4}>
                <Form.Item name="region" label="所属区域">
                  <Input placeholder="模糊匹配区域" allowClear />
                </Form.Item>
              </Col>
              <Col xs={24} sm={12} md={4}>
                <Form.Item name="department" label="所属部门">
                  <Input placeholder="模糊匹配部门" allowClear />
                </Form.Item>
              </Col>
              <Col xs={24} sm={12} md={4}>
                <Form.Item name="responsible_person" label="责任人">
                  <Input placeholder="模糊匹配责任人" allowClear />
                </Form.Item>
              </Col>
              <Col xs={24} sm={12} md={4}>
                <Form.Item name="hostname" label="设备名称">
                  <Input placeholder="按主机名筛选" allowClear />
                </Form.Item>
              </Col>
              <Col xs={24} sm={12} md={4}>
                <Form.Item name="management_ip" label="管理 IP">
                  <Input placeholder="按 IP 段筛选" allowClear />
                </Form.Item>
              </Col>
              <Col xs={24} sm={12} md={4}>
                <Form.Item name="model" label="设备型号">
                  <Input placeholder="按型号筛选" allowClear />
                </Form.Item>
              </Col>
              <Col xs={24} sm={12} md={8}>
                <Form.Item name="created_range" label="创建时间范围">
                  <RangePicker style={{ width: '100%' }} />
                </Form.Item>
              </Col>
            </Row>
          )}
        </Form>
      </Card>

      {/* 操作工具栏 + 资产表格 */}
      <Card
        size="small"
        className="netops-table-card"
        title={
          <Space>
            <span>网络设备资产台账</span>
            <Tag color="blue">共 {total} 台</Tag>
            {selectedRowKeys.length > 0 && (
              <Tag color="orange">已选 {selectedRowKeys.length} 台</Tag>
            )}
          </Space>
        }
        extra={
          <Space wrap>
            <PermissionButton
              permission="device:create"
              type="primary"
              icon={<PlusOutlined />}
              onClick={() => {
                setEditingDevice(null);
                setFormDrawerOpen(true);
              }}
            >
              新增设备
            </PermissionButton>

            <PermissionButton
              permission="device:import"
              icon={<FileExcelOutlined />}
              onClick={() => setImportModalOpen(true)}
            >
              Excel 批量导入
            </PermissionButton>

            {hasPermission('device:export') && (
              <Dropdown menu={{ items: exportMenuItems }} disabled={exporting}>
                <Button icon={<DownloadOutlined />} loading={exporting}>
                  导出 Excel <DownOutlined />
                </Button>
              </Dropdown>
            )}

            <PermissionButton
              permission="device_collection:run"
              icon={<ThunderboltOutlined />}
              disabled={selectedRowKeys.length === 0}
              loading={batchCollectMutation.isPending}
              onClick={() =>
                batchCollectMutation.mutate(selectedRowKeys.map((k) => Number(k)))
              }
            >
              批量采集
            </PermissionButton>

            <PermissionButton
              permission="device_collection:run"
              icon={<SyncOutlined />}
              loading={allCollectMutation.isPending}
              onClick={() => {
                Modal.confirm({
                  title: '确认触发全量活跃设备异步采集？',
                  content: '采集任务将在后台 Celery Worker 中异步执行，不会阻塞当前页面操作。',
                  okText: '立即采集',
                  cancelText: '取消',
                  onOk: () => allCollectMutation.mutateAsync(),
                });
              }}
            >
              全量采集
            </PermissionButton>

            <PermissionButton
              permission="device:delete"
              danger
              icon={<DeleteOutlined />}
              disabled={selectedRowKeys.length === 0}
              loading={batchDeleteMutation.isPending}
              onClick={handleBatchDelete}
            >
              批量删除
            </PermissionButton>

            <Button
              icon={<ReloadOutlined />}
              loading={devicesQuery.isFetching}
              onClick={() => void devicesQuery.refetch()}
            >
              刷新
            </Button>
          </Space>
        }
      >
        {activeJobQuery.data && (
          <Alert
            style={{ marginBottom: 12 }}
            type={
              activeJobQuery.data.status === 'success'
                ? 'success'
                : activeJobQuery.data.status === 'failed'
                  ? 'error'
                  : activeJobQuery.data.status === 'partial'
                    ? 'warning'
                    : 'info'
            }
            showIcon
            closable={
              activeJobQuery.data.status !== 'pending' && activeJobQuery.data.status !== 'running'
            }
            onClose={() => {
              setActiveJobId(null);
              invalidateDevices();
            }}
            message={
              <Space wrap>
                <span>
                  采集任务 <strong>{activeJobQuery.data.task_id}</strong>（
                  {activeJobQuery.data.status === 'pending'
                    ? '等待执行'
                    : activeJobQuery.data.status === 'running'
                      ? '正在执行'
                      : activeJobQuery.data.status === 'success'
                        ? '已完成'
                        : activeJobQuery.data.status === 'partial'
                          ? '部分失败'
                          : activeJobQuery.data.status === 'cancelled'
                            ? '已取消'
                            : '执行失败'}
                  ）
                </span>
                <span>
                  已完成 {activeJobQuery.data.success_count + activeJobQuery.data.failed_count} /{' '}
                  {activeJobQuery.data.total_count} 台（成功 {activeJobQuery.data.success_count}，失败{' '}
                  {activeJobQuery.data.failed_count}）
                </span>
                {(activeJobQuery.data.status === 'success' ||
                  activeJobQuery.data.status === 'partial' ||
                  activeJobQuery.data.status === 'failed') && (
                  <Button size="small" type="link" onClick={() => invalidateDevices()}>
                    刷新台账数据
                  </Button>
                )}
              </Space>
            }
            description={
              <Progress
                percent={Math.round(activeJobQuery.data.progress)}
                size="small"
                status={
                  activeJobQuery.data.status === 'failed'
                    ? 'exception'
                    : activeJobQuery.data.status === 'success'
                      ? 'success'
                      : 'active'
                }
              />
            }
          />
        )}

        <Table<NetworkDevice>
          rowKey="id"
          size="middle"
          loading={devicesQuery.isLoading || devicesQuery.isFetching}
          columns={columns}
          dataSource={dataSource}
          scroll={{ x: 1920 }}
          onChange={handleTableChange}
          rowSelection={
            hasPermission('device:delete') || hasPermission('device_collection:run')
              ? {
                  selectedRowKeys,
                  onChange: setSelectedRowKeys,
                }
              : undefined
          }
          pagination={{
            current: queryParams.page,
            pageSize: queryParams.page_size,
            total,
            showSizeChanger: true,
            pageSizeOptions: ['10', '20', '50', '100'],
            showQuickJumper: true,
            showTotal: (t) => `共 ${t} 条记录`,
          }}
        />
      </Card>

      {/* 新增/编辑抽屉 */}
      <DeviceFormDrawer
        open={formDrawerOpen}
        editingDevice={editingDevice}
        onClose={() => {
          setFormDrawerOpen(false);
          setEditingDevice(null);
        }}
        onSuccess={invalidateDevices}
      />

      {/* 设备详情档案与变更时间轴抽屉 */}
      <DeviceDetailDrawer
        device={detailDevice}
        onClose={() => setDetailDevice(null)}
      />

      {/* Excel 批量导入弹窗 */}
      <ExcelImportModal
        open={importModalOpen}
        onClose={() => setImportModalOpen(false)}
        onSuccess={invalidateDevices}
      />
    </div>
  );
}
