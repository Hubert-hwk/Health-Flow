// api.ts —— 所有后端请求的集中强类型封装。
// 统一使用相对路径 /api/...，由 Vite 开发服务器代理到 http://localhost:8080，
// 从而避免跨域问题，并保证生产部署时可通过反向代理转发。

import type {
  AuditTraceListResponse,
  AuditTraceResponse,
  CancelTaskResponse,
  ChatRequest,
  ChatResponse,
  ChatStreamCallbacks,
  ChatStreamEvent,
  DeleteReportResponse,
  DemoSeedResponse,
  DoctorVisitBriefResponse,
  FamilyMemberCreatePayload,
  FamilyMemberSummary,
  FamilyProfileListResponse,
  HealthResponse,
  KgDepartmentResponse,
  MedicalReportResponse,
  MetricAnomaliesResponse,
  MetricSearchResponse,
  MetricTrendResponse,
  ReadyResponse,
  RedactedExportResponse,
  ReportMetricRow,
  RoutingRequest,
  RoutingResponse,
  SafetyCheckResult,
  SubclinicalTrendsResponse,
  TrainingTaskListResponse,
} from './types/api';

const BASE = '/api';

/**
 * 从非 2xx 响应中提取后端返回的错误信息（优先 detail 字段）。
 */
export async function parseError(res: Response): Promise<string> {
  let detail = `请求失败（HTTP ${res.status}）`;
  try {
    const data = (await res.json()) as { detail?: unknown; message?: unknown } | null;
    if (data && typeof data.detail === 'string') {
      detail = data.detail;
    } else if (data && data.detail !== undefined) {
      detail = JSON.stringify(data.detail);
    } else if (data && typeof data.message === 'string') {
      detail = data.message;
    }
  } catch {
    // 响应体不是 JSON，保留默认错误信息
  }
  return detail;
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const res = await fetch(`${BASE}${path}`, options);
  if (!res.ok) {
    throw new Error(await parseError(res));
  }
  if (res.status === 204) return null as T;
  const contentType = res.headers.get('content-type') || '';
  if (contentType.includes('application/json')) return (await res.json()) as T;
  return (await res.text()) as T;
}

async function rawRequest<T>(path: string, options: RequestInit = {}): Promise<T> {
  const res = await fetch(path, options);
  if (!res.ok) {
    throw new Error(await parseError(res));
  }
  if (res.status === 204) return null as T;
  const contentType = res.headers.get('content-type') || '';
  if (contentType.includes('application/json')) return (await res.json()) as T;
  return (await res.text()) as T;
}

function jsonOptions(method: string, body: unknown): RequestInit {
  return {
    method,
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  };
}

/* ---------------- 系统状态 ---------------- */

export const getHealth = (): Promise<HealthResponse> => rawRequest<HealthResponse>('/health');

export const getReady = (): Promise<ReadyResponse> => rawRequest<ReadyResponse>('/ready');

/* ---------------- 报告 ---------------- */

export interface GetReportsParams {
  patient_id?: string;
  department?: string;
  limit?: number;
  offset?: number;
}

export function getReports({
  patient_id,
  department,
  limit,
  offset,
}: GetReportsParams = {}): Promise<MedicalReportResponse[] | { reports: MedicalReportResponse[] }> {
  const params = new URLSearchParams();
  if (patient_id) params.set('patient_id', patient_id);
  if (department) params.set('department', department);
  if (limit !== undefined) params.set('limit', String(limit));
  if (offset !== undefined) params.set('offset', String(offset));
  const qs = params.toString();
  return request<MedicalReportResponse[] | { reports: MedicalReportResponse[] }>(
    `/health/reports${qs ? `?${qs}` : ''}`,
  );
}

export function uploadReport(formData: FormData): Promise<MedicalReportResponse> {
  return request<MedicalReportResponse>('/health/report/upload', {
    method: 'POST',
    body: formData,
  });
}

export const getReport = (id: number): Promise<MedicalReportResponse> =>
  request<MedicalReportResponse>(`/health/report/${id}`);

export const getReportMetrics = (id: number): Promise<ReportMetricRow[]> =>
  request<ReportMetricRow[]>(`/health/report/${id}/metrics`);

export const deleteReport = (reportId: number): Promise<DeleteReportResponse> =>
  request<DeleteReportResponse>(`/health/report/${reportId}`, { method: 'DELETE' });

/* ---------------- 指标分析 ---------------- */

export function getMetricTrend({
  patient_id,
  metric_name,
  days,
}: {
  patient_id?: string;
  metric_name?: string;
  days?: number;
} = {}): Promise<MetricTrendResponse> {
  const params = new URLSearchParams();
  if (patient_id) params.set('patient_id', patient_id);
  if (metric_name) params.set('metric_name', metric_name);
  if (days !== undefined) params.set('days', String(days));
  return request<MetricTrendResponse>(`/health/metric/trend?${params.toString()}`);
}

export function getMetricAnomalies({
  patient_id,
  days,
}: {
  patient_id?: string;
  days?: number;
} = {}): Promise<MetricAnomaliesResponse> {
  const params = new URLSearchParams();
  if (patient_id) params.set('patient_id', patient_id);
  if (days !== undefined) params.set('days', String(days));
  return request<MetricAnomaliesResponse>(`/health/metric/anomalies?${params.toString()}`);
}

export function getMetricSearch({
  patient_id,
  keyword,
  abnormal_only,
  limit,
}: {
  patient_id?: string;
  keyword?: string;
  abnormal_only?: boolean;
  limit?: number;
} = {}): Promise<MetricSearchResponse> {
  const params = new URLSearchParams();
  if (patient_id) params.set('patient_id', patient_id);
  if (keyword) params.set('keyword', keyword);
  if (abnormal_only) params.set('abnormal_only', 'true');
  if (limit !== undefined) params.set('limit', String(limit));
  return request<MetricSearchResponse>(`/health/metric/search?${params.toString()}`);
}

/* ---------------- 智能问答 ---------------- */

export const chat = (body: ChatRequest): Promise<ChatResponse> =>
  request<ChatResponse>('/health/chat', jsonOptions('POST', body));

export async function chatStream(
  body: ChatRequest,
  { onRoute, onRetrieval, onDelta, onReplace, onDone, onError }: ChatStreamCallbacks = {},
): Promise<void> {
  const res = await fetch(`${BASE}/health/chat/stream`, jsonOptions('POST', body));
  if (!res.ok) throw new Error(await parseError(res));
  if (!res.body) throw new Error('后端未返回流式响应体');

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const lines = buffer.split('\n');
    buffer = lines.pop() ?? '';
    for (const line of lines) {
      const trimmed = line.trim();
      if (!trimmed.startsWith('data:')) continue;
      const payload = trimmed.slice(5).trim();
      if (!payload) continue;
      let evt: ChatStreamEvent;
      try {
        evt = JSON.parse(payload) as ChatStreamEvent;
      } catch {
        continue;
      }
      if (evt.type === 'delta') {
        onDelta?.(evt.content ?? '');
      } else if (evt.type === 'replace') {
        onReplace?.(evt.content ?? '');
      } else if (evt.type === 'route') {
        onRoute?.(evt);
      } else if (evt.type === 'retrieval') {
        onRetrieval?.(evt);
      } else if (evt.type === 'done') {
        onDone?.(evt);
      } else if (evt.type === 'error') {
        onError?.(new Error(evt.message || evt.content || '流式响应出错'));
      }
    }
  }
}

export const routeQuery = (body: RoutingRequest): Promise<RoutingResponse> =>
  request<RoutingResponse>('/health/routing', jsonOptions('POST', body));

export function safetyCheck(content: string): Promise<SafetyCheckResult> {
  const params = new URLSearchParams({ content: content || '' });
  return request<SafetyCheckResult>(`/health/safety/check?${params.toString()}`);
}

export function getAuditTraces({
  patient_id,
  session_id,
  red_flag_only,
  limit,
}: {
  patient_id?: string;
  session_id?: string;
  red_flag_only?: boolean;
  limit?: number;
} = {}): Promise<AuditTraceListResponse> {
  const params = new URLSearchParams();
  if (patient_id) params.set('patient_id', patient_id);
  if (session_id) params.set('session_id', session_id);
  if (red_flag_only) params.set('red_flag_only', 'true');
  if (limit !== undefined) params.set('limit', String(limit));
  const qs = params.toString();
  return request<AuditTraceListResponse>(`/health/traces${qs ? `?${qs}` : ''}`);
}

export const getAuditTrace = (traceId: string): Promise<AuditTraceResponse> =>
  request<AuditTraceResponse>(`/health/traces/${encodeURIComponent(traceId)}`);

/* ---------------- 知识图谱 ---------------- */

export const kgDepartment = (symptom: string): Promise<KgDepartmentResponse> =>
  request<KgDepartmentResponse>(`/health/kg/department/${encodeURIComponent(symptom)}`);

/* ---------------- 训练任务 ---------------- */

export const getTrainingTasks = (): Promise<TrainingTaskListResponse> =>
  request<TrainingTaskListResponse>('/health/train/tasks');

export const cancelTrainingTask = (taskId: string): Promise<CancelTaskResponse> =>
  request<CancelTaskResponse>(`/health/train/task/${encodeURIComponent(taskId)}`, {
    method: 'DELETE',
  });

/* ---------------- 家庭成员档案、Demo 与就诊简报 ---------------- */

export const getProfiles = (): Promise<FamilyProfileListResponse> =>
  request<FamilyProfileListResponse>('/health/profiles');

export const upsertProfile = (payload: FamilyMemberCreatePayload): Promise<FamilyMemberSummary> =>
  request<FamilyMemberSummary>('/health/profiles', jsonOptions('POST', payload));

export const deleteProfile = (memberId: string): Promise<{ message: string; member_id: string }> =>
  request<{ message: string; member_id: string }>(`/health/profiles/${encodeURIComponent(memberId)}`, {
    method: 'DELETE',
  });

export const seedDemoProfiles = (): Promise<DemoSeedResponse> =>
  request<DemoSeedResponse>('/health/demo/seed', { method: 'POST' });

export function getVisitBrief(
  memberId: string,
  chiefComplaint?: string,
): Promise<DoctorVisitBriefResponse> {
  const params = new URLSearchParams();
  if (chiefComplaint && chiefComplaint.trim()) params.set('chief_complaint', chiefComplaint.trim());
  const qs = params.toString();
  return request<DoctorVisitBriefResponse>(
    `/health/profiles/${encodeURIComponent(memberId)}/visit-brief${qs ? `?${qs}` : ''}`,
  );
}

export function getRedactedExport(
  memberId: string,
  fmt: 'markdown' | 'json' = 'markdown',
): Promise<RedactedExportResponse> {
  const params = new URLSearchParams({ fmt });
  return request<RedactedExportResponse>(
    `/health/profiles/${encodeURIComponent(memberId)}/export-redacted?${params.toString()}`,
  );
}

export function getSubclinicalTrends(
  patientId: string,
  days = 1460,
): Promise<SubclinicalTrendsResponse> {
  const params = new URLSearchParams({ patient_id: patientId, days: String(days) });
  return request<SubclinicalTrendsResponse>(`/health/metric/subclinical?${params.toString()}`);
}
