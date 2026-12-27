import type { components } from './openapi';

export type ChatRequest = components['schemas']['ChatRequest'];
export type ChatResponse = components['schemas']['ChatResponse'];
export type AuditTraceResponse = components['schemas']['AuditTraceResponse'];
export type AuditTraceListResponse = components['schemas']['AuditTraceListResponse'];
export type RoutingRequest = components['schemas']['RoutingRequest'];
export type RoutingResponse = components['schemas']['RoutingResponse'];
export type ReferenceItem = components['schemas']['ReferenceItem'];
export type SafetyCheckResult = components['schemas']['SafetyCheckResult'];
export type FeedbackInfo = components['schemas']['FeedbackInfo'];
export type MetricRecord = components['schemas']['MetricRecord'];
export type MedicalReportResponse = components['schemas']['MedicalReportResponse'];

export interface HealthResponse {
  status: string;
  version?: string;
  service?: string;
  database?: string;
}

export interface ReadyResponse {
  status: string;
  database: string;
  milvus: string;
  neo4j: string;
}

export interface DeleteReportResponse {
  message?: string;
  report_id?: number;
}

export interface TrainingTaskItem {
  task_id: string;
  task_type: string;
  status: string;
  progress: number;
  params?: Record<string, unknown> | null;
  output_path?: string | null;
  model_path?: string | null;
  stats?: Record<string, unknown> | null;
  error?: string | null;
  created_at?: string | null;
  updated_at?: string | null;
}

export interface TrainingTaskListResponse {
  tasks: TrainingTaskItem[];
  count: number;
}

export interface CancelTaskResponse {
  message: string;
  task_id: string;
}

export interface MetricAnomalyItem {
  metric_name: string;
  metric_value: string;
  unit?: string | null;
  reference_range?: string | null;
  abnormal_flag?: string | null;
  severity?: string | null;
  report_id: number;
  note?: string | null;
}

export interface MetricAnomaliesResponse {
  patient_id: string;
  summary?: string;
  anomalies: MetricAnomalyItem[];
}

export interface MetricTrendPoint {
  report_id: number;
  exam_date: string;
  value: string | number;
  unit?: string | null;
  reference_range?: string | null;
  trend?: string | null;
  abnormal_flag?: string | null;
}

export interface MetricTrendStatistics {
  count?: number;
  average?: number | string;
  min?: number | string;
  max?: number | string;
  overall_trend?: string;
}

export interface MetricTrendResponse {
  patient_id: string;
  metric_name: string;
  data_points: MetricTrendPoint[];
  statistics?: MetricTrendStatistics;
  summary?: string;
}

export interface MetricSearchItem {
  metric_name: string;
  metric_value: string;
  unit?: string | null;
  reference_range?: string | null;
  abnormal_flag?: string | null;
  report_id: number;
  exam_date?: string | null;
}

export interface MetricSearchResponse {
  metrics: MetricSearchItem[];
  count?: number;
}

export interface KgDepartmentResponse {
  symptom: string;
  department?: string | null;
  source?: string | null;
}

export interface ReportMetricRow extends MetricRecord {
  report_id?: number;
}

export interface RouteStreamEvent {
  type: 'route';
  routed_department: string;
  intent_distribution?: Record<string, number>;
  confidence?: number;
  reasoning?: string;
  low_confidence?: boolean;
  human_review_required?: boolean;
  risk_level?: string;
}

export interface RetrievalStreamEvent {
  type: 'retrieval';
  count: number;
  references: ReferenceItem[];
}

export interface DeltaStreamEvent {
  type: 'delta';
  content: string;
}

export interface ReplaceStreamEvent {
  type: 'replace';
  content: string;
}

export interface DoneStreamEvent {
  type: 'done';
  session_id: string;
  trace_id?: string;
  stage_timings_ms?: Record<string, number>;
  reply?: string;
  department: string;
  agent_used: string;
  intent_distribution?: Record<string, number> | null;
  references?: ReferenceItem[];
  safety_check?: SafetyCheckResult;
  feedback_info?: FeedbackInfo;
}

export interface ErrorStreamEvent {
  type: 'error';
  message?: string;
  content?: string;
}

export type ChatStreamEvent =
  | RouteStreamEvent
  | RetrievalStreamEvent
  | DeltaStreamEvent
  | ReplaceStreamEvent
  | DoneStreamEvent
  | ErrorStreamEvent;

export interface ChatStreamCallbacks {
  onRoute?: (event: RouteStreamEvent) => void;
  onRetrieval?: (event: RetrievalStreamEvent) => void;
  onDelta?: (content: string) => void;
  onReplace?: (content: string) => void;
  onDone?: (event: DoneStreamEvent) => void;
  onError?: (error: Error) => void;
}
