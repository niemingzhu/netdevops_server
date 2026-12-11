import { useCallback, useEffect, useState } from 'react';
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
import type { AxiosError } from 'axios';
import {
  CheckCircleOutlined,
  CloudUploadOutlined,
  DownloadOutlined,
  FileExcelOutlined,
  ReloadOutlined,
  SyncOutlined,
  WarningOutlined,
} from '@ant-design/icons';
import { importExportApi } from '@/api/devices';
import type { ApiResponse } from '@/types/api';
import type {
  ImportConfirmResponse,
  ImportPreviewResponse,
  ImportRowError,
  ImportTaskItem,
} from '@/types/device';

interface ExcelImportModalProps {
  open: boolean;
  onClose: () => void;
  onSuccess: () => void;
}

type ImportTaskPhase =
  | 'idle'
  | 'previewed'
  | 'processing'
  | 'completed'
  | 'failed'
  | 'expired'
  | 'network_unknown';

interface PersistedImportTask {
  taskNo: string;
  fileName: string;
  strategy: 'reject' | 'skip' | 'update';
  phase: ImportTaskPhase;
}

const ACTIVE_TASK_STORAGE_KEY = 'netops-active-import-task';

const ERROR_TYPE_META: Record<ImportRowError['error_type'], { label: string; color: string }> = {
  validation: { label: '字段校验失败', color: 'red' },
  file_duplicate: { label: '文件内重复', color: 'orange' },
  db_duplicate: { label: '数据库已存在', color: 'gold' },
};

const TASK_STATUS_TAG: Record<ImportTaskPhase, { label: string; color: string }> = {
  idle: { label: '待上传', color: 'default' },
  previewed: { label: '已预检待确认', color: 'blue' },
  processing: { label: '后台导入中', color: 'processing' },
  completed: { label: '导入完成', color: 'success' },
  failed: { label: '导入失败/已拒绝', color: 'error' },
  expired: { label: '任务已过期', color: 'warning' },
  network_unknown: { label: '网络中断待确认', color: 'orange' },
};

function saveActiveTask(task: PersistedImportTask | null) {
  try {
    if (!task) {
      window.sessionStorage.removeItem(ACTIVE_TASK_STORAGE_KEY);
    } else {
      window.sessionStorage.setItem(ACTIVE_TASK_STORAGE_KEY, JSON.stringify(task));
    }
  } catch {
    // 忽略受限存储异常
  }
}

function loadActiveTask(): PersistedImportTask | null {
  try {
    const raw = window.sessionStorage.getItem(ACTIVE_TASK_STORAGE_KEY);
    if (!raw) return null;
    return JSON.parse(raw) as PersistedImportTask;
  } catch {
    return null;
  }
}

export function ExcelImportModal({ open, onClose, onSuccess }: ExcelImportModalProps) {
  const [step, setStep] = useState<number>(0);
  const [downloadingTpl, setDownloadingTpl] = useState(false);
  const [previewLoading, setPreviewLoading] = useState(false);
  const [confirmLoading, setConfirmLoading] = useState(false);
  const [queryingTask, setQueryingTask] = useState(false);
  const [downloadingErr, setDownloadingErr] = useState(false);

  const [activeTaskNo, setActiveTaskNo] = useState<string | null>(null);
  const [activeFileName, setActiveFileName] = useState<string>('');
  const [taskPhase, setTaskPhase] = useState<ImportTaskPhase>('idle');

  const [previewData, setPreviewData] = useState<ImportPreviewResponse | null>(null);
  const [strategy, setStrategy] = useState<'reject' | 'skip' | 'update'>('reject');
  const [changeReason, setChangeReason] = useState('');
  const [confirmResult, setConfirmResult] = useState<ImportConfirmResponse | null>(null);
  const [recoveredTask, setRecoveredTask] = useState<ImportTaskItem | null>(null);

  const isBusy = previewLoading || confirmLoading || queryingTask;

  const resetState = useCallback(() => {
    setStep(0);
    setActiveTaskNo(null);
    setActiveFileName('');
    setTaskPhase('idle');
    setPreviewData(null);
    setStrategy('reject');
    setChangeReason('');
    setConfirmResult(null);
    setRecoveredTask(null);
    saveActiveTask(null);
  }, []);

  const handleQueryTaskStatus = useCallback(
    async (taskNoOverride?: string) => {
      const targetTaskNo = taskNoOverride || activeTaskNo;
      if (!targetTaskNo) return;
      setQueryingTask(true);
      try {
        const task = await importExportApi.getTask(targetTaskNo);
        setRecoveredTask(task);
        setActiveTaskNo(task.task_no);
        setActiveFileName(task.file_name);

        if (task.status === 'processing') {
          setTaskPhase('processing');
          setStep(2);
          saveActiveTask({
            taskNo: task.task_no,
            fileName: task.file_name,
            strategy,
            phase: 'processing',
          });
          message.info('后端仍在处理该导入任务，请稍后再次点击查询');
        } else if (task.status === 'completed') {
          setTaskPhase('completed');
          setStep(2);
          saveActiveTask(null);
          message.success(`任务 ${task.task_no} 已完成：成功写入 ${task.success_rows} 条`);
        } else if (task.status === 'failed') {
          setTaskPhase('failed');
          setStep(2);
          saveActiveTask(null);
          message.warning(`任务 ${task.task_no} 执行失败或已按策略拒绝`);
        } else if (task.status === 'expired') {
          setTaskPhase('expired');
          setStep(2);
          saveActiveTask(null);
          message.warning('预检任务已过期，请重新上传文件');
        } else if (task.status === 'previewed') {
          setTaskPhase('previewed');
          message.info('该任务尚未正式提交，可直接重新确认或重新上传');
        }
      } catch {
        // 错误已由 Axios 拦截器统一提示
      } finally {
        setQueryingTask(false);
      }
    },
    [activeTaskNo, strategy],
  );

  // 打开弹窗时检测是否有上次因网络中断或超时遗留的未完成任务
  useEffect(() => {
    if (!open) return;
    const saved = loadActiveTask();
    if (saved && (saved.phase === 'processing' || saved.phase === 'network_unknown')) {
      setActiveTaskNo(saved.taskNo);
      setActiveFileName(saved.fileName);
      setStrategy(saved.strategy);
      setTaskPhase(saved.phase);
      setStep(2);
      void handleQueryTaskStatus(saved.taskNo);
    }
  }, [open, handleQueryTaskStatus]);

  const handleClose = () => {
    if (isBusy) {
      message.warning('导入任务正在执行中，请勿关闭窗口');
      return;
    }
    const hasMutated =
      (confirmResult && (confirmResult.created_rows > 0 || confirmResult.updated_rows > 0)) ||
      (recoveredTask && recoveredTask.status === 'completed' && recoveredTask.success_rows > 0);
    if (hasMutated) {
      onSuccess();
    }
    // 仅在非 processing / network_unknown 状态时清空，保留未决任务供重新打开恢复
    if (taskPhase !== 'processing' && taskPhase !== 'network_unknown') {
      resetState();
    }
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
    if (isBusy) return;
    const file = options.file as File;
    if (!file.name.toLowerCase().endsWith('.xlsx')) {
      message.error('仅支持上传 .xlsx 格式的 Excel 文件（后端将同步执行严格内容校验）');
      return;
    }
    setPreviewLoading(true);
    try {
      const res = await importExportApi.previewImport(file);
      setPreviewData(res);
      setActiveTaskNo(res.task_no);
      setActiveFileName(res.file_name);
      setTaskPhase('previewed');
      setRecoveredTask(null);
      setConfirmResult(null);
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
    if (!previewData || isBusy || taskPhase !== 'previewed') return;
    const currentTaskNo = previewData.task_no;
    setConfirmLoading(true);
    setTaskPhase('processing');
    saveActiveTask({
      taskNo: currentTaskNo,
      fileName: previewData.file_name,
      strategy,
      phase: 'processing',
    });

    try {
      const res = await importExportApi.confirmImport({
        task_no: currentTaskNo,
        duplicate_strategy: strategy,
        change_reason: changeReason.trim() || undefined,
      });
      setConfirmResult(res);
      setRecoveredTask(null);
      setTaskPhase(res.status === 'completed' ? 'completed' : 'failed');
      setStep(2);
      saveActiveTask(null);
      if (res.status === 'completed') {
        message.success(
          `导入完成：新增 ${res.created_rows} 台，更新 ${res.updated_rows} 台，跳过 ${res.skipped_rows} 台，失败 ${res.failed_rows} 台`,
        );
      } else {
        message.warning('按整批拒绝策略，本次导入未写入任何数据，可下载错误明细报告');
      }
    } catch (err) {
      const axiosErr = err as AxiosError<ApiResponse<unknown>>;
      const status = axiosErr.response?.status;
      const isNetworkOrTimeout = !axiosErr.response || axiosErr.code === 'ECONNABORTED';

      if (isNetworkOrTimeout || status === 409) {
        // 超时、网络中断或并发 processing 冲突 -> 进入任务恢复查询视图
        setTaskPhase(status === 409 ? 'processing' : 'network_unknown');
        setStep(2);
        saveActiveTask({
          taskNo: currentTaskNo,
          fileName: previewData.file_name,
          strategy,
          phase: status === 409 ? 'processing' : 'network_unknown',
        });
      } else if (axiosErr.response?.data?.code === 40050) {
        setTaskPhase('expired');
        setStep(2);
        saveActiveTask(null);
      } else {
        // 其他服务端异常：保留任务编号并允许查询后端真实状态
        setTaskPhase('failed');
        setStep(2);
        saveActiveTask(null);
      }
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

  const hasErrorReport =
    Boolean(confirmResult?.has_error_report) ||
    Boolean(recoveredTask?.error_details && recoveredTask.error_details.length > 0);
  const currentPhaseTag = TASK_STATUS_TAG[taskPhase];

  return (
    <Modal
      title={
        <Space>
          <FileExcelOutlined style={{ color: '#217346' }} />
          <span>Excel 批量导入网络设备</span>
          {activeTaskNo && (
            <Tag color={currentPhaseTag.color}>
              {activeTaskNo} · {currentPhaseTag.label}
            </Tag>
          )}
        </Space>
      }
      open={open}
      onCancel={handleClose}
      closable={!isBusy}
      maskClosable={!isBusy}
      keyboard={!isBusy}
      width={880}
      destroyOnClose
      footer={
        step === 0 ? (
          <Button onClick={handleClose} disabled={isBusy}>
            取消
          </Button>
        ) : step === 1 ? (
          <Space>
            <Button onClick={resetState} disabled={isBusy}>
              重新上传
            </Button>
            {previewData && previewData.errors.length > 0 && (
              <Button
                icon={<DownloadOutlined />}
                loading={downloadingErr}
                disabled={isBusy}
                onClick={() => handleDownloadErrorReport(previewData.task_no)}
              >
                下载预检错误明细
              </Button>
            )}
            <Button
              type="primary"
              loading={confirmLoading}
              disabled={
                isBusy ||
                taskPhase !== 'previewed' ||
                (!previewData?.can_confirm && strategy !== 'reject')
              }
              onClick={handleConfirmImport}
            >
              {confirmLoading ? '正在安全导入...' : '确认正式导入'}
            </Button>
          </Space>
        ) : (
          <Space>
            {activeTaskNo &&
              (taskPhase === 'processing' ||
                taskPhase === 'network_unknown' ||
                taskPhase === 'failed') && (
                <Button
                  icon={<ReloadOutlined />}
                  loading={queryingTask}
                  onClick={() => void handleQueryTaskStatus()}
                >
                  重新查询任务状态
                </Button>
              )}
            {activeTaskNo && hasErrorReport && (
              <Button
                icon={<DownloadOutlined />}
                loading={downloadingErr}
                disabled={isBusy}
                onClick={() => handleDownloadErrorReport(activeTaskNo)}
              >
                下载错误报告 (.xlsx)
              </Button>
            )}
            {(taskPhase === 'expired' || taskPhase === 'failed') && (
              <Button onClick={resetState} disabled={isBusy}>
                重新上传文件
              </Button>
            )}
            <Button type="primary" onClick={handleClose} disabled={isBusy}>
              {taskPhase === 'completed' ? '完成并刷新列表' : '关闭'}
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
          { title: '导入结果与状态跟踪' },
        ]}
      />

      {step === 0 && (
        <Space direction="vertical" size={16} style={{ width: '100%' }}>
          <Alert
            type="info"
            showIcon
            message="两阶段安全导入说明"
            description="上传后服务端将校验 ZIP 结构、解压大小、工作表数量、IP 格式及双维度查重（预检阶段不写入设备表）。核对无误后再选择重复处理策略正式落库；导入期间请勿关闭弹窗。"
            action={
              <Button
                size="small"
                type="primary"
                ghost
                icon={<DownloadOutlined />}
                loading={downloadingTpl}
                disabled={isBusy}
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
            disabled={isBusy}
            customRequest={handleUploadPreview}
          >
            <p className="ant-upload-drag-icon">
              <CloudUploadOutlined style={{ color: '#1677ff' }} />
            </p>
            <p className="ant-upload-text">
              {previewLoading ? '正在上传并执行服务端安全预检查...' : '点击或拖拽 .xlsx 文件到此区域'}
            </p>
            <p className="ant-upload-hint">
              仅支持 .xlsx 格式，单次最多 5,000 行，文件不超过 10 MB；请先删除模板第 2 行示例数据
            </p>
          </Upload.Dragger>
        </Space>
      )}

      {step === 1 && previewData && (
        <Space direction="vertical" size={16} style={{ width: '100%' }}>
          {confirmLoading && (
            <Alert
              type="warning"
              showIcon
              icon={<SyncOutlined spin />}
              message="正在执行数据库写入与变更审计，已锁定窗口防止重复提交，请稍候..."
            />
          )}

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
                disabled={isBusy}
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
                disabled={isBusy}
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
          subTitle={`任务编号：${confirmResult.task_no} · 文件：${activeFileName || '-'} · 策略：${confirmResult.import_mode}`}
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

      {step === 2 && !confirmResult && (
        <Result
          status={
            taskPhase === 'completed'
              ? 'success'
              : taskPhase === 'processing' || taskPhase === 'network_unknown'
                ? 'info'
                : taskPhase === 'expired'
                  ? 'warning'
                  : 'error'
          }
          title={
            taskPhase === 'completed'
              ? '已同步导入任务结果：执行完成'
              : taskPhase === 'processing'
                ? '导入任务正在后台处理中'
                : taskPhase === 'network_unknown'
                  ? '请求超时或网络中断，任务状态待确认'
                  : taskPhase === 'expired'
                    ? '预检任务已过期'
                    : '导入任务执行失败'
          }
          subTitle={`任务编号：${activeTaskNo || '-'} · 文件：${activeFileName || '-'}`}
          extra={
            recoveredTask ? (
              <Row gutter={16} justify="center" style={{ marginTop: 8 }}>
                <Col span={8}>
                  <Statistic title="总行数" value={recoveredTask.total_rows} />
                </Col>
                <Col span={8}>
                  <Statistic
                    title="成功写入（新增/更新）"
                    value={recoveredTask.success_rows}
                    valueStyle={{ color: '#52c41a' }}
                  />
                </Col>
                <Col span={8}>
                  <Statistic
                    title="失败行数"
                    value={recoveredTask.failed_rows}
                    valueStyle={{ color: recoveredTask.failed_rows > 0 ? '#ff4d4f' : undefined }}
                  />
                </Col>
              </Row>
            ) : (
              <Typography.Paragraph type="secondary" style={{ marginBottom: 0 }}>
                请点击下方「重新查询任务状态」核实后端真实执行进度，避免重复提交导入。
              </Typography.Paragraph>
            )
          }
        />
      )}
    </Modal>
  );
}
