import { useMemo, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { useNavigate } from 'react-router-dom';
import {
  Button,
  Card,
  Col,
  Descriptions,
  Drawer,
  Empty,
  Progress,
  Row,
  Segmented,
  Space,
  Statistic,
  Table,
  Tag,
  Typography,
} from 'antd';
import type { ColumnsType } from 'antd/es/table';
import {
  CheckCircleOutlined,
  CloudServerOutlined,
  HistoryOutlined,
  ReloadOutlined,
  WarningOutlined,
} from '@ant-design/icons';
import type { EChartsOption } from 'echarts';
import dayjs from 'dayjs';
import { dashboardApi } from '@/api/dashboard';
import { BaseChart } from '@/components/Charts/BaseChart';
import type { AssetChangeLog, StatBucket } from '@/types/dashboard';

const DEVICE_TYPE_LABELS: Record<string, string> = {
  switch: '交换机',
  router: '路由器',
  firewall: '防火墙',
  wlc: '无线控制器',
  ap: '无线 AP',
  lb: '负载均衡',
};

const ASSET_STATUS_LABELS: Record<string, string> = {
  in_use: '在用',
  disabled: '停用',
  maintenance: '维修',
  scrapped: '报废',
};

const ONLINE_STATUS_LABELS: Record<string, string> = {
  online: '在线',
  offline: '离线',
  unknown: '未知',
};

const CHANGE_TYPE_META: Record<string, { label: string; color: string }> = {
  CREATE: { label: '新增入库', color: 'green' },
  UPDATE: { label: '信息变更', color: 'blue' },
  STATUS: { label: '状态变更', color: 'orange' },
  IMPORT: { label: '批量导入', color: 'purple' },
  DELETE: { label: '报废删除', color: 'red' },
};

function mapBuckets(buckets: StatBucket[] | undefined, labelMap?: Record<string, string>) {
  return (buckets || []).map((b) => ({
    name: labelMap?.[b.name] || b.name,
    value: b.count,
  }));
}

export default function DashboardPage() {
  const navigate = useNavigate();
  const [statusDim, setStatusDim] = useState<'asset' | 'online'>('asset');
  const [locationDim, setLocationDim] = useState<'site' | 'region'>('site');
  const [selectedLog, setSelectedLog] = useState<AssetChangeLog | null>(null);

  const overviewQuery = useQuery({
    queryKey: ['dashboard', 'overview'],
    queryFn: dashboardApi.getOverview,
  });

  const chartsQuery = useQuery({
    queryKey: ['dashboard', 'charts'],
    queryFn: dashboardApi.getCharts,
  });

  const changesQuery = useQuery({
    queryKey: ['dashboard', 'recent-changes'],
    queryFn: () => dashboardApi.getRecentChanges(10),
  });

  const overview = overviewQuery.data;
  const charts = chartsQuery.data;
  const recentChanges = changesQuery.data || [];

  const isRefreshing =
    overviewQuery.isFetching || chartsQuery.isFetching || changesQuery.isFetching;

  const handleRefreshAll = () => {
    void Promise.all([
      overviewQuery.refetch(),
      chartsQuery.refetch(),
      changesQuery.refetch(),
    ]);
  };

  // 1. 厂商占比环形饼图
  const vendorPieOption = useMemo<EChartsOption>(() => {
    const data = mapBuckets(charts?.by_vendor);
    return {
      tooltip: { trigger: 'item', formatter: '{b}: {c} 台 ({d}%)' },
      legend: { bottom: 0, type: 'scroll' },
      color: ['#1677ff', '#13c2c2', '#52c41a', '#722ed1', '#fa8c16', '#eb2f96'],
      series: [
        {
          name: '设备厂商',
          type: 'pie',
          radius: ['44%', '70%'],
          center: ['50%', '44%'],
          avoidLabelOverlap: true,
          itemStyle: { borderRadius: 6, borderColor: '#fff', borderWidth: 2 },
          label: { show: true, formatter: '{b}\n{d}%' },
          data,
        },
      ],
    };
  }, [charts?.by_vendor]);

  // 2. 设备类型分布柱状图
  const deviceTypeBarOption = useMemo<EChartsOption>(() => {
    const data = mapBuckets(charts?.by_device_type, DEVICE_TYPE_LABELS);
    return {
      tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } },
      grid: { left: 40, right: 20, top: 20, bottom: 36 },
      xAxis: {
        type: 'category',
        data: data.map((d) => d.name),
        axisTick: { alignWithLabel: true },
      },
      yAxis: { type: 'value', minInterval: 1 },
      series: [
        {
          name: '设备数量',
          type: 'bar',
          barMaxWidth: 42,
          itemStyle: { color: '#1677ff', borderRadius: [6, 6, 0, 0] },
          label: { show: true, position: 'top' },
          data: data.map((d) => d.value),
        },
      ],
    };
  }, [charts?.by_device_type]);

  // 3. 资产状态 / 在线状态分布图
  const statusBarOption = useMemo<EChartsOption>(() => {
    const raw = statusDim === 'asset' ? charts?.by_status : charts?.by_online_status;
    const labelMap = statusDim === 'asset' ? ASSET_STATUS_LABELS : ONLINE_STATUS_LABELS;
    const data = mapBuckets(raw, labelMap);
    const colorMap: Record<string, string> = {
      在用: '#52c41a',
      在线: '#52c41a',
      维修: '#faad14',
      停用: '#8c8c8c',
      离线: '#ff4d4f',
      报废: '#ff4d4f',
      未知: '#bfbfbf',
    };
    return {
      tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } },
      grid: { left: 68, right: 28, top: 16, bottom: 24 },
      xAxis: { type: 'value', minInterval: 1 },
      yAxis: { type: 'category', data: data.map((d) => d.name) },
      series: [
        {
          name: '数量',
          type: 'bar',
          barMaxWidth: 26,
          label: { show: true, position: 'right' },
          data: data.map((d) => ({
            value: d.value,
            itemStyle: {
              color: colorMap[d.name] || '#1677ff',
              borderRadius: [0, 6, 6, 0],
            },
          })),
        },
      ],
    };
  }, [charts?.by_status, charts?.by_online_status, statusDim]);

  // 4. 站点 / 区域分布柱状图
  const locationBarOption = useMemo<EChartsOption>(() => {
    const raw = locationDim === 'site' ? charts?.by_site : charts?.by_region;
    const data = mapBuckets(raw);
    return {
      tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } },
      grid: { left: 40, right: 20, top: 20, bottom: 42 },
      xAxis: {
        type: 'category',
        data: data.map((d) => d.name),
        axisLabel: { interval: 0, overflow: 'truncate', width: 90 },
      },
      yAxis: { type: 'value', minInterval: 1 },
      series: [
        {
          name: '设备数',
          type: 'bar',
          barMaxWidth: 38,
          itemStyle: { color: '#13c2c2', borderRadius: [6, 6, 0, 0] },
          label: { show: true, position: 'top' },
          data: data.map((d) => d.value),
        },
      ],
    };
  }, [charts?.by_site, charts?.by_region, locationDim]);

  // 5. 近 7 天资产变更趋势折线图
  const trendLineOption = useMemo<EChartsOption>(() => {
    const points = charts?.change_trend_7d || [];
    return {
      tooltip: { trigger: 'axis' },
      grid: { left: 40, right: 24, top: 24, bottom: 32 },
      xAxis: {
        type: 'category',
        boundaryGap: false,
        data: points.map((p) => dayjs(p.date).format('MM-DD')),
      },
      yAxis: { type: 'value', minInterval: 1 },
      series: [
        {
          name: '变更次数',
          type: 'line',
          smooth: true,
          symbol: 'circle',
          symbolSize: 8,
          itemStyle: { color: '#722ed1' },
          lineStyle: { width: 3, color: '#722ed1' },
          areaStyle: {
            color: {
              type: 'linear',
              x: 0,
              y: 0,
              x2: 0,
              y2: 1,
              colorStops: [
                { offset: 0, color: 'rgba(114, 46, 209, 0.28)' },
                { offset: 1, color: 'rgba(114, 46, 209, 0.02)' },
              ],
            },
          },
          data: points.map((p) => p.count),
        },
      ],
    };
  }, [charts?.change_trend_7d]);

  const changeColumns: ColumnsType<AssetChangeLog> = [
    {
      title: '变更时间',
      dataIndex: 'created_at',
      width: 168,
      render: (val: string) => dayjs(val).format('YYYY-MM-DD HH:mm:ss'),
    },
    {
      title: '设备名称',
      dataIndex: 'device_hostname',
      ellipsis: true,
      render: (val: string) => <Typography.Text strong>{val}</Typography.Text>,
    },
    {
      title: '管理 IP',
      dataIndex: 'device_ip',
      width: 135,
      render: (val: string) => <Typography.Text code>{val}</Typography.Text>,
    },
    {
      title: '变更类型',
      dataIndex: 'change_type',
      width: 105,
      render: (val: string) => {
        const meta = CHANGE_TYPE_META[val] || { label: val, color: 'default' };
        return <Tag color={meta.color}>{meta.label}</Tag>;
      },
    },
    {
      title: '变更字段',
      dataIndex: 'changed_fields',
      ellipsis: true,
      render: (fields: string[] | null) =>
        fields && fields.length > 0 ? (
          <Space size={4} wrap>
            {fields.slice(0, 3).map((f) => (
              <Tag key={f}>{f}</Tag>
            ))}
            {fields.length > 3 && <Tag>+{fields.length - 3}</Tag>}
          </Space>
        ) : (
          '-'
        ),
    },
    {
      title: '操作人',
      dataIndex: 'operator_name',
      width: 110,
    },
    {
      title: '变更原因',
      dataIndex: 'change_reason',
      ellipsis: true,
      render: (val: string | null) => val || '-',
    },
    {
      title: '操作',
      key: 'action',
      width: 80,
      render: (_, record) => (
        <Button type="link" size="small" onClick={() => setSelectedLog(record)}>
          快照
        </Button>
      ),
    },
  ];

  return (
    <Space direction="vertical" size={16} style={{ width: '100%' }}>
      {/* 顶部标题与刷新操作 */}
      <div
        style={{
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          flexWrap: 'wrap',
          gap: 12,
        }}
      >
        <div>
          <Typography.Title level={4} style={{ margin: 0 }}>
            网络资产统计仪表盘
          </Typography.Title>
          <Typography.Text type="secondary">
            实时汇总全网多厂商设备资产分布、在线状态、维保到期预警与近期变更动态
          </Typography.Text>
        </div>
        <Space>
          <Button onClick={() => navigate('/assets/devices')}>进入设备台账</Button>
          <Button
            type="primary"
            icon={<ReloadOutlined />}
            loading={isRefreshing}
            onClick={handleRefreshAll}
          >
            刷新数据
          </Button>
        </Space>
      </div>

      {/* 第一行：KPI 核心指标卡片 */}
      <Row gutter={[16, 16]}>
        <Col xs={24} sm={12} lg={6}>
          <Card hoverable loading={overviewQuery.isLoading}>
            <Statistic
              title="网络设备总数"
              value={overview?.total_devices ?? 0}
              suffix="台"
              prefix={<CloudServerOutlined style={{ color: '#1677ff' }} />}
            />
            <Space size={8} style={{ marginTop: 10 }}>
              <Tag color="green">在用 {overview?.in_use_devices ?? 0}</Tag>
              <Tag color="orange">维修 {overview?.maintenance_devices ?? 0}</Tag>
            </Space>
          </Card>
        </Col>

        <Col xs={24} sm={12} lg={6}>
          <Card hoverable loading={overviewQuery.isLoading}>
            <Statistic
              title="在线设备 / 在线率"
              value={overview?.online_devices ?? 0}
              suffix={`/ ${overview?.total_devices ?? 0} (${overview?.online_rate ?? 0}%)`}
              prefix={<CheckCircleOutlined style={{ color: '#52c41a' }} />}
            />
            <Progress
              percent={overview?.online_rate ?? 0}
              size="small"
              status={
                (overview?.online_rate ?? 0) >= 90
                  ? 'success'
                  : (overview?.online_rate ?? 0) >= 60
                    ? 'normal'
                    : 'exception'
              }
              style={{ marginTop: 8, marginBottom: 0 }}
            />
          </Card>
        </Col>

        <Col xs={24} sm={12} lg={6}>
          <Card hoverable loading={overviewQuery.isLoading}>
            <Statistic
              title="30 天内维保到期预警"
              value={overview?.warranty_expiring_30d ?? 0}
              suffix="台"
              valueStyle={{
                color: (overview?.warranty_expiring_30d ?? 0) > 0 ? '#fa541c' : '#52c41a',
              }}
              prefix={<WarningOutlined />}
            />
            <Typography.Text type="secondary" style={{ display: 'block', marginTop: 10, fontSize: 12 }}>
              离线设备 {overview?.offline_devices ?? 0} 台 · 未知状态 {overview?.unknown_devices ?? 0} 台
            </Typography.Text>
          </Card>
        </Col>

        <Col xs={24} sm={12} lg={6}>
          <Card hoverable loading={overviewQuery.isLoading}>
            <Statistic
              title="近 7 天资产变更"
              value={overview?.recent_changes_7d ?? 0}
              suffix="次"
              prefix={<HistoryOutlined style={{ color: '#722ed1' }} />}
            />
            <Typography.Text type="secondary" style={{ display: 'block', marginTop: 10, fontSize: 12 }}>
              包含手工增删改与 Excel 批量导入记录
            </Typography.Text>
          </Card>
        </Col>
      </Row>

      {/* 第二行：厂商占比饼图 + 设备类型柱状图 */}
      <Row gutter={[16, 16]}>
        <Col xs={24} lg={10}>
          <Card title="设备厂商分布占比">
            {charts && charts.by_vendor.length > 0 ? (
              <BaseChart option={vendorPieOption} height={310} loading={chartsQuery.isLoading} />
            ) : (
              <Empty description="暂无厂商分布数据" style={{ padding: '64px 0' }} />
            )}
          </Card>
        </Col>

        <Col xs={24} lg={14}>
          <Card title="设备类型数量分布">
            {charts && charts.by_device_type.length > 0 ? (
              <BaseChart option={deviceTypeBarOption} height={310} loading={chartsQuery.isLoading} />
            ) : (
              <Empty description="暂无设备类型数据" style={{ padding: '64px 0' }} />
            )}
          </Card>
        </Col>
      </Row>

      {/* 第三行：状态分布 + 站点/区域分布 */}
      <Row gutter={[16, 16]}>
        <Col xs={24} lg={10}>
          <Card
            title="设备运行与资产状态分布"
            extra={
              <Segmented
                size="small"
                value={statusDim}
                onChange={(v) => setStatusDim(v as 'asset' | 'online')}
                options={[
                  { label: '资产状态', value: 'asset' },
                  { label: '在线状态', value: 'online' },
                ]}
              />
            }
          >
            <BaseChart option={statusBarOption} height={270} loading={chartsQuery.isLoading} />
          </Card>
        </Col>

        <Col xs={24} lg={14}>
          <Card
            title="物理站点与区域分布"
            extra={
              <Segmented
                size="small"
                value={locationDim}
                onChange={(v) => setLocationDim(v as 'site' | 'region')}
                options={[
                  { label: '按站点', value: 'site' },
                  { label: '按区域', value: 'region' },
                ]}
              />
            }
          >
            <BaseChart option={locationBarOption} height={270} loading={chartsQuery.isLoading} />
          </Card>
        </Col>
      </Row>

      {/* 第四行：近 7 天变更趋势折线图 */}
      <Card title="近 7 天资产变更趋势">
        <BaseChart option={trendLineOption} height={240} loading={chartsQuery.isLoading} />
      </Card>

      {/* 第五行：近期资产变更动态列表 */}
      <Card
        title="近期资产变更动态"
        extra={
          <Button type="link" onClick={() => navigate('/assets/change-history')}>
            查看全部变更记录
          </Button>
        }
      >
        <Table<AssetChangeLog>
          rowKey="id"
          size="small"
          loading={changesQuery.isLoading}
          columns={changeColumns}
          dataSource={recentChanges}
          pagination={false}
          scroll={{ x: 860 }}
          locale={{ emptyText: '暂无资产变更记录' }}
        />
      </Card>

      {/* 变更快照抽屉 */}
      <Drawer
        title="资产变更快照详情"
        width={620}
        open={Boolean(selectedLog)}
        onClose={() => setSelectedLog(null)}
      >
        {selectedLog && (
          <Space direction="vertical" size={16} style={{ width: '100%' }}>
            <Descriptions bordered size="small" column={2}>
              <Descriptions.Item label="设备名称">{selectedLog.device_hostname}</Descriptions.Item>
              <Descriptions.Item label="管理 IP">{selectedLog.device_ip}</Descriptions.Item>
              <Descriptions.Item label="变更类型">
                <Tag color={CHANGE_TYPE_META[selectedLog.change_type]?.color || 'default'}>
                  {CHANGE_TYPE_META[selectedLog.change_type]?.label || selectedLog.change_type}
                </Tag>
              </Descriptions.Item>
              <Descriptions.Item label="操作人">{selectedLog.operator_name}</Descriptions.Item>
              <Descriptions.Item label="变更时间" span={2}>
                {dayjs(selectedLog.created_at).format('YYYY-MM-DD HH:mm:ss')}
              </Descriptions.Item>
              <Descriptions.Item label="变更原因" span={2}>
                {selectedLog.change_reason || '-'}
              </Descriptions.Item>
            </Descriptions>

            <Card size="small" title="变更前数据 (Before)">
              <pre
                style={{
                  margin: 0,
                  maxHeight: 220,
                  overflow: 'auto',
                  fontSize: 12,
                  background: '#fafafa',
                  padding: 12,
                  borderRadius: 6,
                }}
              >
                {selectedLog.before_data
                  ? JSON.stringify(selectedLog.before_data, null, 2)
                  : '（新增入库，无变更前数据）'}
              </pre>
            </Card>

            <Card size="small" title="变更后数据 (After)">
              <pre
                style={{
                  margin: 0,
                  maxHeight: 220,
                  overflow: 'auto',
                  fontSize: 12,
                  background: '#f6ffed',
                  padding: 12,
                  borderRadius: 6,
                }}
              >
                {selectedLog.after_data
                  ? JSON.stringify(selectedLog.after_data, null, 2)
                  : '（无数据）'}
              </pre>
            </Card>
          </Space>
        )}
      </Drawer>
    </Space>
  );
}
