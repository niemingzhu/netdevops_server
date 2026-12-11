import { useEffect } from 'react';
import { useMutation, useQuery } from '@tanstack/react-query';
import {
  Alert,
  Button,
  Col,
  DatePicker,
  Divider,
  Drawer,
  Form,
  Input,
  InputNumber,
  Row,
  Select,
  Space,
  message,
} from 'antd';
import type { AxiosError } from 'axios';
import dayjs, { type Dayjs } from 'dayjs';
import { devicesApi, lookupApi } from '@/api/devices';
import { useDict } from '@/hooks/useDict';
import { usePermission } from '@/hooks/usePermission';
import type { ApiResponse } from '@/types/api';
import type { NetworkDevice, NetworkDeviceCreate, NetworkDeviceUpdate } from '@/types/device';

interface DeviceFormDrawerProps {
  open: boolean;
  editingDevice: NetworkDevice | null;
  onClose: () => void;
  onSuccess: () => void;
}

interface DeviceFormValues extends Omit<NetworkDeviceCreate, 'purchase_date' | 'warranty_expiry_date'> {
  purchase_date?: Dayjs | null;
  warranty_expiry_date?: Dayjs | null;
}

const IPV4_OR_IPV6_REGEX =
  /^(?:(?:\d{1,3}\.){3}\d{1,3}|(?:[0-9a-fA-F]{0,4}:){2,7}[0-9a-fA-F]{0,4})$/;

export function DeviceFormDrawer({
  open,
  editingDevice,
  onClose,
  onSuccess,
}: DeviceFormDrawerProps) {
  const [form] = Form.useForm<DeviceFormValues>();
  const { hasPermission } = usePermission();

  const vendorDict = useDict('vendor');
  const typeDict = useDict('device_type');
  const roleDict = useDict('device_role');
  const statusDict = useDict('asset_status');
  const onlineDict = useDict('online_status');
  const protoDict = useDict('mgmt_protocol');

  const sitesQuery = useQuery({
    queryKey: ['lookup', 'sites'],
    queryFn: lookupApi.listSites,
    enabled: open,
    staleTime: 60_000,
  });

  const deptsQuery = useQuery({
    queryKey: ['lookup', 'departments'],
    queryFn: lookupApi.listDepartments,
    enabled: open,
    staleTime: 60_000,
  });

  const canManageCred = hasPermission('credential:manage');
  const credsQuery = useQuery({
    queryKey: ['lookup', 'credentials'],
    queryFn: lookupApi.listCredentials,
    enabled: open && canManageCred,
    staleTime: 60_000,
  });

  useEffect(() => {
    if (!open) return;
    if (editingDevice) {
      form.setFieldsValue({
        hostname: editingDevice.hostname,
        management_ip: editingDevice.management_ip,
        vendor: editingDevice.vendor,
        model: editingDevice.model,
        device_type: editingDevice.device_type,
        device_role: editingDevice.device_role,
        site_id: editingDevice.site_id,
        site: editingDevice.site,
        region: editingDevice.region,
        building: editingDevice.building,
        room: editingDevice.room,
        rack: editingDevice.rack,
        rack_position: editingDevice.rack_position,
        serial_number: editingDevice.serial_number,
        software_version: editingDevice.software_version,
        hardware_version: editingDevice.hardware_version,
        management_protocol: editingDevice.management_protocol,
        management_port: editingDevice.management_port,
        automation_platform: editingDevice.automation_platform,
        credential_id: editingDevice.credential_id,
        status: editingDevice.status,
        online_status: editingDevice.online_status,
        purchase_date: editingDevice.purchase_date ? dayjs(editingDevice.purchase_date) : null,
        warranty_expiry_date: editingDevice.warranty_expiry_date
          ? dayjs(editingDevice.warranty_expiry_date)
          : null,
        responsible_person: editingDevice.responsible_person,
        department_id: editingDevice.department_id,
        department: editingDevice.department,
        description: editingDevice.description,
        change_reason: '',
      });
    } else {
      form.resetFields();
      form.setFieldsValue({
        management_protocol: 'SSH',
        management_port: 22,
        status: 'in_use',
        online_status: 'unknown',
      });
    }
  }, [open, editingDevice, form]);

  const createMutation = useMutation({
    mutationFn: (payload: NetworkDeviceCreate) => devicesApi.create(payload),
    onSuccess: () => {
      message.success('设备新增成功');
      onSuccess();
      onClose();
    },
  });

  const updateMutation = useMutation({
    mutationFn: ({ id, payload }: { id: number; payload: NetworkDeviceUpdate }) =>
      devicesApi.update(id, payload),
    onSuccess: () => {
      message.success('设备更新成功');
      onSuccess();
      onClose();
    },
    onError: (err: AxiosError<ApiResponse<unknown>>) => {
      if (err.response?.status === 409) {
        message.warning('检测到并发修改或唯一键冲突，请刷新台账获取最新版本后重试');
      }
    },
  });

  const submitting = createMutation.isPending || updateMutation.isPending;

  const handleVendorChange = (vendorCode: string) => {
    const matched = vendorDict.options.find((o) => o.value === vendorCode);
    const defaultPlatform = matched?.extraMeta?.default_platform as string | undefined;
    if (defaultPlatform && !form.getFieldValue('automation_platform')) {
      form.setFieldValue('automation_platform', defaultPlatform);
    }
  };

  const handleProtocolChange = (protoCode: string) => {
    const matched = protoDict.options.find((o) => o.value === protoCode);
    const defaultPort = matched?.extraMeta?.default_port as number | undefined;
    if (defaultPort) {
      form.setFieldValue('management_port', defaultPort);
    }
  };

  const handleSiteSelect = (siteId: number | undefined) => {
    if (!siteId) return;
    const siteObj = sitesQuery.data?.items.find((s) => s.id === siteId);
    if (siteObj) {
      form.setFieldsValue({
        site: siteObj.name,
        region: siteObj.region || form.getFieldValue('region'),
      });
    }
  };

  const handleDeptSelect = (deptId: number | undefined) => {
    if (!deptId) return;
    const deptObj = deptsQuery.data?.items.find((d) => d.id === deptId);
    if (deptObj) {
      form.setFieldValue('department', deptObj.name);
    }
  };

  const handleSubmit = async () => {
    const values = await form.validateFields();
    const basePayload: NetworkDeviceCreate = {
      ...values,
      purchase_date: values.purchase_date ? values.purchase_date.format('YYYY-MM-DD') : null,
      warranty_expiry_date: values.warranty_expiry_date
        ? values.warranty_expiry_date.format('YYYY-MM-DD')
        : null,
      change_reason: values.change_reason?.trim() || undefined,
    };

    if (editingDevice) {
      updateMutation.mutate({
        id: editingDevice.id,
        payload: {
          ...basePayload,
          version: editingDevice.version,
        },
      });
    } else {
      createMutation.mutate(basePayload);
    }
  };

  return (
    <Drawer
      title={editingDevice ? `编辑网络设备 — ${editingDevice.hostname}` : '新增网络设备'}
      open={open}
      onClose={onClose}
      width={760}
      destroyOnClose
      extra={
        <Space>
          <Button onClick={onClose}>取消</Button>
          <Button type="primary" loading={submitting} onClick={handleSubmit}>
            {editingDevice ? '保存修改' : '确认新增'}
          </Button>
        </Space>
      }
    >
      {editingDevice && (
        <Alert
          type="info"
          showIcon
          style={{ marginBottom: 16 }}
          message={`当前乐观锁版本：v${editingDevice.version}（提交时自动校验并发冲突，并生成字段级变更记录）`}
        />
      )}

      <Form<DeviceFormValues> form={form} layout="vertical">
        <Divider titlePlacement="start" style={{ marginTop: 0 }}>
          基础资产信息
        </Divider>
        <Row gutter={16}>
          <Col span={12}>
            <Form.Item
              name="hostname"
              label="设备名称 (Hostname)"
              rules={[{ required: true, message: '请输入设备名称' }]}
            >
              <Input placeholder="如：GZ-HQ-CORE-SW01" maxLength={128} />
            </Form.Item>
          </Col>
          <Col span={12}>
            <Form.Item
              name="management_ip"
              label="管理 IP"
              rules={[
                { required: true, message: '请输入管理 IP' },
                { pattern: IPV4_OR_IPV6_REGEX, message: '请输入合法的 IPv4 或 IPv6 地址' },
              ]}
            >
              <Input placeholder="如：10.10.0.1" maxLength={45} />
            </Form.Item>
          </Col>

          <Col span={8}>
            <Form.Item
              name="vendor"
              label="设备厂商"
              rules={[{ required: true, message: '请选择设备厂商' }]}
            >
              <Select
                placeholder="选择厂商"
                options={vendorDict.options}
                onChange={handleVendorChange}
                showSearch
              />
            </Form.Item>
          </Col>
          <Col span={8}>
            <Form.Item
              name="model"
              label="设备型号"
              rules={[{ required: true, message: '请输入设备型号' }]}
            >
              <Input placeholder="如：S5735-L48T4S-A1" maxLength={100} />
            </Form.Item>
          </Col>
          <Col span={8}>
            <Form.Item
              name="device_type"
              label="设备类型"
              rules={[{ required: true, message: '请选择设备类型' }]}
            >
              <Select placeholder="选择类型" options={typeDict.options} />
            </Form.Item>
          </Col>

          <Col span={8}>
            <Form.Item name="device_role" label="设备角色">
              <Select placeholder="选择角色" options={roleDict.options} allowClear />
            </Form.Item>
          </Col>
          <Col span={8}>
            <Form.Item name="serial_number" label="设备序列号 (SN)">
              <Input placeholder="硬件出厂唯一序列号" maxLength={100} />
            </Form.Item>
          </Col>
          <Col span={8}>
            <Form.Item name="automation_platform" label="自动化平台驱动">
              <Input placeholder="如：huawei / hp_comware" maxLength={32} />
            </Form.Item>
          </Col>
        </Row>

        <Divider titlePlacement="start">物理位置</Divider>
        <Row gutter={16}>
          <Col span={8}>
            <Form.Item name="site_id" label="所属站点 (主数据)">
              <Select
                placeholder="选择站点"
                allowClear
                showSearch
                optionFilterProp="label"
                onChange={handleSiteSelect}
                options={(sitesQuery.data?.items || []).map((s) => ({
                  label: `${s.name} (${s.code})`,
                  value: s.id,
                }))}
              />
            </Form.Item>
          </Col>
          <Col span={8}>
            <Form.Item name="site" label="站点名称">
              <Input placeholder="自动同步或手动填写" maxLength={64} />
            </Form.Item>
          </Col>
          <Col span={8}>
            <Form.Item name="region" label="所属区域">
              <Input placeholder="如：华南区" maxLength={64} />
            </Form.Item>
          </Col>

          <Col span={6}>
            <Form.Item name="building" label="所属建筑">
              <Input placeholder="如：A座" maxLength={64} />
            </Form.Item>
          </Col>
          <Col span={6}>
            <Form.Item name="room" label="所属机房">
              <Input placeholder="如：3F核心机房" maxLength={64} />
            </Form.Item>
          </Col>
          <Col span={6}>
            <Form.Item name="rack" label="所属机柜">
              <Input placeholder="如：A01" maxLength={32} />
            </Form.Item>
          </Col>
          <Col span={6}>
            <Form.Item name="rack_position" label="机柜 U 位">
              <Input placeholder="如：U10-U12" maxLength={32} />
            </Form.Item>
          </Col>
        </Row>

        <Divider titlePlacement="start">管理协议与版本</Divider>
        <Row gutter={16}>
          <Col span={8}>
            <Form.Item name="management_protocol" label="管理协议">
              <Select options={protoDict.options} onChange={handleProtocolChange} />
            </Form.Item>
          </Col>
          <Col span={8}>
            <Form.Item name="management_port" label="管理端口">
              <InputNumber min={1} max={65535} style={{ width: '100%' }} />
            </Form.Item>
          </Col>
          <Col span={8}>
            <Form.Item name="credential_id" label="绑定加密凭据">
              <Select
                placeholder={canManageCred ? '选择加密凭据模板' : '无凭据管理权限'}
                disabled={!canManageCred}
                allowClear
                options={(credsQuery.data?.items || []).map((c) => ({
                  label: `${c.name} (${c.auth_type})`,
                  value: c.id,
                }))}
              />
            </Form.Item>
          </Col>

          <Col span={12}>
            <Form.Item name="software_version" label="软件版本">
              <Input placeholder="如：V200R022C00SPC500" maxLength={128} />
            </Form.Item>
          </Col>
          <Col span={12}>
            <Form.Item name="hardware_version" label="硬件版本">
              <Input placeholder="如：VER.B" maxLength={128} />
            </Form.Item>
          </Col>
        </Row>

        <Divider titlePlacement="start">状态、维保与归属</Divider>
        <Row gutter={16}>
          <Col span={6}>
            <Form.Item name="status" label="资产状态">
              <Select options={statusDict.options} />
            </Form.Item>
          </Col>
          <Col span={6}>
            <Form.Item name="online_status" label="在线状态">
              <Select options={onlineDict.options} />
            </Form.Item>
          </Col>
          <Col span={6}>
            <Form.Item name="purchase_date" label="采购日期">
              <DatePicker style={{ width: '100%' }} />
            </Form.Item>
          </Col>
          <Col span={6}>
            <Form.Item name="warranty_expiry_date" label="保修到期日期">
              <DatePicker style={{ width: '100%' }} />
            </Form.Item>
          </Col>

          <Col span={8}>
            <Form.Item name="department_id" label="所属部门 (主数据)">
              <Select
                placeholder="选择部门"
                allowClear
                showSearch
                optionFilterProp="label"
                onChange={handleDeptSelect}
                options={(deptsQuery.data?.items || []).map((d) => ({
                  label: `${d.name} (${d.code})`,
                  value: d.id,
                }))}
              />
            </Form.Item>
          </Col>
          <Col span={8}>
            <Form.Item name="department" label="部门名称">
              <Input placeholder="自动同步或手动填写" maxLength={64} />
            </Form.Item>
          </Col>
          <Col span={8}>
            <Form.Item name="responsible_person" label="责任人">
              <Input placeholder="如：张工" maxLength={64} />
            </Form.Item>
          </Col>

          <Col span={24}>
            <Form.Item name="description" label="设备描述">
              <Input.TextArea rows={2} placeholder="设备用途、接入范围或特殊配置说明" />
            </Form.Item>
          </Col>
          <Col span={24}>
            <Form.Item name="change_reason" label={editingDevice ? '本次变更原因 / 工单号' : '入库说明'}>
              <Input placeholder="可选，将记录在资产变更历史中便于审计追溯" maxLength={255} />
            </Form.Item>
          </Col>
        </Row>
      </Form>
    </Drawer>
  );
}
