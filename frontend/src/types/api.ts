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
  local_rag?: string;
  local_kg?: string;
}

export interface FamilyMemberSummary {
  member_id: string;
  name: string;
  relation: string;
  sex?: string | null;
  birth_year?: number | null;
  notes?: string | null;
  is_demo: boolean;
  report_count: number;
  latest_exam_date?: string | null;
  latest_anomaly_count: number;
  subclinical_alert_count: number;
}

export interface FamilyProfileListResponse {
  profiles: FamilyMemberSummary[];
  count: number;
}

export interface FamilyMemberCreatePayload {
  member_id: string;
  name: string;
  relation?: string;
  sex?: string;
  birth_year?: number;
  notes?: string;
}

export interface DemoSeedResponse {
  seeded: boolean;
  created_members: number;
  created_reports: number;
  demo_member_ids: string[];
  message: string;
}

export interface SubclinicalAlert {
  metric_name: string;
  direction: 'rising' | 'falling';
  points: number;
  values: number[];
  dates: string[];
  unit?: string | null;
  reference_range?: string | null;
  change_percent: number;
  currently_abnormal: boolean;
  alert_level: 'high' | 'watch';
  message: string;
}

export interface SubclinicalTrendsResponse {
  patient_id: string;
  alerts: SubclinicalAlert[];
  count: number;
}

export interface DoctorVisitBriefResponse {
  patient_id: string;
  generated_at: string;
  suggested_department: string;
  triage: {
    department: string;
    confidence: number;
    human_review_required: boolean;
    reasoning: string;
  };
  latest_anomalies: Array<{
    canonical_name: string;
    metric_value: string;
    unit: string;
    reference_range: string;
    abnormal_flag: string;
  }>;
  subclinical_trends: SubclinicalAlert[];
  questions_for_doctor: string[];
  markdown: string;
  safety_passed: boolean;
}

export interface RedactedExportResponse {
  patient_id: string;
  format: 'markdown' | 'json';
  redacted: boolean;
  markdown: string;
  data: Record<string, unknown>;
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
