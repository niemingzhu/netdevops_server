import { useState } from 'react';
import {
  Alert,
  Button,
  Col,
  Input,
  Modal,
  Radio,
  Result,
  Row,
  Space,
  Statistic,
  Steps,
  Table,
  Tabs,
  Tag,
  Typography,
  Upload,
  message,
} from 'antd';
import type { ColumnsType } from 'antd/es/table';
import type { UploadProps } from 'antd';
import {
  CheckCircleOutlined,
  CloudUploadOutlined,
  DownloadOutlined,
  FileExcelOutlined,
  WarningOutlined,
} from '@ant-design/icons';
import { importExportApi } from '@/api/devices';
import type {
  ImportConfirmResponse,
  ImportPreviewResponse,
  ImportRowError,
} from '@/types/device';

interface ExcelImportModalProps {
  open: boolean;
  onClose: () => void;
  onSuccess: () => void;
}

const ERROR_TYPE_META: Record<ImportRowError['error_type'], { label: string; color: string }> = {
  validation: { label: '字段校验失败', color: 'red' },
  file_duplicate: { label: '文件内重复', color: 'orange' },
  db_duplicate: { label: '数据库已存在', color: 'gold' },
};

export function ExcelImportModal({ open, onClose, onSuccess }: ExcelImportModalProps) {
  const [step, setStep] = useState<number>(0);
  const [downloadingTpl, setDownloadingTpl] = useState(false);
  const [previewLoading, setPreviewLoading] = useState(false);
  const [confirmLoading, setConfirmLoading] = useState(false);
  const [downloadingErr, setDownloadingErr] = useState(false);

  const [previewData, setPreviewData] = useState<ImportPreviewResponse | null>(null);
  const [strategy, setStrategy] = useState<'reject' | 'skip' | 'update'>('reject');
  const [changeReason, setChangeReason] = useState('');
  const [confirmResult, setConfirmResult] = useState<ImportConfirmResponse | null>(null);

  const resetState = () => {
    setStep(0);
    setPreviewData(null);
    setStrategy('reject');
    setChangeReason('');
    setConfirmResult(null);
  };

  const handleClose = () => {
    if (confirmResult && (confirmResult.created_rows > 0 || confirmResult.updated_rows > 0)) {
      onSuccess();
    }
    resetState();
    onClose();
  };

  const handleDownloadTemplate = async () => {
    setDownloadingTpl(true);
    try {
      await importExportApi.downloadTemplate();
      message.success('导入模板已开始下载');
    } catch {
      // 拦截器已统一提示
    } finally {
      setDownloadingTpl(false);
    }
  };

  const handleUploadPreview: UploadProps['customRequest'] = async (options) => {
    const file = options.file as File;
    if (!file.name.toLowerCase().endsWith('.xlsx')) {
      message.error('仅支持上传 .xlsx 格式的 Excel 文件');
      return;
    }
    setPreviewLoading(true);
    try {
      const res = await importExportApi.previewImport(file);
      setPreviewData(res);
      setStep(1);
      if (res.invalid_rows === 0 && res.duplicate_rows === 0) {
        message.success(`预检查通过，共 ${res.valid_rows} 条合法设备数据`);
      } else {
        message.warning(
          `预检查完成：合法 ${res.valid_rows} 条，重复 ${res.duplicate_rows} 条，异常 ${res.invalid_rows} 条`,
        );
      }
      options.onSuccess?.(res);
    } catch (err) {
      options.onError?.(err as Error);
    } finally {
      setPreviewLoading(false);
    }
  };

  const handleConfirmImport = async () => {
    if (!previewData) return;
    setConfirmLoading(true);
    try {
      const res = await importExportApi.confirmImport({
        task_no: previewData.task_no,
        duplicate_strategy: strategy,
        change_reason: changeReason.trim() || undefined,
      });
      setConfirmResult(res);
      setStep(2);
      if (res.status === 'completed') {
        message.success(
          `导入完成：新增 ${res.created_rows} 台，更新 ${res.updated_rows} 台，跳过 ${res.skipped_rows} 台`,
        );
      } else {
        message.warning('按整批拒绝策略，本次导入未写入任何数据，可下载错误明细报告');
      }
    } catch {
      // 错误由拦截器统一提示
    } finally {
      setConfirmLoading(false);
    }
  };

  const handleDownloadErrorReport = async (taskNo: string) => {
    setDownloadingErr(true);
    try {
      await importExportApi.downloadErrorReport(taskNo);
      message.success('错误明细报告已开始下载');
    } catch {
      // 忽略
    } finally {
      setDownloadingErr(false);
    }
  };

  const errorColumns: ColumnsType<ImportRowError> = [
    { title: '行号', dataIndex: 'row', width: 70 },
    { title: '设备名称', dataIndex: 'hostname', width: 150, render: (v) => v || '-' },
    { title: '管理 IP', dataIndex: 'management_ip', width: 130, render: (v) => v || '-' },
    { title: '出错字段', dataIndex: 'field', width: 120 },
    {
      title: '错误类型',
      dataIndex: 'error_type',
      width: 125,
      render: (t: ImportRowError['error_type']) => {
        const meta = ERROR_TYPE_META[t] || { label: t, color: 'default' };
        return <Tag color={meta.color}>{meta.label}</Tag>;
      },
    },
    { title: '具体原因', dataIndex: 'message', ellipsis: true },
  ];

  const previewColumns: ColumnsType<Record<string, unknown>> = [
    { title: '设备名称', dataIndex: 'hostname', width: 160 },
    { title: '管理 IP', dataIndex: 'management_ip', width: 135 },
    { title: '厂商', dataIndex: 'vendor', width: 100 },
    { title: '型号', dataIndex: 'model', width: 140 },
    { title: '类型', dataIndex: 'device_type', width: 100 },
    { title: '站点', dataIndex: 'site', width: 140, render: (v) => (v as string) || '-' },
    { title: '序列号', dataIndex: 'serial_number', width: 160, render: (v) => (v as string) || '-' },
  ];

  return (
    <Modal
      title={
        <Space>
          <FileExcelOutlined style={{ color: '#217346' }} />
          <span>Excel 批量导入网络设备</span>
        </Space>
      }
      open={open}
      onCancel={handleClose}
      width={880}
      destroyOnClose
      footer={
        step === 0 ? (
          <Button onClick={handleClose}>取消</Button>
        ) : step === 1 ? (
          <Space>
            <Button onClick={resetState}>重新上传</Button>
            {previewData && previewData.errors.length > 0 && (
              <Button
                icon={<DownloadOutlined />}
                loading={downloadingErr}
                onClick={() => handleDownloadErrorReport(previewData.task_no)}
              >
                下载预检错误明细
              </Button>
            )}
            <Button
              type="primary"
              loading={confirmLoading}
              disabled={!previewData?.can_confirm && strategy !== 'reject'}
              onClick={handleConfirmImport}
            >
              确认正式导入
            </Button>
          </Space>
        ) : (
          <Space>
            {confirmResult?.has_error_report && (
              <Button
                icon={<DownloadOutlined />}
                loading={downloadingErr}
                onClick={() => handleDownloadErrorReport(confirmResult.task_no)}
              >
                下载错误报告 (.xlsx)
              </Button>
            )}
            <Button type="primary" onClick={handleClose}>
              完成并刷新列表
            </Button>
          </Space>
        )
      }
    >
      <Steps
        current={step}
        size="small"
        style={{ marginBottom: 20 }}
        items={[
          { title: '下载模板并上传' },
          { title: '预检结果与策略选择' },
          { title: '导入完成' },
        ]}
      />

      {step === 0 && (
        <Space direction="vertical" size={16} style={{ width: '100%' }}>
          <Alert
            type="info"
            showIcon
            message="两阶段安全导入说明"
            description="上传后系统会先执行格式校验、IP 校验以及文件内/数据库双维度查重（预检阶段不写入数据库）。核对无误后再选择重复处理策略正式落库。"
            action={
              <Button
                size="small"
                type="primary"
                ghost
                icon={<DownloadOutlined />}
                loading={downloadingTpl}
                onClick={handleDownloadTemplate}
              >
                下载标准模板 (.xlsx)
              </Button>
            }
          />

          <Upload.Dragger
            name="file"
            accept=".xlsx"
            maxCount={1}
            showUploadList={false}
            disabled={previewLoading}
            customRequest={handleUploadPreview}
          >
            <p className="ant-upload-drag-icon">
              <CloudUploadOutlined style={{ color: '#1677ff' }} />
            </p>
            <p className="ant-upload-text">
              {previewLoading ? '正在上传并执行数据预检查...' : '点击或拖拽 .xlsx 文件到此区域'}
            </p>
            <p className="ant-upload-hint">
              仅支持 .xlsx 格式，单次最多 5,000 行，文件不超过 10 MB；请先删除模板第 2 行示例数据
            </p>
          </Upload.Dragger>
        </Space>
      )}

      {step === 1 && previewData && (
        <Space direction="vertical" size={16} style={{ width: '100%' }}>
          <Row gutter={12}>
            <Col span={6}>
              <Statistic title="总解析行数" value={previewData.total_rows} />
            </Col>
            <Col span={6}>
              <Statistic
                title="可新增合法行"
                value={previewData.valid_rows}
                valueStyle={{ color: '#52c41a' }}
              />
            </Col>
            <Col span={6}>
              <Statistic
                title="数据库重复行"
                value={previewData.duplicate_rows}
                valueStyle={{ color: previewData.duplicate_rows > 0 ? '#faad14' : undefined }}
              />
            </Col>
            <Col span={6}>
              <Statistic
                title="校验异常行"
                value={previewData.invalid_rows}
                valueStyle={{ color: previewData.invalid_rows > 0 ? '#ff4d4f' : undefined }}
              />
            </Col>
          </Row>

          <div
            style={{
              background: '#fafafa',
              padding: '12px 16px',
              borderRadius: 8,
              border: '1px solid #f0f0f0',
            }}
          >
            <Space direction="vertical" size={10} style={{ width: '100%' }}>
              <Typography.Text strong>重复数据处理策略：</Typography.Text>
              <Radio.Group
                value={strategy}
                onChange={(e) => setStrategy(e.target.value)}
              >
                <Space direction="vertical" size={6}>
                  <Radio value="reject">
                    <strong>整批拒绝 (reject)</strong> — 存在任何校验错误或库内重复则整批不写入（最安全）
                  </Radio>
                  <Radio value="skip">
                    <strong>跳过重复 (skip)</strong> — 跳过数据库中已存在的资产与异常行，仅新增合法设备
                  </Radio>
                  <Radio value="update">
                    <strong>覆盖更新 (update)</strong> — 命中同一台已有资产时按非空字段覆盖更新并记录变更 Diff
                  </Radio>
                </Space>
              </Radio.Group>
              <Input
                placeholder="可选：填写本次批量导入变更原因或工单号"
                value={changeReason}
                onChange={(e) => setChangeReason(e.target.value)}
                maxLength={200}
              />
            </Space>
          </div>

          <Tabs
            defaultActiveKey={previewData.errors.length > 0 ? 'errors' : 'preview'}
            items={[
              {
                key: 'errors',
                label: (
                  <Space size={4}>
                    <WarningOutlined />
                    <span>异常与冲突明细 ({previewData.errors.length})</span>
                  </Space>
                ),
                children: (
                  <Table<ImportRowError>
                    rowKey={(r, idx) => `${r.row}-${r.field}-${idx}`}
                    size="small"
                    columns={errorColumns}
                    dataSource={previewData.errors}
                    pagination={{ pageSize: 6, showSizeChanger: false }}
                    scroll={{ x: 760 }}
                    locale={{ emptyText: '无异常或重复冲突，所有行均通过预检' }}
                  />
                ),
              },
              {
                key: 'preview',
                label: (
                  <Space size={4}>
                    <CheckCircleOutlined />
                    <span>合法数据预览 (前 20 条)</span>
                  </Space>
                ),
                children: (
                  <Table<Record<string, unknown>>
                    rowKey={(r, idx) => `${String(r.hostname)}-${idx}`}
                    size="small"
                    columns={previewColumns}
                    dataSource={previewData.preview_items}
                    pagination={{ pageSize: 6, showSizeChanger: false }}
                    scroll={{ x: 760 }}
                    locale={{ emptyText: '无可新增的合法行' }}
                  />
                ),
              },
            ]}
          />
        </Space>
      )}

      {step === 2 && confirmResult && (
        <Result
          status={confirmResult.status === 'completed' ? 'success' : 'warning'}
          title={
            confirmResult.status === 'completed'
              ? '批量导入执行完成'
              : '按整批拒绝策略，本次导入已中止'
          }
          subTitle={`任务编号：${confirmResult.task_no} · 策略：${confirmResult.import_mode}`}
          extra={
            <Row gutter={16} justify="center" style={{ marginTop: 8 }}>
              <Col span={5}>
                <Statistic title="总行数" value={confirmResult.total_rows} />
              </Col>
              <Col span={5}>
                <Statistic
                  title="新增成功"
                  value={confirmResult.created_rows}
                  valueStyle={{ color: '#52c41a' }}
                />
              </Col>
              <Col span={5}>
                <Statistic
                  title="覆盖更新"
                  value={confirmResult.updated_rows}
                  valueStyle={{ color: '#1677ff' }}
                />
              </Col>
              <Col span={4}>
                <Statistic title="跳过" value={confirmResult.skipped_rows} />
              </Col>
              <Col span={5}>
                <Statistic
                  title="失败"
                  value={confirmResult.failed_rows}
                  valueStyle={{ color: confirmResult.failed_rows > 0 ? '#ff4d4f' : undefined }}
                />
              </Col>
            </Row>
          }
        />
      )}
    </Modal>
  );
}
