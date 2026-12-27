import { useCallback, useEffect, useState } from 'react';
import {
  Alert,
  Button,
  Card,
  Descriptions,
  Drawer,
  Form,
  Input,
  message,
  Popconfirm,
  Space,
  Table,
  Tag,
  Typography,
} from 'antd';
import type { TableColumnsType } from 'antd';
import { DeleteOutlined, EyeOutlined, SearchOutlined } from '@ant-design/icons';
import { getReports, getReport, getReportMetrics, deleteReport } from '../api';
import EvidencePreview from '../components/EvidencePreview';
import { useProfiles } from '../context/ProfileContext';
import { abnormalTag } from './Upload';
import type { MedicalReportResponse, MetricRecord, ReportMetricRow } from '../types/api';

interface ReportSearchValues {
  patient_id?: string;
  department?: string;
}

export default function Reports() {
  const { activeMemberId, refreshProfiles } = useProfiles();
  const [form] = Form.useForm<ReportSearchValues>();
  const [reports, setReports] = useState<MedicalReportResponse[] | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const [detailOpen, setDetailOpen] = useState(false);
  const [detail, setDetail] = useState<MedicalReportResponse | null>(null);
  const [detailMetrics, setDetailMetrics] = useState<ReportMetricRow[]>([]);
  const [detailLoading, setDetailLoading] = useState(false);
  const [activeMetricKey, setActiveMetricKey] = useState<string | null>(null);

  const search = useCallback(async (values: ReportSearchValues) => {
    const pid = (values?.patient_id || '').trim();
    if (!pid) {
      setError('请填写患者编号');
      return;
    }
    setError('');
    setLoading(true);
    try {
      const data = await getReports({
        patient_id: pid,
        department: values?.department?.trim() || undefined,
      });
      setReports(Array.isArray(data) ? data : data.reports || []);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
      setReports([]);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (activeMemberId) {
      form.setFieldValue('patient_id', activeMemberId);
      void search({ patient_id: activeMemberId });
    }
  }, [activeMemberId, form, search]);

  const openDetail = async (report: MedicalReportResponse) => {
    setDetailOpen(true);
    setDetail(report);
    setDetailMetrics([]);
    setActiveMetricKey(null);
    setDetailLoading(true);
    try {
      const [detailData, metrics] = await Promise.all([
        getReport(report.id),
        getReportMetrics(report.id),
      ]);
      setDetail(detailData && detailData.id !== undefined ? detailData : report);
      setDetailMetrics(Array.isArray(metrics) ? metrics : detailData.metrics || []);
    } catch (err) {
      message.error(err instanceof Error ? err.message : String(err));
    } finally {
      setDetailLoading(false);
    }
  };

  const remove = async (reportId: number) => {
    try {
      const data = await deleteReport(reportId);
      message.success(data?.message || '报告已删除');
      setReports((prev) => (prev || []).filter((r) => r.id !== reportId));
      if (detail?.id === reportId) setDetailOpen(false);
      void refreshProfiles();
    } catch (err) {
      message.error(err instanceof Error ? err.message : String(err));
    }
  };

  const columns: TableColumnsType<MedicalReportResponse> = [
    { title: 'ID', dataIndex: 'id', width: 70 },
    { title: '类型', dataIndex: 'report_type', width: 90, render: (v: string | null) => <Tag>{v || '—'}</Tag> },
    {
      title: '检查日期',
      dataIndex: 'exam_date',
      width: 180,
      render: (v: string | null) => (v ? new Date(v).toLocaleString() : '—'),
    },
    { title: '科室', dataIndex: 'department', width: 110, render: (v: string | null) => v || '—' },
    {
      title: '指标数',
      dataIndex: 'metrics',
      width: 90,
      render: (ms: MetricRecord[]) => (Array.isArray(ms) ? ms.length : '—'),
    },
    {
      title: '操作',
      key: 'actions',
      width: 160,
      render: (_: unknown, record: MedicalReportResponse) => (
        <Space>
          <Button size="small" icon={<EyeOutlined />} onClick={() => openDetail(record)}>详情</Button>
          <Popconfirm title="确定删除该报告？" onConfirm={() => remove(record.id)}>
            <Button size="small" danger icon={<DeleteOutlined />}>删除</Button>
          </Popconfirm>
        </Space>
      ),
    },
  ];

  const metricColumns: TableColumnsType<ReportMetricRow> = [
    { title: '指标', dataIndex: 'metric_name', width: 130 },
    { title: '数值', dataIndex: 'metric_value', width: 90 },
    { title: '单位', dataIndex: 'unit', width: 80 },
    { title: '参考范围', dataIndex: 'reference_range', width: 110 },
    { title: '异常', dataIndex: 'abnormal_flag', width: 100, render: (v: string | null | undefined) => abnormalTag(v) },
    { title: '页码', dataIndex: 'page_number', width: 60 },
    {
      title: 'bbox',
      dataIndex: 'bbox',
      width: 170,
      render: (v: number[] | null | undefined) => (v ? JSON.stringify(v) : '—'),
    },
    {
      title: '归一化坐标',
      dataIndex: 'bbox_normalized',
      width: 170,
      render: (v: number[] | null | undefined) => (v ? JSON.stringify(v) : '—'),
    },
    { title: '证据原文', dataIndex: 'evidence_text', ellipsis: true },
    { title: '来源', dataIndex: 'source_id', width: 100 },
  ];

  return (
    <div className="page-stack">
      <Card title="报告查询">
        <Form form={form} layout="inline" onFinish={search}>
          <Form.Item name="patient_id" rules={[{ required: true, message: '请输入患者编号' }]}>
            <Input placeholder="患者编号，例如 P001" style={{ width: 220 }} />
          </Form.Item>
          <Form.Item name="department">
            <Input placeholder="科室（可选）" style={{ width: 160 }} />
          </Form.Item>
          <Form.Item>
            <Button type="primary" htmlType="submit" icon={<SearchOutlined />} loading={loading}>查询</Button>
          </Form.Item>
        </Form>
        {error && <Alert style={{ marginTop: 12 }} type="error" showIcon title={error} />}
      </Card>

      {reports !== null && (
        <Card title={`报告列表（${reports.length} 条）`}>
          <Table<MedicalReportResponse>
            rowKey="id"
            columns={columns}
            dataSource={reports}
            pagination={{ pageSize: 10, showTotal: (t) => `共 ${t} 条` }}
            locale={{ emptyText: '该患者暂无报告' }}
          />
        </Card>
      )}

      <Drawer
        title={detail ? `报告详情 #${detail.id}` : '报告详情'}
        size="large"
        open={detailOpen}
        onClose={() => setDetailOpen(false)}
      >
        {detail && (
          <Descriptions column={2} size="small" bordered style={{ marginBottom: 16 }}>
            <Descriptions.Item label="患者编号">{detail.patient_id}</Descriptions.Item>
            <Descriptions.Item label="报告类型">{detail.report_type}</Descriptions.Item>
            <Descriptions.Item label="科室">{detail.department || '—'}</Descriptions.Item>
            <Descriptions.Item label="检查日期">
              {detail.exam_date ? new Date(detail.exam_date).toLocaleString() : '—'}
            </Descriptions.Item>
            <Descriptions.Item label="创建时间">
              {detail.created_at ? new Date(detail.created_at).toLocaleString() : '—'}
            </Descriptions.Item>
          </Descriptions>
        )}
        <EvidencePreview
          metrics={detailMetrics}
          activeKey={activeMetricKey}
          onSelect={setActiveMetricKey}
        />
        <Typography.Title level={5}>指标明细</Typography.Title>
        <Table<ReportMetricRow>
          rowKey={(r, idx) => `${r.source_id || r.metric_name}-${r.report_id ?? idx}`}
          size="small"
          loading={detailLoading}
          dataSource={detailMetrics}
          pagination={false}
          scroll={{ x: 640 }}
          onRow={(record) => ({
            onClick: () => setActiveMetricKey(record.source_id || record.metric_name),
            style: {
              cursor: 'pointer',
              background:
                (record.source_id || record.metric_name) === activeMetricKey
                  ? 'rgba(22, 119, 255, 0.08)'
                  : undefined,
            },
          })}
          columns={metricColumns}
          locale={{ emptyText: '暂无指标数据' }}
        />
      </Drawer>
    </div>
  );
}
