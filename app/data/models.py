"""SQLAlchemy persistence models."""

from datetime import datetime

from sqlalchemy import Boolean, Column, DateTime, Float, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import declarative_base, relationship


Base = declarative_base()


class MedicalReport(Base):
    __tablename__ = "medical_reports"

    id = Column(Integer, primary_key=True, autoincrement=True)
    patient_id = Column(String(64), nullable=False, index=True)
    report_type = Column(String(32))
    file_url = Column(String(512))
    parsed_content = Column(JSON)
    exam_date = Column(DateTime)
    department = Column(String(64))
    created_at = Column(DateTime, default=datetime.now)

    metrics = relationship("MetricRecord", back_populates="report", cascade="all, delete-orphan")


class MetricRecord(Base):
    __tablename__ = "metric_records"

    id = Column(Integer, primary_key=True, autoincrement=True)
    report_id = Column(Integer, ForeignKey("medical_reports.id"), nullable=False)
    metric_name = Column(String(128))
    metric_value = Column(String(64))
    unit = Column(String(32))
    reference_range = Column(String(64))
    trend = Column(String(16))
    abnormal_flag = Column(String(8))
    bbox = Column(JSON)
    bbox_normalized = Column(JSON)
    page_number = Column(Integer)
    evidence_text = Column(Text)
    source_id = Column(String(128))

    report = relationship("MedicalReport", back_populates="metrics")


class ChatSession(Base):
    __tablename__ = "chat_sessions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    patient_id = Column(String(64), nullable=False, index=True)
    current_department = Column(String(64))
    agent_type = Column(String(64))
    conversation_summary = Column(Text)
    created_at = Column(DateTime, default=datetime.now)

    messages = relationship("ChatMessage", back_populates="session", cascade="all, delete-orphan")
    routing_logs = relationship("RoutingLog", back_populates="session", cascade="all, delete-orphan")


class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id = Column(Integer, primary_key=True, autoincrement=True)
    session_id = Column(Integer, ForeignKey("chat_sessions.id"), nullable=False)
    role = Column(String(16))
    content = Column(Text)
    referenced_metrics = Column(JSON)
    safety_check_result = Column(String(16))
    created_at = Column(DateTime, default=datetime.now)

    session = relationship("ChatSession", back_populates="messages")


class RoutingLog(Base):
    __tablename__ = "routing_logs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    session_id = Column(Integer, ForeignKey("chat_sessions.id"), nullable=False)
    user_query = Column(Text)
    intent_distribution = Column(JSON)
    routed_department = Column(String(64))
    confidence = Column(String(32))
    created_at = Column(DateTime, default=datetime.now)

    session = relationship("ChatSession", back_populates="routing_logs")


class TrainingTask(Base):
    __tablename__ = "training_tasks"

    task_id = Column(String(64), primary_key=True)
    task_type = Column(String(32), nullable=False, index=True)
    status = Column(String(32), nullable=False, default="QUEUED", index=True)
    progress = Column(Float, nullable=False, default=0.0)
    params = Column(JSON)
    output_path = Column(String(512))
    model_path = Column(String(512))
    stats = Column(JSON)
    error = Column(Text)
    created_at = Column(DateTime, default=datetime.now, index=True)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)


class AuditTrace(Base):
    __tablename__ = "audit_traces"

    trace_id = Column(String(64), primary_key=True)
    session_id = Column(Integer, ForeignKey("chat_sessions.id"), nullable=True, index=True)
    patient_id = Column(String(64), nullable=True, index=True)
    user_query = Column(Text, nullable=False)
    routed_department = Column(String(64))
    agent_used = Column(String(64))
    confidence = Column(Float)
    human_review_required = Column(Boolean, default=False)
    risk_level = Column(String(32))
    stage_timings_ms = Column(JSON)
    evidence_snapshot = Column(JSON)
    recursion_depth = Column(Integer, default=0)
    evidence_score = Column(Float)
    contradictions = Column(JSON)
    safety_passed = Column(Boolean, default=True, index=True)
    safety_red_flag = Column(Boolean, default=False, index=True)
    safety_warnings = Column(JSON)
    stream_mode = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.now, index=True)


class ReportChunk(Base):
    """Local-First SQLite text/vector index chunk for zero-dependency RAG."""

    __tablename__ = "report_chunks"

    id = Column(Integer, primary_key=True, autoincrement=True)
    report_id = Column(Integer, ForeignKey("medical_reports.id"), nullable=False, index=True)
    patient_id = Column(String(64), nullable=False, index=True)
    department = Column(String(64), nullable=True, index=True)
    chunk_index = Column(Integer, nullable=False, default=0)
    content = Column(Text, nullable=False)
    embedding = Column(JSON, nullable=True)
    created_at = Column(DateTime, default=datetime.now, index=True)


class FamilyMember(Base):
    """Local-First family profile space (compatible with patient_id)."""

    __tablename__ = "family_members"

    member_id = Column(String(64), primary_key=True)
    name = Column(String(64), nullable=False)
    relation = Column(String(32), nullable=False, default="本人")
    sex = Column(String(16), nullable=True)
    birth_year = Column(Integer, nullable=True)
    notes = Column(Text, nullable=True)
    is_demo = Column(Boolean, default=False, index=True)
    created_at = Column(DateTime, default=datetime.now, index=True)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)
