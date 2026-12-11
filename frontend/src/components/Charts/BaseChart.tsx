import { useEffect, useRef } from 'react';
import * as echarts from 'echarts';
import type { EChartsOption } from 'echarts';

interface BaseChartProps {
  option: EChartsOption;
  height?: number | string;
  loading?: boolean;
}

export function BaseChart({ option, height = 300, loading = false }: BaseChartProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const chartRef = useRef<echarts.ECharts | null>(null);

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;

    const instance = echarts.init(el);
    chartRef.current = instance;

    const observer = new ResizeObserver(() => {
      instance.resize();
    });
    observer.observe(el);

    return () => {
      observer.disconnect();
      instance.dispose();
      chartRef.current = null;
    };
  }, []);

  useEffect(() => {
    const instance = chartRef.current;
    if (!instance) return;
    if (loading) {
      instance.showLoading({ text: '加载中...' });
    } else {
      instance.hideLoading();
      instance.setOption(option, true);
    }
  }, [option, loading]);

  return <div ref={containerRef} style={{ width: '100%', height }} />;
}
