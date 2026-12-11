import { Progress, Tooltip, Typography } from 'antd';
import dayjs from 'dayjs';
import { getMetricColor, METRIC_THRESHOLDS } from '@/types/deviceCollection';

interface MetricProgressProps {
  value: number | null | undefined;
  lastCollectionAt?: string | null;
  label?: string;
  compact?: boolean;
}

/**
 * 设备 CPU / 内存使用率进度条展示组件：
 * - NULL 显示为 `--`，绝不将未采集设备显示为 0%
 * - 颜色阈值统一从 METRIC_THRESHOLDS 配置读取 (0~60% 正常, 60~80% 关注, 80~100% 高负载)
 * - 悬停展示最近采集时间
 */
export function MetricProgress({
  value,
  lastCollectionAt,
  label = '指标',
  compact = true,
}: MetricProgressProps) {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return (
      <Tooltip title="尚未采集到有效指标">
        <Typography.Text type="secondary">--</Typography.Text>
      </Tooltip>
    );
  }

  const pct = Number(value.toFixed(1));
  const strokeColor = getMetricColor(pct);
  const isCritical = pct >= METRIC_THRESHOLDS.critical;
  const timeText = lastCollectionAt
    ? dayjs(lastCollectionAt).format('YYYY-MM-DD HH:mm:ss')
    : '未知';

  return (
    <Tooltip title={`${label}: ${pct}% · 最近采集: ${timeText}`}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 6, minWidth: compact ? 86 : 120 }}>
        <Progress
          percent={Math.min(100, Math.max(0, pct))}
          size="small"
          showInfo={false}
          strokeColor={strokeColor}
          style={{ flex: 1, margin: 0 }}
        />
        <Typography.Text
          style={{
            fontSize: 12,
            minWidth: 38,
            textAlign: 'right',
            color: isCritical ? METRIC_THRESHOLDS.colors.critical : undefined,
            fontWeight: isCritical ? 600 : 400,
          }}
        >
          {pct}%
        </Typography.Text>
      </div>
    </Tooltip>
  );
}
