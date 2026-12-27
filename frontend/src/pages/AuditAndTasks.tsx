import { useCallback, useEffect, useState } from 'react';
import {
  Alert,
  Button,
  Card,
  Descriptions,
  Drawer,
  Input,
  List,
  message,
  Popconfirm,
  Progress,
  Space,
  Switch,
  Table,
  Tabs,
  Tag,
  Typography,
} from 'antd';
import type { TableColumnsType } from 'antd';
import {
  AuditOutlined,
  EyeOutlined,
  ReloadOutlined,
  StopOutlined,
} from '@ant-design/icons';
import { cancelTrainingTask, getAuditTraces, getTrainingTasks } from '../api';
import { useProfiles } from '../context/ProfileContext';
import type { AuditTraceResponse, ReferenceItem, TrainingTaskItem } from '../types/api';

const TASK_STATUS_COLOR: Record<string, string> = {
  QUEUED: 'default',
  STARTING: 'processing',
  PREPARING: 'processing',
  DOWNLOADING: 'processing',
  PROCESSING: 'processing',
  GENERATING: 'processing',
  TRAINING: 'processing',
  CHECKPOINTING: 'processing',
  VALIDATING: 'processing',
  COMPLETED: 'success',
  FAILED: 'error',
  CANCELLED: 'warning',
};

export default function AuditAndTasks() {
  const { activeMemberId } = useProfiles();
  // 审计追踪状态
  const [patientId, setPatientId] = useState(activeMemberId);
  const [redFlagOnly, setRedFlagOnly] = useState(false);

  useEffect(() => {
    setPatientId(activeMemberId);
  }, [activeMemberId]);
  const [traces, setTraces] = useState<AuditTraceResponse[]>([]);
  const [traceLoading, setTraceLoading] = useState(false);
  const [traceError, setTraceError] = useState('');
  const [activeTrace, setActiveTrace] = useState<AuditTraceResponse | null>(null);

  // 训练任务状态
  const [tasks, setTasks] = useState<TrainingTaskItem[]>([]);
  const [taskLoading, setTaskLoading] = useState(false);
  const [taskError, setTaskError] = useState('');

  const loadTraces = useCallback(async () => {
    setTraceLoading(true);
    setTraceError('');
    try {
      const data = await getAuditTraces({
        patient_id: patientId.trim() || undefined,
        red_flag_only: redFlagOnly || undefined,
        limit: 50,
      });
      setTraces(data.traces || []);
    } catch (err) {
      setTraceError(err instanceof Error ? err.message : String(err));
    } finally {
      setTraceLoading(false);
    }
  }, [patientId, redFlagOnly]);

  const loadTasks = useCallback(async () => {
    setTaskLoading(true);
    setTaskError('');
    try {
      const data = await getTrainingTasks();
      setTasks(data.tasks || []);
    } catch (err) {
      setTaskError(err instanceof Error ? err.message : String(err));
    } finally {
      setTaskLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadTraces();
    void loadTasks();
  }, [loadTraces, loadTasks]);

  const handleCancelTask = async (taskId: string) => {
    try {
      const res = await cancelTrainingTask(taskId);
      message.success(res.message || '任务已取消');
      void loadTasks();
    } catch (err) {
      message.error(err instanceof Error ? err.message : String(err));
    }
  };

  const traceColumns: TableColumnsType<AuditTraceResponse> = [
    { title: 'Trace ID', dataIndex: 'trace_id', width: 145 },
    { title: '患者', dataIndex: 'patient_id', width: 100, render: (v: string | null | undefined) => v || '—' },
    { title: '问题摘要', dataIndex: 'user_query', ellipsis: true },
    {
      title: '科室',
      dataIndex: 'routed_department',
      width: 100,
      render: (v: string | null | undefined) => (v ? <Tag color="geekblue">{v}</Tag> : '—'),
    },
    {
      title: '总耗时',
      key: 'total_ms',
      width: 95,
      render: (_: unknown, row) => {
        const ms = row.stage_timings_ms?.total;
        return ms !== undefined ? `${Math.round(ms)}ms` : '—';
      },
    },
    {
      title: '安全校验',
      key: 'safety',
      width: 105,
      render: (_: unknown, row) =>
        row.safety_red_flag ? (
          <Tag color="red">🚩 红旗</Tag>
        ) : row.safety_passed ? (
          <Tag color="green">通过</Tag>
        ) : (
          <Tag color="orange">拦截</Tag>
        ),
    },
    {
      title: '模式',
      dataIndex: 'stream_mode',
      width: 75,
      render: (v: boolean) => (v ? <Tag color="blue">SSE</Tag> : <Tag>同步</Tag>),
    },
    {
      title: '时间',
      dataIndex: 'created_at',
      width: 165,
      render: (v: string | null | undefined) => (v ? new Date(v).toLocaleString() : '—'),
    },
    {
      title: '操作',
      key: 'actions',
      width: 85,
      render: (_: unknown, row) => (
        <Button size="small" icon={<EyeOutlined />} onClick={() => setActiveTrace(row)}>
          详情
        </Button>
      ),
    },
  ];

  const taskColumns: TableColumnsType<TrainingTaskItem> = [
    {
      title: '任务 ID',
      dataIndex: 'task_id',
      width: 160,
      ellipsis: true,
    },
    {
      title: '类型',
      dataIndex: 'task_type',
      width: 95,
      render: (v: string) => <Tag color="blue">{v}</Tag>,
    },
    {
      title: '状态',
      dataIndex: 'status',
      width: 120,
      render: (v: string) => <Tag color={TASK_STATUS_COLOR[v] || 'default'}>{v}</Tag>,
    },
    {
      title: '进度',
      dataIndex: 'progress',
      width: 150,
      render: (v: number) => <Progress percent={Math.round((v || 0) * 100)} size="small" />,
    },
    {
      title: '更新时间',
      dataIndex: 'updated_at',
      width: 170,
      render: (v: string | null | undefined) => (v ? new Date(v).toLocaleString() : '—'),
    },
    {
      title: '产物 / 错误',
      key: 'output',
      ellipsis: true,
      render: (_: unknown, row) => row.error || row.model_path || row.output_path || '—',
    },
    {
      title: '操作',
      key: 'actions',
      width: 95,
      render: (_: unknown, row) => {
        const terminal = row.status === 'COMPLETED' || row.status === 'FAILED' || row.status === 'CANCELLED';
        return (
          <Popconfirm
            title="确定取消该训练任务？"
            disabled={terminal}
            onConfirm={() => handleCancelTask(row.task_id)}
          >
            <Button size="small" danger icon={<StopOutlined />} disabled={terminal}>
              取消
            </Button>
          </Popconfirm>
        );
      },
    },
  ];

  return (
    <div className="page-stack">
      <Tabs
        items={[
          {
            key: 'traces',
            label: (
              <Space size={6}>
                <AuditOutlined />
                问答审计追踪（{traces.length}）
              </Space>
            ),
            children: (
              <Card
                title="全链路问答审计记录"
                extra={
                  <Space wrap>
                    <Input
                      placeholder="按患者编号筛选"
                      value={patientId}
                      onChange={(e) => setPatientId(e.target.value)}
                      style={{ width: 170 }}
                      allowClear
                      onPressEnter={() => void loadTraces()}
                    />
                    <span>
                      仅红旗 <Switch size="small" checked={redFlagOnly} onChange={setRedFlagOnly} />
                    </span>
                    <Button
                      type="primary"
                      icon={<ReloadOutlined />}
                      loading={traceLoading}
                      onClick={() => void loadTraces()}
                    >
                      刷新
                    </Button>
                  </Space>
                }
              >
                {traceError && <Alert type="error" showIcon title={traceError} style={{ marginBottom: 12 }} />}
                <Table<AuditTraceResponse>
                  rowKey="trace_id"
                  columns={traceColumns}
                  dataSource={traces}
                  loading={traceLoading}
                  size="small"
                  scroll={{ x: 980 }}
                  pagination={{ pageSize: 10 }}
                  locale={{ emptyText: '暂无审计记录，发起一次智能问答后将自动落库' }}
                />
              </Card>
            ),
          },
          {
            key: 'tasks',
            label: `训练任务监控（${tasks.length}）`,
            children: (
              <Card
                title="持久化训练任务队列"
                extra={
                  <Button
                    type="primary"
                    icon={<ReloadOutlined />}
                    loading={taskLoading}
                    onClick={() => void loadTasks()}
                  >
                    刷新
                  </Button>
                }
              >
                {taskError && <Alert type="error" showIcon title={taskError} style={{ marginBottom: 12 }} />}
                <Table<TrainingTaskItem>
                  rowKey="task_id"
                  columns={taskColumns}
                  dataSource={tasks}
                  loading={taskLoading}
                  size="small"
                  scroll={{ x: 860 }}
                  pagination={{ pageSize: 10 }}
                  locale={{ emptyText: '暂无训练任务记录' }}
                />
              </Card>
            ),
          },
        ]}
      />

      <Drawer
        title={activeTrace ? `审计详情 · ${activeTrace.trace_id}` : '审计详情'}
        size="large"
        open={Boolean(activeTrace)}
        onClose={() => setActiveTrace(null)}
      >
        {activeTrace && (
          <Space direction="vertical" style={{ width: '100%' }} size="middle">
            <Descriptions column={2} size="small" bordered>
              <Descriptions.Item label="Trace ID">{activeTrace.trace_id}</Descriptions.Item>
              <Descriptions.Item label="会话 ID">{activeTrace.session_id || '—'}</Descriptions.Item>
              <Descriptions.Item label="患者编号">{activeTrace.patient_id || '—'}</Descriptions.Item>
              <Descriptions.Item label="分诊科室">{activeTrace.routed_department || '—'}</Descriptions.Item>
              <Descriptions.Item label="执行 Agent">{activeTrace.agent_used || '—'}</Descriptions.Item>
              <Descriptions.Item label="置信度">
                {activeTrace.confidence != null ? `${Math.round(activeTrace.confidence * 100)}%` : '—'}
              </Descriptions.Item>
              <Descriptions.Item label="Self-Correction 深度">{activeTrace.recursion_depth}</Descriptions.Item>
              <Descriptions.Item label="证据引用得分">
                {activeTrace.evidence_score != null ? activeTrace.evidence_score.toFixed(2) : '—'}
              </Descriptions.Item>
              <Descriptions.Item label="用户问题" span={2}>
                {activeTrace.user_query}
              </Descriptions.Item>
            </Descriptions>

            <Card size="small" title="各阶段耗时（ms）">
              <Space wrap>
                {Object.entries(activeTrace.stage_timings_ms || {}).map(([stage, ms]) => (
                  <Tag key={stage} color={stage === 'total' ? 'blue' : 'default'}>
                    {stage}: {Math.round(ms)}ms
                  </Tag>
                ))}
              </Space>
            </Card>

            {activeTrace.safety_warnings && activeTrace.safety_warnings.length > 0 && (
              <Alert
                type="warning"
                showIcon
                title="安全护栏警告"
                description={activeTrace.safety_warnings.join('；')}
              />
            )}

            {activeTrace.contradictions && activeTrace.contradictions.length > 0 && (
              <Alert
                type="info"
                showIcon
                title="一致性检查发现的冲突"
                description={activeTrace.contradictions.join('；')}
              />
            )}

            <Card size="small" title={`召回证据快照（${activeTrace.evidence_snapshot?.length || 0}）`}>
              <List<ReferenceItem>
                size="small"
                dataSource={activeTrace.evidence_snapshot || []}
                locale={{ emptyText: '本次问答未命中外部证据' }}
                renderItem={(item) => (
                  <List.Item>
                    <Space direction="vertical" size={0}>
                      <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                        [{item.type}] {item.source_id || '—'}{' '}
                        {item.score != null ? `得分 ${Number(item.score).toFixed(3)}` : ''}
                      </Typography.Text>
                      <Typography.Text style={{ fontSize: 12 }}>{item.content || '—'}</Typography.Text>
                    </Space>
                  </List.Item>
                )}
              />
            </Card>
          </Space>
        )}
      </Drawer>
    </div>
  );
}
