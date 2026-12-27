import { useCallback, useEffect, useState } from 'react';
import {
  Alert,
  Badge,
  Button,
  Card,
  Col,
  Descriptions,
  Empty,
  Input,
  List,
  message,
  Modal,
  Row,
  Space,
  Spin,
  Statistic,
  Tag,
  Typography,
} from 'antd';
import type { BadgeProps } from 'antd';
import {
  CheckCircleFilled,
  CloseCircleFilled,
  CopyOutlined,
  DownloadOutlined,
  ExperimentOutlined,
  FileProtectOutlined,
  MedicineBoxOutlined,
  SafetyCertificateOutlined,
  WarningOutlined,
} from '@ant-design/icons';
import {
  getHealth,
  getReady,
  getRedactedExport,
  getSubclinicalTrends,
  getVisitBrief,
  seedDemoProfiles,
} from '../api';
import { useProfiles } from '../context/ProfileContext';
import type {
  DoctorVisitBriefResponse,
  HealthResponse,
  ReadyResponse,
  RedactedExportResponse,
  SubclinicalAlert,
} from '../types/api';

function statusColor(v: unknown): BadgeProps['status'] {
  if (v === true || v === 'ok' || v === 'healthy' || v === 'ready' || v === 'up') return 'success';
  if (v === false || v === 'down' || v === 'unhealthy' || v === 'error' || v === 'fail') return 'error';
  return 'default';
}

function downloadMarkdown(filename: string, content: string) {
  const blob = new Blob([content], { type: 'text/markdown;charset=utf-8' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

export default function Dashboard() {
  const { activeMember, activeMemberId, profiles, refreshProfiles } = useProfiles();

  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [ready, setReady] = useState<ReadyResponse | null>(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);

  const [seeding, setSeeding] = useState(false);
  const [alerts, setAlerts] = useState<SubclinicalAlert[]>([]);
  const [alertsLoading, setAlertsLoading] = useState(false);

  // 就医沟通简报弹窗
  const [briefOpen, setBriefOpen] = useState(false);
  const [briefComplaint, setBriefComplaint] = useState('');
  const [briefLoading, setBriefLoading] = useState(false);
  const [briefData, setBriefData] = useState<DoctorVisitBriefResponse | null>(null);

  // 隐私脱敏导出弹窗
  const [exportOpen, setExportOpen] = useState(false);
  const [exportLoading, setExportLoading] = useState(false);
  const [exportData, setExportData] = useState<RedactedExportResponse | null>(null);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const [h, r] = await Promise.all([getHealth(), getReady()]);
        if (cancelled) return;
        setHealth(h);
        setReady(r);
      } catch (e) {
        if (!cancelled) setError(e instanceof Error ? e.message : String(e));
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  const loadMemberAlerts = useCallback(async (pid: string) => {
    if (!pid) {
      setAlerts([]);
      return;
    }
    setAlertsLoading(true);
    try {
      const res = await getSubclinicalTrends(pid);
      setAlerts(res.alerts || []);
    } catch {
      setAlerts([]);
    } finally {
      setAlertsLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadMemberAlerts(activeMemberId);
  }, [activeMemberId, loadMemberAlerts]);

  const handleSeedDemo = async () => {
    setSeeding(true);
    try {
      const res = await seedDemoProfiles();
      message.success(res.message);
      await refreshProfiles(res.demo_member_ids[0]);
      if (res.demo_member_ids[0]) {
        await loadMemberAlerts(res.demo_member_ids[0]);
      }
    } catch (err) {
      message.error(err instanceof Error ? err.message : String(err));
    } finally {
      setSeeding(false);
    }
  };

  const handleOpenBrief = async () => {
    if (!activeMemberId) {
      message.warning('请先选择或导入一位家庭成员档案');
      return;
    }
    setBriefOpen(true);
    setBriefLoading(true);
    try {
      const data = await getVisitBrief(activeMemberId, briefComplaint);
      setBriefData(data);
    } catch (err) {
      message.error(err instanceof Error ? err.message : String(err));
    } finally {
      setBriefLoading(false);
    }
  };

  const handleOpenExport = async () => {
    if (!activeMemberId) {
      message.warning('请先选择或导入一位家庭成员档案');
      return;
    }
    setExportOpen(true);
    setExportLoading(true);
    try {
      const data = await getRedactedExport(activeMemberId, 'markdown');
      setExportData(data);
    } catch (err) {
      message.error(err instanceof Error ? err.message : String(err));
    } finally {
      setExportLoading(false);
    }
  };

  const copyText = async (text: string, label: string) => {
    try {
      await navigator.clipboard.writeText(text);
      message.success(`已复制${label}`);
    } catch {
      message.warning('剪贴板不可用，请手动选中复制');
    }
  };

  return (
    <div className="page-stack">
      {/* 1. 家庭健康驾驶舱主卡 */}
      <Card
        title={
          <Space>
            <MedicineBoxOutlined style={{ color: '#1677ff' }} />
            <span>
              {activeMember
                ? `${activeMember.name}（${activeMember.relation}）健康总览`
                : '个人 / 家庭健康驾驶舱'}
            </span>
            {activeMember?.is_demo && <Tag color="blue">内置脱敏示范</Tag>}
          </Space>
        }
        extra={
          <Space wrap>
            <Button
              icon={<ExperimentOutlined />}
              loading={seeding}
              onClick={() => void handleSeedDemo()}
            >
              一键导入 3 年示范档案
            </Button>
            <Button
              type="primary"
              icon={<FileProtectOutlined />}
              disabled={!activeMemberId}
              onClick={() => void handleOpenBrief()}
            >
              生成就医沟通简报
            </Button>
            <Button
              icon={<SafetyCertificateOutlined />}
              disabled={!activeMemberId}
              onClick={() => void handleOpenExport()}
            >
              隐私脱敏导出
            </Button>
          </Space>
        }
      >
        {!activeMember ? (
          <Empty
            description={
              <Space direction="vertical" size="small">
                <Typography.Text>
                  本地 SQLite 尚无家庭健康档案。你可以上传自己的体检报告，或点击右上角一键加载 3 年脱敏示例体验全流程。
                </Typography.Text>
                <Button type="primary" icon={<ExperimentOutlined />} loading={seeding} onClick={() => void handleSeedDemo()}>
                  10 秒体验：加载内置 3 年脱敏示范档案
                </Button>
              </Space>
            }
          />
        ) : (
          <Row gutter={[16, 16]}>
            <Col xs={12} sm={6}>
              <Statistic title="归档报告数" value={activeMember.report_count} suffix="份" />
            </Col>
            <Col xs={12} sm={6}>
              <Statistic
                title="最近体检异常"
                value={activeMember.latest_anomaly_count}
                suffix="项"
                valueStyle={{ color: activeMember.latest_anomaly_count > 0 ? '#cf1322' : '#3f8600' }}
              />
            </Col>
            <Col xs={12} sm={6}>
              <Statistic
                title="跨年趋势预警"
                value={alerts.length}
                suffix="项"
                valueStyle={{ color: alerts.length > 0 ? '#d46b08' : '#3f8600' }}
              />
            </Col>
            <Col xs={12} sm={6}>
              <Statistic title="最近检查日期" value={activeMember.latest_exam_date || '暂无'} />
            </Col>
          </Row>
        )}
      </Card>

      {/* 2. 跨年亚健康趋势预警 */}
      <Card
        size="small"
        title={
          <Space>
            <WarningOutlined style={{ color: '#fa8c16' }} />
            <span>跨年指标趋势预警（自动归一化医院同义词，捕捉连续 3 次单调变化）</span>
          </Space>
        }
      >
        {alertsLoading ? (
          <Spin />
        ) : alerts.length === 0 ? (
          <Typography.Text type="secondary">
            {activeMemberId
              ? '暂未检测到连续 3 次及以上单调上升/下降的指标趋势。'
              : '选择家庭成员或导入示范档案后，这里会自动展示跨年趋势预警。'}
          </Typography.Text>
        ) : (
          <List<SubclinicalAlert>
            size="small"
            dataSource={alerts}
            renderItem={(item) => (
              <List.Item>
                <Space direction="vertical" size={2} style={{ width: '100%' }}>
                  <Space wrap>
                    <Tag color={item.alert_level === 'high' ? 'red' : 'orange'}>
                      {item.alert_level === 'high' ? '超标且持续恶化' : '亚健康临界趋势'}
                    </Tag>
                    <Typography.Text strong>{item.metric_name}</Typography.Text>
                    <Tag>{item.values.join(' → ')} {item.unit || ''}</Tag>
                    <Tag color={item.change_percent >= 0 ? 'volcano' : 'blue'}>
                      {item.change_percent >= 0 ? `+${item.change_percent}%` : `${item.change_percent}%`}
                    </Tag>
                  </Space>
                  <Typography.Text type="secondary" style={{ fontSize: 13 }}>
                    {item.message}
                  </Typography.Text>
                </Space>
              </List.Item>
            )}
          />
        )}
      </Card>

      {/* 3. Local-First 运行引擎状态（紧凑展示） */}
      <Card size="small" title={`Local-First 引擎状态（已建档 ${profiles.length} 位家庭成员）`}>
        {error ? (
          <Alert type="error" showIcon title="无法连接后端" description={error} />
        ) : (
          <Descriptions column={{ xs: 1, sm: 2, lg: 3 }} size="small" bordered>
            <Descriptions.Item label="API 服务">
              <Badge status={statusColor(health?.status)} text={health?.status ?? (loading ? '检测中…' : '—')} />
            </Descriptions.Item>
            <Descriptions.Item label="本地 SQLite / DB">
              <Badge status={statusColor(ready?.database)} text={ready?.database ?? '—'} />
            </Descriptions.Item>
            <Descriptions.Item label="Local-First 检索">
              <Badge status={statusColor(ready?.local_rag)} text={ready?.local_rag ?? 'ok'} />
            </Descriptions.Item>
            <Descriptions.Item label="内置医学图谱">
              <Badge status={statusColor(ready?.local_kg)} text={ready?.local_kg ?? 'ok'} />
            </Descriptions.Item>
            <Descriptions.Item label="Milvus（可选集群）">
              <Badge status={statusColor(ready?.milvus)} text={ready?.milvus ?? '—'} />
            </Descriptions.Item>
            <Descriptions.Item label="Neo4j（可选集群）">
              <Badge status={statusColor(ready?.neo4j)} text={ready?.neo4j ?? '—'} />
            </Descriptions.Item>
          </Descriptions>
        )}
        {!loading && !error && (
          <Typography.Paragraph type="secondary" style={{ marginTop: 10, marginBottom: 0, fontSize: 12 }}>
            <CheckCircleFilled style={{ color: '#52c41a', marginRight: 6 }} />
            Local-First 零外部依赖模式已就绪：未启动 Milvus / Neo4j 时自动启用 SQLite 本地检索与内置医学图谱；外部 MCP 客户端可通过 <code>healthflow-mcp</code> 直接接入。
          </Typography.Paragraph>
        )}
      </Card>

      <Card size="small" title="安全边界提示">
        <Typography.Text type="secondary">
          <CloseCircleFilled style={{ color: '#ff4d4f', marginRight: 6 }} />
          健康流仅提供信息整理、趋势追踪与就医沟通辅助，不能替代医生诊断、开处方或给出用药剂量。高风险症状请及时就医。
        </Typography.Text>
      </Card>

      {/* 就医沟通简报弹窗 */}
      <Modal
        title="1 页纸就医沟通简报（经安全护栏校验）"
        open={briefOpen}
        width={760}
        onCancel={() => setBriefOpen(false)}
        footer={[
          <Button
            key="copy"
            icon={<CopyOutlined />}
            disabled={!briefData}
            onClick={() => briefData && void copyText(briefData.markdown, '就医沟通简报')}
          >
            复制 Markdown
          </Button>,
          <Button
            key="dl"
            type="primary"
            icon={<DownloadOutlined />}
            disabled={!briefData}
            onClick={() =>
              briefData && downloadMarkdown(`visit-brief-${activeMemberId}.md`, briefData.markdown)
            }
          >
            下载 .md
          </Button>,
        ]}
      >
        <Space style={{ marginBottom: 12, width: '100%' }}>
          <Input
            placeholder="可选：补充本次就诊主诉（例如 最近容易口渴乏力）"
            value={briefComplaint}
            onChange={(e) => setBriefComplaint(e.target.value)}
            style={{ width: 460 }}
          />
          <Button loading={briefLoading} onClick={() => void handleOpenBrief()}>
            重新生成
          </Button>
        </Space>
        {briefLoading ? (
          <div style={{ textAlign: 'center', padding: 36 }}><Spin /></div>
        ) : briefData ? (
          <Space direction="vertical" style={{ width: '100%' }} size="small">
            <Space wrap>
              <Tag color="geekblue">建议优先挂号：{briefData.suggested_department}</Tag>
              <Tag color={briefData.safety_passed ? 'green' : 'orange'}>
                安全护栏：{briefData.safety_passed ? '通过' : '已保守改写'}
              </Tag>
            </Space>
            <pre
              style={{
                whiteSpace: 'pre-wrap',
                background: '#f8fafc',
                border: '1px solid #e2e8f0',
                borderRadius: 8,
                padding: 14,
                maxHeight: 420,
                overflow: 'auto',
                fontSize: 13,
                lineHeight: 1.6,
              }}
            >
              {briefData.markdown}
            </pre>
          </Space>
        ) : null}
      </Modal>

      {/* 隐私脱敏导出弹窗 */}
      <Modal
        title="PII 隐私脱敏健康档案（可安全分享给医生或云端大模型）"
        open={exportOpen}
        width={760}
        onCancel={() => setExportOpen(false)}
        footer={[
          <Button
            key="copy"
            icon={<CopyOutlined />}
            disabled={!exportData}
            onClick={() => exportData && void copyText(exportData.markdown, '脱敏健康档案')}
          >
            复制脱敏 Markdown
          </Button>,
          <Button
            key="dl"
            type="primary"
            icon={<DownloadOutlined />}
            disabled={!exportData}
            onClick={() =>
              exportData && downloadMarkdown(`redacted-health-${activeMemberId}.md`, exportData.markdown)
            }
          >
            下载 .md
          </Button>,
        ]}
      >
        {exportLoading ? (
          <div style={{ textAlign: 'center', padding: 36 }}><Spin /></div>
        ) : exportData ? (
          <pre
            style={{
              whiteSpace: 'pre-wrap',
              background: '#f8fafc',
              border: '1px solid #e2e8f0',
              borderRadius: 8,
              padding: 14,
              maxHeight: 460,
              overflow: 'auto',
              fontSize: 13,
              lineHeight: 1.6,
            }}
          >
            {exportData.markdown}
          </pre>
        ) : null}
      </Modal>
    </div>
  );
}
