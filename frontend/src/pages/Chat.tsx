import { useEffect, useRef, useState } from 'react';
import {
  Alert,
  Button,
  Card,
  Descriptions,
  Input,
  List,
  message,
  Space,
  Spin,
  Tag,
  Tooltip,
  Typography,
} from 'antd';
import {
  SendOutlined,
  AimOutlined,
  SafetyCertificateOutlined,
  RobotOutlined,
  UserOutlined,
} from '@ant-design/icons';
import { chat, chatStream, routeQuery } from '../api';
import { useProfiles } from '../context/ProfileContext';
import type {
  ChatRequest,
  ChatResponse,
  DoneStreamEvent,
  FeedbackInfo,
  ReferenceItem,
  RouteStreamEvent,
  RoutingResponse,
  SafetyCheckResult,
} from '../types/api';

const { TextArea } = Input;

interface ChatMetaData {
  department?: string;
  agent_used?: string;
  intent_distribution?: Record<string, number> | null;
  references?: ReferenceItem[];
  safety_check?: SafetyCheckResult;
  feedback_info?: FeedbackInfo;
  trace_id?: string | null;
  stage_timings_ms?: Record<string, number>;
  route?: RouteStreamEvent;
}

interface ChatItem {
  role: 'user' | 'assistant';
  content: string;
  streaming?: boolean;
  stageText?: string;
  route?: RouteStreamEvent;
  meta?: ChatMetaData | null;
  error?: string | null;
}

function pickTopIntent(distribution?: Record<string, number> | null): [string, number] | null {
  if (!distribution || typeof distribution !== 'object') return null;
  return Object.entries(distribution).sort((a, b) => b[1] - a[1])[0] || null;
}

export default function Chat() {
  const { activeMemberId } = useProfiles();
  const [input, setInput] = useState('');
  const [patientId, setPatientId] = useState(activeMemberId);
  const [messages, setMessages] = useState<ChatItem[]>([]);

  useEffect(() => {
    if (activeMemberId) {
      setPatientId(activeMemberId);
    }
  }, [activeMemberId]);
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [sending, setSending] = useState(false);

  const [routing, setRouting] = useState<RoutingResponse | null>(null);
  const [routingLoading, setRoutingLoading] = useState(false);

  const bottomRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages]);

  const send = async () => {
    const text = input.trim();
    if (!text || sending) return;
    setInput('');

    const body: ChatRequest = { message: text, include_history: true };
    if (sessionId) body.session_id = sessionId;
    if (patientId.trim()) body.patient_id = patientId.trim();

    setMessages((prev) => [
      ...prev,
      { role: 'user', content: text },
      { role: 'assistant', content: '', streaming: true, stageText: '正在分诊路由…', meta: null, error: null },
    ]);
    setSending(true);

    const updateLast = (fn: (item: ChatItem) => ChatItem) =>
      setMessages((prev) => {
        const next = [...prev];
        const idx = next.length - 1;
        if (idx >= 0 && next[idx] && next[idx].streaming) {
          next[idx] = fn(next[idx]);
        }
        return next;
      });

    try {
      await chatStream(body, {
        onRoute: (evt) =>
          updateLast((m) => ({
            ...m,
            route: evt,
            stageText: `已分诊至 ${evt.routed_department}，正在检索医学证据…`,
          })),
        onRetrieval: (evt) =>
          updateLast((m) => ({
            ...m,
            stageText: evt.count > 0 ? `已检索 ${evt.count} 条证据，正在生成回答…` : '正在生成回答…',
          })),
        onDelta: (c) => updateLast((m) => ({ ...m, stageText: undefined, content: m.content + c })),
        onReplace: (finalContent) => updateLast((m) => ({ ...m, content: finalContent })),
        onDone: (evt: DoneStreamEvent) => {
          updateLast((m) => ({
            ...m,
            streaming: false,
            stageText: undefined,
            content: evt.reply ?? m.content,
            meta: {
              department: evt.department,
              agent_used: evt.agent_used,
              intent_distribution: evt.intent_distribution,
              references: evt.references,
              safety_check: evt.safety_check,
              feedback_info: evt.feedback_info,
              trace_id: evt.trace_id,
              stage_timings_ms: evt.stage_timings_ms,
              route: m.route,
            },
          }));
          if (evt.session_id) setSessionId(evt.session_id);
        },
        onError: (err) => {
          throw err;
        },
      });
    } catch {
      try {
        const data: ChatResponse = await chat(body);
        updateLast((m) => ({
          ...m,
          streaming: false,
          stageText: undefined,
          meta: {
            department: data.department,
            agent_used: data.agent_used,
            intent_distribution: data.intent_distribution,
            references: data.references,
            safety_check: data.safety_check,
            feedback_info: data.feedback_info,
            trace_id: data.trace_id,
            stage_timings_ms: data.stage_timings_ms,
          },
          content: data.reply || m.content,
        }));
        if (data.session_id) setSessionId(data.session_id);
      } catch (err2) {
        const msg = err2 instanceof Error ? err2.message : String(err2);
        updateLast((m) => ({ ...m, streaming: false, stageText: undefined, error: msg }));
      }
    } finally {
      setSending(false);
    }
  };

  const doRouting = async () => {
    const text = input.trim();
    if (!text) {
      message.warning('请先输入要分诊的问题');
      return;
    }
    setRoutingLoading(true);
    try {
      const body: { query: string; patient_id?: string } = { query: text };
      if (patientId.trim()) body.patient_id = patientId.trim();
      const data = await routeQuery(body);
      setRouting(data);
    } catch (err) {
      message.error(err instanceof Error ? err.message : String(err));
    } finally {
      setRoutingLoading(false);
    }
  };

  const top = routing ? pickTopIntent(routing.intent_distribution) : null;

  return (
    <div className="page-stack">
      <Card size="small" style={{ marginBottom: 16 }}>
        <Space wrap>
          <Input
            placeholder="患者编号（可选，例如 P001）"
            value={patientId}
            onChange={(e) => setPatientId(e.target.value)}
            style={{ width: 220 }}
            allowClear
          />
          {sessionId && <Tag color="blue">会话 ID：{sessionId.slice(0, 12)}</Tag>}
          <Typography.Text type="secondary">会话在内存中保存，刷新后重置</Typography.Text>
        </Space>
      </Card>

      {routing && (
        <Card size="small" title="分诊路由结果" style={{ marginBottom: 16 }}>
          <Descriptions column={3} size="small" bordered>
            <Descriptions.Item label="建议科室">
              <Tag color="geekblue">{routing.routed_department}</Tag>
            </Descriptions.Item>
            <Descriptions.Item label="置信度">
              {top ? `${top[0]} ${Math.round(top[1] * 100)}%` : `${Math.round(routing.confidence * 100)}%`}
            </Descriptions.Item>
            <Descriptions.Item label="人工复核">
              {routing.human_review_required ? <Tag color="orange">建议人工复核</Tag> : <Tag color="green">正常</Tag>}
            </Descriptions.Item>
            <Descriptions.Item label="分诊说明" span={3}>
              {routing.reasoning || '—'}
            </Descriptions.Item>
          </Descriptions>
        </Card>
      )}

      <Card
        title={<Space><RobotOutlined /> 健康流智能助手</Space>}
        extra={
          <Space>
            <Button icon={<AimOutlined />} loading={routingLoading} onClick={doRouting}>仅分诊</Button>
            <Button type="primary" icon={<SendOutlined />} loading={sending} onClick={send}>发送</Button>
          </Space>
        }
      >
        <div className="chat-window">
          {messages.length === 0 && (
            <div className="chat-empty">
              <RobotOutlined style={{ fontSize: 40, color: '#1677ff' }} />
              <Typography.Text type="secondary">
                你好！我是健康流智能助手，可以帮你解读体检报告、分诊科室、解答健康问题。
              </Typography.Text>
            </div>
          )}
          {messages.map((m, i) => (
            <div key={i} className={`chat-msg ${m.role}`}>
              <div className={`chat-avatar ${m.role}`}>
                {m.role === 'user' ? <UserOutlined /> : <RobotOutlined />}
              </div>
              <div className="chat-body">
                <div className={`chat-bubble ${m.role}`}>
                  {m.role === 'assistant' && m.streaming && (
                    <Spin size="small" style={{ marginRight: 8 }} />
                  )}
                  {m.content || (m.streaming ? m.stageText || '正在思考…' : '')}
                </div>
                {m.error && <Alert style={{ marginTop: 6 }} type="error" showIcon title={m.error} />}
                {m.role === 'assistant' && !m.streaming && !m.error && m.meta && (
                  <ChatMeta meta={m.meta} />
                )}
              </div>
            </div>
          ))}
          <div ref={bottomRef} />
        </div>

        <TextArea
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="输入你的健康问题，Enter 发送，Shift+Enter 换行"
          autoSize={{ minRows: 2, maxRows: 6 }}
          style={{ marginTop: 16 }}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && !e.shiftKey) {
              e.preventDefault();
              void send();
            }
          }}
        />
      </Card>
    </div>
  );
}

function ChatMeta({ meta }: { meta: ChatMetaData }) {
  const safety = meta.safety_check;
  const red = Boolean(safety?.red_flag);
  const agent = meta.agent_used;
  const dept = meta.department || meta.route?.routed_department;
  const topIntent = pickTopIntent(meta.intent_distribution);
  const refs = Array.isArray(meta.references) ? meta.references : [];
  const timings = meta.stage_timings_ms;
  const totalMs = timings?.total;
  const timingBreakdown = timings
    ? Object.entries(timings)
        .map(([k, v]) => `${k}: ${Math.round(v)}ms`)
        .join(' | ')
    : '';

  return (
    <div className="chat-meta">
      <Space wrap size={[6, 6]} style={{ marginBottom: 6 }}>
        {dept && <Tag color="geekblue">分诊科室：{dept}</Tag>}
        {agent && <Tag color="purple">Agent：{agent}</Tag>}
        {topIntent && <Tag color="cyan">置信度：{topIntent[0]} {Math.round(topIntent[1] * 100)}%</Tag>}
        {meta.feedback_info && (
          <Tag color={meta.feedback_info.consistency_check === 'PASS' ? 'blue' : 'orange'}>
            一致性：{meta.feedback_info.consistency_check}
          </Tag>
        )}
        {meta.trace_id && (
          <Tooltip title={timingBreakdown || meta.trace_id}>
            <Tag>
              Trace：{meta.trace_id}
              {totalMs !== undefined ? ` (${Math.round(totalMs)}ms)` : ''}
            </Tag>
          </Tooltip>
        )}
        {safety &&
          (red ? (
            <Tag color="red" icon={<SafetyCertificateOutlined />}>安全校验：🚩 红旗</Tag>
          ) : (
            <Tag color="green" icon={<SafetyCertificateOutlined />}>安全校验：✓ 通过</Tag>
          ))}
      </Space>
      {safety && Array.isArray(safety.warnings) && safety.warnings.length > 0 && (
        <Typography.Paragraph type="warning" style={{ marginBottom: 6 }}>
          安全警告：{safety.warnings.join('；')}
        </Typography.Paragraph>
      )}
      {refs.length > 0 && (
        <List<ReferenceItem>
          size="small"
          header={<Typography.Text strong>参考证据</Typography.Text>}
          dataSource={refs}
          renderItem={(r) => (
            <List.Item>
              <Space direction="vertical" size={0}>
                <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                  [{r.type}] {r.source_id || '—'} {r.score != null ? `得分 ${Number(r.score).toFixed(3)}` : ''}
                </Typography.Text>
                <Typography.Text style={{ fontSize: 12 }}>{r.content || '—'}</Typography.Text>
              </Space>
            </List.Item>
          )}
        />
      )}
    </div>
  );
}
