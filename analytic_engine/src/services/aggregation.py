import json
from datetime import datetime, timedelta, timezone
from sqlalchemy import select, func, text
from sqlalchemy.dialects.postgresql import insert

from src.database.models import PageView, HourlyMetrics


async def hourly_rollups(session):

    lookback_cutoff = datetime.now(timezone.utc) - timedelta(hours=2)
    hour_expression = func.date_trunc('hour', PageView.timestamp)

    counts_query = (
        select(
            PageView.site_id,
            hour_expression.label("hour_bucket"),
            PageView.path,
            PageView.event_name,
            func.count(PageView.id).label("total_hits")
        )
        .where(PageView.timestamp >= lookback_cutoff)
        .group_by(PageView.site_id, hour_expression, PageView.path, PageView.event_name)
    )

    counts_result = await session.execute(counts_query)

    rows = counts_result.all()

    if rows:
        count_values = [
            {
                "site_id": r._mapping['site_id'],
                "target_hour": r._mapping['hour_bucket'],
                "path": r._mapping['path'],
                "metric_name": r._mapping['event_name'],
                "metric_value": r._mapping['total_hits']
            }
            for r in rows
        ]

        stmt = insert(HourlyMetrics).values(count_values)
        upsert_stmt = stmt.on_conflict_do_update(
            constraint="_site_hourly_metric_uc",
            set_=dict(metric_value=stmt.excluded.metric_value)
        )
        await session.execute(upsert_stmt)

    
    duration_query = (
        select(
            PageView.site_id,
            func.date_trunc("hour", PageView.timestamp).label("hour_bucket"),
            PageView.meta
        )
        .where(PageView.event_name=="time_spent")
        .where(PageView.timestamp >= lookback_cutoff)
    )

    duration_result = await session.execute(duration_query)

    site_hour_bins = {}

    for row in duration_result.all():
        try:
            meta_data = json.loads(row.meta) if isinstance(row.meta, str) else row.meta
            seconds = int(meta_data.get("duration_seconds", 0))
        except:
            seconds = 0

        if seconds <= 0:
            continue

        key = (row.site_id, row.hour_bucket)
        if key not in site_hour_bins:
            site_hour_bins[key] = []
        site_hour_bins[key].append(seconds)
    

    if site_hour_bins:
        duration_values = [
            {
                "site_id": site_id,
                "target_hour": hour_bucket,
                "path": "global",
                "metric_name": "avg_duration_seconds",
                "metric_value": int(sum(seconds_list) / len(seconds_list))
            }
            for (site_id, hour_bucket), seconds_list in site_hour_bins.items()
        ]

        stmt_dur = insert(HourlyMetrics).values(duration_values)
        upsert_dur = stmt_dur.on_conflict_do_update(
            constraint='_site_hourly_metric_uc',
            set_=dict(metric_value=stmt_dur.excluded.metric_value)
        )
        await session.execute(upsert_dur)