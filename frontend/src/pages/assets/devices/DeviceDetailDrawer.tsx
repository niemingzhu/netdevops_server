import { useQuery } from '@tanstack/react-query';
import { Descriptions, Drawer, Empty, Space, Tabs, Tag, Timeline, Typography } from 'antd';
import dayjs from 'dayjs';
import { devicesApi } from '@/api/devices';
import { useDict } from '@/hooks/useDict';
import { usePermission } from '@/hooks/usePermission';
import type { NetworkDevice } from '@/types/device';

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

export function DeviceDetailDrawer({ device, onClose }: DeviceDetailDrawerProps) {
  const { hasPermission } = usePermission();
  const canReadLogs = hasPermission('log:read');

  const vendorDict = useDict('vendor');
  const typeDict = useDict('device_type');
  const roleDict = useDict('device_role');
  const statusDict = useDict('asset_status');
  const onlineDict = useDict('online_status');

  const logsQuery = useQuery({
    queryKey: ['device', 'change-logs', device?.id],
    queryFn: () => devicesApi.listChangeLogs(device!.id, 1, 30),
    enabled: Boolean(device) && canReadLogs,
  });

  return (
    <Drawer
      title={device ? `设备详情档案 — ${device.hostname}` : '设备详情'}
      open={Boolean(device)}
      onClose={onClose}
      width={720}
      destroyOnClose
    >
      {device && (
        <Tabs
          items={[
            {
              key: 'profile',
              label: '资产档案',
              children: (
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
                  <Descriptions.Item label="在线状态">
                    <Tag color={onlineDict.colorMap[device.online_status]}>
                      {onlineDict.labelMap[device.online_status] || device.online_status}
                    </Tag>
                  </Descriptions.Item>
                  <Descriptions.Item label="管理协议/端口">
                    {device.management_protocol} / {device.management_port}
                  </Descriptions.Item>
                  <Descriptions.Item label="乐观锁版本">v{device.version}</Descriptions.Item>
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
                  <Descriptions.Item label="更新时间">
                    {dayjs(device.updated_at).format('YYYY-MM-DD HH:mm:ss')}
                  </Descriptions.Item>
                  <Descriptions.Item label="设备描述" span={2}>
                    {device.description || '-'}
                  </Descriptions.Item>
                </Descriptions>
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
