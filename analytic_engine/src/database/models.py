from datetime import datetime
from sqlalchemy import String, Text, DateTime, Index, text, DDLElement, event
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.ext.compiler import compiles
from typing import Optional

class Base(DeclarativeBase):
    pass

class PageView(Base):
    __tablename__ = "page_views"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    site_id: Mapped[str] = mapped_column(String(100), nullable=False)
    session_id: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    route_id: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=datetime.utcnow,
        nullable=False
    )
    path: Mapped[str] = mapped_column(Text, nullable=False)
    url: Mapped[str] = mapped_column(Text, nullable=False)
    referrer: Mapped[str] = mapped_column(Text, nullable=True)
    event_name: Mapped[str] = mapped_column(String(50), nullable=False, index=True) 
    meta: Mapped[str] = mapped_column(Text, nullable=True, default="{}") 
    user_hash: Mapped[str] = mapped_column(String(64), nullable=False)

    browser: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    os: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    device_type: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    country: Mapped[Optional[str]] = mapped_column(String(100), nullable=True, default="Unknown")

    __table_args__ = (
        Index("idx_page_views_route_event", "route_id", "event_name"),
    )

class HourlyMetrics(Base):
    __tablename__ = "hourly_metrics"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    site_id: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    target_hour: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    path: Mapped[str] = mapped_column(String(255), nullable=False)
    metric_name: Mapped[str] = mapped_column(String(50), nullable=False)
    metric_value: Mapped[int] = mapped_column(nullable=False)


# ── CODE-BASED VIEWS LIFECYCLE COMPILATION LAYER ─────────────────────────

class CreateView(DDLElement):
    def __init__(self, name, selectable):
        self.name = name
        self.selectable = selectable

class DropView(DDLElement):
    def __init__(self, name):
        self.name = name

@compiles(CreateView)
def _create_view(element, compiler, **kw):
    sql_compiler = compiler.dialect.statement_compiler(compiler.dialect, element.selectable)
    compiled_selectable = sql_compiler.process(element.selectable, literal_binds=True)
    return f"CREATE OR REPLACE VIEW {element.name} AS {compiled_selectable}"

@compiles(DropView)
def _drop_view(element, compiler, **kw):
    return f"DROP VIEW IF EXISTS {element.name}"

def view_factory(name, metadata, selectable):
    """
    Registers the view lifecycles using modern SQLAlchemy 2.0 Event Listeners.
    Replaces the deprecated `.execute_at()` method cleanly.
    """
    t = text(f"SELECT * FROM {name}").columns()
    
    event.listen(
        metadata, 
        "after_create", 
        CreateView(name, selectable)
    )
    event.listen(
        metadata, 
        "before_drop", 
        DropView(name)
    )
    return t


# ── VIEW 1: MACHINE LEARNING COMPOSITE FEATURES (XGBoost Training Input) ──
ml_selectable = text("""
    SELECT
        route_id,
        COUNT(*) FILTER (WHERE event_name = 'page_view') AS total_page_views,
        COUNT(DISTINCT user_hash) FILTER (WHERE event_name = 'button_click') AS total_clicks,
        ROUND(COALESCE(AVG(NULLIF((meta::json->>'duration_seconds')::NUMERIC, 0)) FILTER (WHERE event_name = 'section_view'), 0.0), 2) AS avg_dwell_time_seconds,
        ROUND(COALESCE(COUNT(*) FILTER (WHERE device_type = 'Mobile')::NUMERIC / NULLIF(COUNT(*), 0)::NUMERIC * 100, 0.0), 2) AS mobile_traffic_percentage,
        ROUND(COALESCE(COUNT(*) FILTER (WHERE country = 'India')::NUMERIC / NULLIF(COUNT(*), 0)::NUMERIC * 100, 0.0), 2) AS domestic_traffic_percentage
    FROM page_views
    WHERE route_id IS NOT NULL AND route_id <> 'global'
    GROUP BY route_id
""")
v_ml_features_composite = view_factory("v_ml_features_composite", Base.metadata, ml_selectable)


# ── VIEW 2: STRUCTURAL ZONE OPTIMIZATION (Content Prompt Input) ───────
section_selectable = text("""
    SELECT
        route_id,
        meta::json->>'section_id' AS section_id,
        COUNT(*) AS total_section_impressions,
        ROUND(COALESCE(AVG((meta::json->>'duration_seconds')::NUMERIC), 0.0), 2) AS avg_attention_span_seconds
    FROM page_views
    WHERE event_name = 'section_view' AND route_id <> 'global' AND meta::json->>'section_id' IS NOT NULL
    GROUP BY route_id, meta::json->>'section_id'
""")
v_section_optimization_signals = view_factory("v_section_optimization_signals", Base.metadata, section_selectable)