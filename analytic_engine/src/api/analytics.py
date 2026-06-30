from datetime import datetime, timedelta
from fastapi import APIRouter
from sqlalchemy import select, func

from src.database.session import async_session
from src.database.models import PageView, HourlyMetrics

router = APIRouter(prefix="/api")


@router.get("/stats")
async def get_dashboard_stats(site_id: str, days: int = 7):
    cutoff_time = datetime.utcnow() - timedelta(days=days)

    async with async_session() as session:

        # AGG SUMMARY
        metrics_query = (
            select(HourlyMetrics.metric_name, func.sum(HourlyMetrics.metric_value))
            .where(HourlyMetrics.site_id == site_id)
            .where(HourlyMetrics.target_hour >= cutoff_time)
            .group_by(HourlyMetrics.metric_name)
        )

        metrics_result = await session.execute(metrics_query)
        metrics_dict = {row[0]: row[1] for row in metrics_result.all()}

        total_views = metrics_dict.get("page_view", 0)
        total_clicks = metrics_dict.get("button_click", 0)
        avg_duration = metrics_dict.get("avg_duration_seconds", 0)


        unique_query = (
            select(func.count(func.distinct(PageView.user_hash)))
            .where(PageView.site_id == site_id)
            .where(PageView.timestamp >= cutoff_time)
        )

        unique_result = await session.execute(unique_query)
        unique_visitors = unique_result.scalar() or 0

        # TOP 10 PAGES VISITED
        paths_query = (
            select(
                PageView.path,
                func.count(PageView.id).label("pageviews")
            )
            .where(PageView.site_id == site_id)
            .where(PageView.timestamp >= cutoff_time)
            .where(PageView.event_name == "page_view")
            .group_by(PageView.path)
            .order_by(func.count(PageView.id).desc())
            .limit(10)
        )

        paths_result = await session.execute(paths_query)


        # TIMELINE TRENDS
        events_query = (
            select(PageView.event_name, PageView.meta, PageView.timestamp)
            .where(PageView.site_id == site_id)
            .where(PageView.timestamp >= cutoff_time)
        )

        events_res = await session.execute(events_query)


        #DEVICE METRICS
        total_unique_users = unique_visitors if unique_visitors>0 else 1

        device_query = (
            select(PageView.device_type, func.count(func.distinct(PageView.user_hash)))
            .where(PageView.site_id==site_id)
            .where(PageView.timestamp >= cutoff_time)
            .group_by(PageView.device_type)
        )

        device_result = await session.execute(device_query)
        device_breakdown = {}
        for row in device_result.all():
            device_name = row[0]
            unique_user_count = row[1]
            
            if device_name is not None:
                device_breakdown[device_name] = {
                    "unique_users": unique_user_count,
                    "percentage": round((unique_user_count / total_unique_users) * 100, 1)
                }


        #GEOGRAPHICAL METRICS
        geo_query = (
            select(PageView.country, func.count(PageView.id))
            .where(PageView.site_id==site_id)
            .where(PageView.timestamp >= cutoff_time)
            .group_by(PageView.country)
            .order_by(func.count(PageView.id).desc())
            .limit(5)
        )

        geo_res = await session.execute(geo_query)
        geo_distribution = [{"country": row[0], "count": row[1]} for row in geo_res.all()]


        page_matrix_query = (
            select(
                HourlyMetrics.path,
                HourlyMetrics.metric_name,
                func.sum(HourlyMetrics.metric_value)
            )
            .where(HourlyMetrics.site_id==site_id)
            .where(HourlyMetrics.target_hour >= cutoff_time)
            .group_by(HourlyMetrics.path, HourlyMetrics.metric_name)
        )

        page_matrix_res = await session.execute(page_matrix_query)

        page_activity_matrix = [
            {"path": row[0], "metric": row[1], "count": row[2]}
            for row in page_matrix_res.all() if row[0] is not None
        ]


        return {
            "site_id": site_id,
            "total_pageviews": total_views,
            "unique_visitors": unique_visitors,
            "total_clicks": total_clicks,
            "avg_duration_seconds": avg_duration,
            "top_pages": [{"path": row.path, "views": row.pageviews} for row in paths_result.all()],
            "devices": device_breakdown,
            "geo_market": geo_distribution,
            "page_activity": page_activity_matrix,
            "raw_events": [
                {
                    "event_name": row.event_name,
                    "meta": row.meta,
                    "timestamp": row.timestamp.isoformat() if row.timestamp else None
                }
                for row in events_res.all()
            ]
        }
    


@router.post("/stats/rebuild")
async def trigger_manual_rollup():
    from src.services.aggregation import hourly_rollups
    async with async_session() as session:
        async with session.begin():
            await hourly_rollups(session)
    return {"status": "success", "message": "Hourly cache metrics synchronized successfully."}