import { Card, Empty, Space, Tag, Typography } from 'antd';
import type { MetricRecord } from '../types/api';

interface EvidencePreviewProps {
  metrics?: MetricRecord[];
  activeKey?: string | null;
  onSelect?: (key: string) => void;
}

/**
 * Coordinate-aware report evidence canvas.
 * Plots extracted metrics using their normalized [x1, y1, x2, y2] (0-1000)
 * layout coordinates and highlights the currently selected metric or citation.
 */
export default function EvidencePreview({
  metrics = [],
  activeKey = null,
  onSelect,
}: EvidencePreviewProps) {
  const withCoords = metrics.filter(
    (m): m is MetricRecord & { bbox_normalized: number[] } =>
      Array.isArray(m.bbox_normalized) && m.bbox_normalized.length === 4,
  );

  if (withCoords.length === 0) {
    return (
      <Card size="small" title="坐标定位预览（[0, 0, 1000, 1000] 版面视图）" style={{ marginBottom: 16 }}>
        <Empty
          image={Empty.PRESENTED_IMAGE_SIMPLE}
          description="当前报告指标暂无坐标信息（文本 PDF 或未启用 VLM 坐标提取）"
        />
      </Card>
    );
  }

  const activeMetric =
    withCoords.find((m) => (m.source_id || m.metric_name) === activeKey) || withCoords[0];
  const activePage = activeMetric?.page_number || 1;
  const pageMetrics = withCoords.filter((m) => (m.page_number || 1) === activePage);

  return (
    <Card
      size="small"
      title={`坐标定位预览 · 第 ${activePage} 页`}
      extra={<Typography.Text type="secondary">点击下方指标行或框体联动高亮</Typography.Text>}
      style={{ marginBottom: 16 }}
    >
      <div
        style={{
          position: 'relative',
          width: '100%',
          aspectRatio: '210 / 130',
          background: 'linear-gradient(180deg, #fafcff 0%, #f3f6fb 100%)',
          border: '1px solid #d9e2ef',
          borderRadius: 8,
          overflow: 'hidden',
        }}
      >
        {pageMetrics.map((m, idx) => {
          const [x1, y1, x2, y2] = m.bbox_normalized.map((v) =>
            Math.max(0, Math.min(1000, Number(v) || 0)),
          );
          const left = `${(x1 / 10).toFixed(2)}%`;
          const top = `${(y1 / 10).toFixed(2)}%`;
          const width = `${Math.max(4, (x2 - x1) / 10).toFixed(2)}%`;
          const height = `${Math.max(3.5, (y2 - y1) / 10).toFixed(2)}%`;
          const key = m.source_id || m.metric_name || String(idx);
          const isActive = key === (activeMetric.source_id || activeMetric.metric_name);
          const isAbnormal = Boolean(m.abnormal_flag && m.abnormal_flag !== 'normal');

          return (
            <button
              key={key}
              type="button"
              onClick={() => onSelect?.(key)}
              title={`${m.metric_name}: ${m.metric_value} ${m.unit || ''}`}
              style={{
                position: 'absolute',
                left,
                top,
                width,
                height,
                padding: '0 4px',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
                fontSize: 11,
                borderRadius: 4,
                cursor: 'pointer',
                overflow: 'hidden',
                textOverflow: 'ellipsis',
                whiteSpace: 'nowrap',
                border: isActive
                  ? '2px solid #1677ff'
                  : isAbnormal
                    ? '1px solid #ff4d4f'
                    : '1px solid #91caff',
                background: isActive
                  ? 'rgba(22, 119, 255, 0.16)'
                  : isAbnormal
                    ? 'rgba(255, 77, 79, 0.10)'
                    : 'rgba(255, 255, 255, 0.85)',
                color: '#1f2937',
                boxShadow: isActive ? '0 0 0 3px rgba(22, 119, 255, 0.2)' : 'none',
                transition: 'all 0.15s ease',
              }}
            >
              <span style={{ fontWeight: isActive ? 700 : 500, overflow: 'hidden', textOverflow: 'ellipsis' }}>
                {m.metric_name}
              </span>
              <span style={{ marginLeft: 4, fontVariantNumeric: 'tabular-nums' }}>
                {m.metric_value}
              </span>
            </button>
          );
        })}
      </div>

      {activeMetric && (
        <Space wrap style={{ marginTop: 10 }}>
          <Tag color="blue">选中：{activeMetric.metric_name}</Tag>
          <Tag>坐标：{JSON.stringify(activeMetric.bbox_normalized)}</Tag>
          {activeMetric.evidence_text && (
            <Typography.Text type="secondary" style={{ fontSize: 12 }}>
              证据原文：{activeMetric.evidence_text}
            </Typography.Text>
          )}
        </Space>
      )}
    </Card>
  );
}
