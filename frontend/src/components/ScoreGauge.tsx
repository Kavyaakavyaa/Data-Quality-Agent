import ReactECharts from 'echarts-for-react';

interface ScoreGaugeProps {
  score: number;
  band?: string;
}

export default function ScoreGauge({ score, band }: ScoreGaugeProps) {
  const color = score >= 95 ? '#22c55e' : score >= 85 ? '#3b82f6' : score >= 70 ? '#f59e0b' : score >= 50 ? '#f97316' : '#ef4444';

  const option = {
    series: [{
      type: 'gauge',
      startAngle: 200,
      endAngle: -20,
      min: 0,
      max: 100,
      splitNumber: 10,
      itemStyle: { color },
      progress: { show: true, width: 20 },
      pointer: { show: false },
      axisLine: { lineStyle: { width: 20, color: [[1, '#e2e8f0']] } },
      axisTick: { show: false },
      splitLine: { show: false },
      axisLabel: { show: false },
      detail: {
        valueAnimation: true,
        fontSize: 36,
        fontWeight: 'bold',
        offsetCenter: [0, '0%'],
        formatter: `{value}`,
        color,
      },
      data: [{ value: Math.round(score) }],
    }],
  };

  return (
    <div className="text-center">
      <ReactECharts option={option} style={{ height: 250 }} />
      {band && <p className="text-lg font-semibold text-slate-600 -mt-4">{band}</p>}
    </div>
  );
}
