import { useMemo, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import {
  Alert,
  Card,
  Col,
  DatePicker,
  Descriptions,
  Drawer,
  Empty,
  Progress,
  Radio,
  Row,
  Space,
  Statistic,
  Tabs,
  Tag,
  Timeline,
  Typography,
} from 'antd';
import type { EChartsOption } from 'echarts';
import dayjs, { type Dayjs } from 'dayjs';
import { deviceCollectionApi } from '@/api/deviceCollection';
import { devicesApi } from '@/api/devices';
import { BaseChart } from '@/components/Charts/BaseChart';
import { useDict } from '@/hooks/useDict';
import { usePermission } from '@/hooks/usePermission';
import type { NetworkDevice } from '@/types/device';
import { getMetricColor } from '@/types/deviceCollection';

const { RangePicker } = DatePicker;

interface DeviceDetailDrawerProps {
  device: NetworkDevice | null;
  onClose: () => void;
}

const CHANGE_TYPE_COLOR: Record<string, string> = {
  CREATE: 'green',
  UPDATE: 'blue',
  STATUS: 'orange',
  IMPORT: 'purple',
  DELETE: 'red',
};

const COLLECTION_STATUS_META: Record<string, { label: string; color: string }> = {
  success: { label: '采集成功', color: 'success' },
  partial: { label: '部分成功', color: 'warning' },
  failed: { label: '采集失败', color: 'error' },
  never: { label: '尚未采集', color: 'default' },
};

type RangePreset = '1h' | '6h' | '24h' | '7d' | 'custom';

export function DeviceDetailDrawer({ device, onClose }: DeviceDetailDrawerProps) {
  const { hasPermission } = usePermission();
  const canReadLogs = hasPermission('log:read');
  const canReadMetrics = hasPermission('device_collection:read');

  const vendorDict = useDict('vendor');
  const typeDict = useDict('device_type');
  const roleDict = useDict('device_role');
  const statusDict = useDict('asset_status');
  const onlineDict = useDict('online_status');

  const [rangePreset, setRangePreset] = useState<RangePreset>('24h');
  const [customRange, setCustomRange] = useState<[Dayjs, Dayjs] | null>(null);

  const timeWindow = useMemo(() => {
    const now = dayjs();
    if (rangePreset === 'custom' && customRange) {
      return {
        start_time: customRange[0].toISOString(),
        end_time: customRange[1].toISOString(),
      };
    }
    const hoursMap: Record<Exclude<RangePreset, 'custom'>, number> = {
      '1h': 1,
      '6h': 6,
      '24h': 24,
      '7d': 24 * 7,
    };
    const hours = rangePreset === 'custom' ? 24 : hoursMap[rangePreset];
    return {
      start_time: now.subtract(hours, 'hour').toISOString(),
      end_time: now.toISOString(),
    };
  }, [rangePreset, customRange]);

  const logsQuery = useQuery({
    queryKey: ['device', 'change-logs', device?.id],
    queryFn: () => devicesApi.listChangeLogs(device!.id, 1, 30),
    enabled: Boolean(device) && canReadLogs,
  });

  const metricsQuery = useQuery({
    queryKey: ['device', 'metrics', device?.id, timeWindow.start_time, timeWindow.end_time],
    queryFn: () =>
      deviceCollectionApi.getDeviceHistory(device!.id, {
        start_time: timeWindow.start_time,
        end_time: timeWindow.end_time,
        page: 1,
        page_size: 200,
      }),
    enabled: Boolean(device) && canReadMetrics,
  });

  const metricChartOption = useMemo<EChartsOption>(() => {
    const rawItems = [...(metricsQuery.data?.items || [])].reverse();
    const labels = rawItems.map((m) => dayjs(m.collected_at).format('MM-DD HH:mm'));
    const cpuSeries = rawItems.map((m) => m.cpu_usage);
    const memSeries = rawItems.map((m) => m.memory_usage);

    return {
      tooltip: { trigger: 'axis' },
      legend: { data: ['CPU 使用率 (%)', '内存使用率 (%)'], top: 0 },
      grid: { left: 45, right: 20, top: 36, bottom: 32 },
      xAxis: { type: 'category', data: labels, boundaryGap: false },
      yAxis: { type: 'value', min: 0, max: 100, axisLabel: { formatter: '{value}%' } },
      series: [
        {
          name: 'CPU 使用率 (%)',
          type: 'line',
          smooth: true,
          connectNulls: false,
          data: cpuSeries,
          itemStyle: { color: '#1677ff' },
          areaStyle: { color: 'rgba(22, 119, 255, 0.08)' },
        },
        {
          name: '内存使用率 (%)',
          type: 'line',
          smooth: true,
          connectNulls: false,
          data: memSeries,
          itemStyle: { color: '#52c41a' },
          areaStyle: { color: 'rgba(82, 196, 26, 0.08)' },
        },
      ],
    };
  }, [metricsQuery.data]);

  const colMeta =
    COLLECTION_STATUS_META[device?.collection_status || 'never'] || COLLECTION_STATUS_META.never;

  return (
    <Drawer
      title={device ? `设备详情档案 — ${device.hostname}` : '设备详情'}
      open={Boolean(device)}
      onClose={onClose}
      width={780}
      destroyOnClose
    >
      {device && (
        <Tabs
          items={[
            {
              key: 'profile',
              label: '资产档案与运行状态',
              children: (
                <Space direction="vertical" size={16} style={{ width: '100%' }}>
                  {/* 运行状态概览区 */}
                  <Card size="small" title="实时运行与采集状态">
                    <Row gutter={[16, 12]} align="middle">
                      <Col xs={12} sm={6}>
                        <Statistic
                          title="CPU 使用率"
                          value={
                            device.cpu_usage !== null && device.cpu_usage !== undefined
                              ? Number(device.cpu_usage.toFixed(1))
                              : '--'
                          }
                          suffix={device.cpu_usage !== null && device.cpu_usage !== undefined ? '%' : ''}
                          valueStyle={{
                            fontSize: 20,
                            color: getMetricColor(device.cpu_usage),
                          }}
                        />
                        {device.cpu_usage !== null && device.cpu_usage !== undefined && (
                          <Progress
                            percent={device.cpu_usage}
                            size="small"
                            showInfo={false}
                            strokeColor={getMetricColor(device.cpu_usage)}
                          />
                        )}
                      </Col>
                      <Col xs={12} sm={6}>
                        <Statistic
                          title="内存使用率"
                          value={
                            device.memory_usage !== null && device.memory_usage !== undefined
                              ? Number(device.memory_usage.toFixed(1))
                              : '--'
                          }
                          suffix={
                            device.memory_usage !== null && device.memory_usage !== undefined ? '%' : ''
                          }
                          valueStyle={{
                            fontSize: 20,
                            color: getMetricColor(device.memory_usage),
                          }}
                        />
                        {device.memory_usage !== null && device.memory_usage !== undefined && (
                          <Progress
                            percent={device.memory_usage}
                            size="small"
                            showInfo={false}
                            strokeColor={getMetricColor(device.memory_usage)}
                          />
                        )}
                      </Col>
                      <Col xs={12} sm={6}>
                        <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                          在线状态
                        </Typography.Text>
                        <div style={{ marginTop: 6 }}>
                          <Tag color={onlineDict.colorMap[device.online_status]}>
                            {onlineDict.labelMap[device.online_status] || device.online_status}
                          </Tag>
                        </div>
                      </Col>
                      <Col xs={12} sm={6}>
                        <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                          最近采集结果
                        </Typography.Text>
                        <div style={{ marginTop: 6 }}>
                          <Tag color={colMeta.color}>{colMeta.label}</Tag>
                        </div>
                      </Col>
                    </Row>

                    <Descriptions size="small" column={2} style={{ marginTop: 12 }}>
                      <Descriptions.Item label="最近采集时间">
                        {device.last_collection_at
                          ? dayjs(device.last_collection_at).format('YYYY-MM-DD HH:mm:ss')
                          : '--'}
                      </Descriptions.Item>
                      <Descriptions.Item label="最近在线时间">
                        {device.last_seen_at
                          ? dayjs(device.last_seen_at).format('YYYY-MM-DD HH:mm:ss')
                          : '--'}
                      </Descriptions.Item>
                    </Descriptions>

                    {device.collection_error && (
                      <Alert
                        type="error"
                        showIcon
                        style={{ marginTop: 8 }}
                        message="最近采集失败原因"
                        description={device.collection_error}
                      />
                    )}
                  </Card>

                  {/* 资产基础档案 */}
                  <Descriptions bordered size="small" column={2}>
                    <Descriptions.Item label="设备名称">{device.hostname}</Descriptions.Item>
                    <Descriptions.Item label="管理 IP">
                      <Typography.Text code>{device.management_ip}</Typography.Text>
                    </Descriptions.Item>
                    <Descriptions.Item label="设备厂商">
                      <Tag color={vendorDict.colorMap[device.vendor]}>
                        {vendorDict.labelMap[device.vendor] || device.vendor}
                      </Tag>
                    </Descriptions.Item>
                    <Descriptions.Item label="设备型号">{device.model}</Descriptions.Item>
                    <Descriptions.Item label="设备类型">
                      {typeDict.labelMap[device.device_type] || device.device_type}
                    </Descriptions.Item>
                    <Descriptions.Item label="设备角色">
                      {device.device_role
                        ? roleDict.labelMap[device.device_role] || device.device_role
                        : '-'}
                    </Descriptions.Item>
                    <Descriptions.Item label="序列号 (SN)">
                      {device.serial_number || '-'}
                    </Descriptions.Item>
                    <Descriptions.Item label="自动化驱动">
                      {device.automation_platform || '-'}
                    </Descriptions.Item>
                    <Descriptions.Item label="资产状态">
                      <Tag color={statusDict.colorMap[device.status]}>
                        {statusDict.labelMap[device.status] || device.status}
                      </Tag>
                    </Descriptions.Item>
                    <Descriptions.Item label="管理协议/端口">
                      {device.management_protocol} / {device.management_port}
                    </Descriptions.Item>
                    <Descriptions.Item label="软件版本" span={2}>
                      {device.software_version || '-'}
                    </Descriptions.Item>
                    <Descriptions.Item label="硬件版本" span={2}>
                      {device.hardware_version || '-'}
                    </Descriptions.Item>
                    <Descriptions.Item label="站点 / 区域">
                      {[device.site, device.region].filter(Boolean).join(' / ') || '-'}
                    </Descriptions.Item>
                    <Descriptions.Item label="建筑 / 机房">
                      {[device.building, device.room].filter(Boolean).join(' / ') || '-'}
                    </Descriptions.Item>
                    <Descriptions.Item label="机柜 / U 位">
                      {[device.rack, device.rack_position].filter(Boolean).join(' / ') || '-'}
                    </Descriptions.Item>
                    <Descriptions.Item label="归属部门 / 责任人">
                      {[device.department, device.responsible_person].filter(Boolean).join(' / ') || '-'}
                    </Descriptions.Item>
                    <Descriptions.Item label="采购日期">
                      {device.purchase_date || '-'}
                    </Descriptions.Item>
                    <Descriptions.Item label="保修到期日期">
                      {device.warranty_expiry_date || '-'}
                    </Descriptions.Item>
                    <Descriptions.Item label="创建时间">
                      {dayjs(device.created_at).format('YYYY-MM-DD HH:mm:ss')}
                    </Descriptions.Item>
                    <Descriptions.Item label="资产更新时间">
                      {dayjs(device.updated_at).format('YYYY-MM-DD HH:mm:ss')} (v{device.version})
                    </Descriptions.Item>
                    <Descriptions.Item label="设备描述" span={2}>
                      {device.description || '-'}
                    </Descriptions.Item>
                  </Descriptions>
                </Space>
              ),
            },
            {
              key: 'metrics',
              label: `运行指标历史 (${metricsQuery.data?.total ?? 0})`,
              children: !canReadMetrics ? (
                <Empty description="当前账号无查看采集指标历史权限 (device_collection:read)" />
              ) : (
                <Space direction="vertical" size={14} style={{ width: '100%' }}>
                  <Space wrap>
                    <Radio.Group
                      size="small"
                      value={rangePreset}
                      onChange={(e) => setRangePreset(e.target.value)}
                      optionType="button"
                      options={[
                        { label: '近 1 小时', value: '1h' },
                        { label: '近 6 小时', value: '6h' },
                        { label: '近 24 小时', value: '24h' },
                        { label: '近 7 天', value: '7d' },
                        { label: '自定义', value: 'custom' },
                      ]}
                    />
                    {rangePreset === 'custom' && (
                      <RangePicker
                        size="small"
                        showTime
                        value={customRange}
                        onChange={(vals) =>
                          setCustomRange(vals && vals[0] && vals[1] ? [vals[0], vals[1]] : null)
                        }
                      />
                    )}
                  </Space>

                  {(metricsQuery.data?.items || []).length === 0 ? (
                    <Empty description="选定时间范围内暂无性能采集记录" />
                  ) : (
                    <>
                      <Card size="small" title="CPU 与内存使用率趋势">
                        <BaseChart option={metricChartOption} height={260} />
                      </Card>
                      <Card size="small" title="近期采集点位与在线状态">
                        <Timeline
                          items={(metricsQuery.data?.items || []).slice(0, 12).map((pt) => ({
                            color:
                              pt.online_status === 'online'
                                ? 'green'
                                : pt.online_status === 'offline'
                                  ? 'red'
                                  : 'gray',
                            children: (
                              <Space size={8} wrap>
                                <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                                  {dayjs(pt.collected_at).format('YYYY-MM-DD HH:mm:ss')}
                                </Typography.Text>
                                <Tag color={onlineDict.colorMap[pt.online_status]}>
                                  {onlineDict.labelMap[pt.online_status] || pt.online_status}
                                </Tag>
                                <Tag>{pt.collection_method}</Tag>
                                <span>
                                  CPU:{' '}
                                  {pt.cpu_usage !== null && pt.cpu_usage !== undefined
                                    ? `${pt.cpu_usage}%`
                                    : '--'}
                                </span>
                                <span>
                                  内存:{' '}
                                  {pt.memory_usage !== null && pt.memory_usage !== undefined
                                    ? `${pt.memory_usage}%`
                                    : '--'}
                                </span>
                              </Space>
                            ),
                          }))}
                        />
                      </Card>
                    </>
                  )}
                </Space>
              ),
            },
            {
              key: 'history',
              label: `变更时间轴 (${logsQuery.data?.total ?? 0})`,
              children: !canReadLogs ? (
                <Empty description="当前账号无查看资产变更记录权限 (log:read)" />
              ) : (logsQuery.data?.items || []).length === 0 ? (
                <Empty description="暂无变更记录" />
              ) : (
                <Timeline
                  style={{ marginTop: 12 }}
                  items={(logsQuery.data?.items || []).map((log) => ({
                    color: CHANGE_TYPE_COLOR[log.change_type] || 'gray',
                    children: (
                      <Space direction="vertical" size={4} style={{ width: '100%' }}>
                        <Space wrap>
                          <Tag color={CHANGE_TYPE_COLOR[log.change_type] || 'default'}>
                            {log.change_type}
                          </Tag>
                          <Typography.Text strong>{log.operator_name}</Typography.Text>
                          <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                            {dayjs(log.created_at).format('YYYY-MM-DD HH:mm:ss')}
                          </Typography.Text>
                        </Space>
                        {log.change_reason && (
                          <Typography.Text type="secondary">
                            原因：{log.change_reason}
                          </Typography.Text>
                        )}
                        {log.changed_fields && log.changed_fields.length > 0 && (
                          <Space size={4} wrap>
                            {log.changed_fields.map((f) => (
                              <Tag key={f} style={{ fontSize: 11 }}>
                                {f}
                              </Tag>
                            ))}
                          </Space>
                        )}
                      </Space>
                    ),
                  }))}
                />
              ),
            },
          ]}
        />
      )}
    </Drawer>
  );
}
