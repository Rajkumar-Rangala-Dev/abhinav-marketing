"""Sales reporting and the audit trail."""

from __future__ import annotations

import csv
import io
from datetime import date, timedelta

from fastapi import APIRouter, Query
from fastapi.responses import StreamingResponse

from app.core.deps import AdminUser, DbSession
from app.core.money import paise_to_rupees
from app.schemas.admin import SalesReport
from app.schemas.common import AppModel
from app.services import admin_order_service, audit_service

router = APIRouter(prefix="/admin", tags=["admin/reports"])


class AuditEntryPublic(AppModel):
    id: int
    actor_email: str | None = None
    action: str
    entity_type: str
    entity_id: str | None = None
    summary: str | None = None
    before: dict | None = None
    after: dict | None = None
    created_at: str


def _default_range() -> tuple[date, date]:
    today = date.today()
    return today - timedelta(days=29), today


@router.get(
    "/reports/sales",
    response_model=SalesReport,
    summary="Sales by day, with the best sellers",
    description=(
        "Cancelled, rejected and unpaid orders are excluded from revenue but "
        "counted separately. Defaults to the last 30 days."
    ),
)
def sales_report(
    db: DbSession,
    admin: AdminUser,
    start_date: date | None = Query(None),
    end_date: date | None = Query(None),
) -> SalesReport:
    default_start, default_end = _default_range()
    report = admin_order_service.sales_report(
        db, start=start_date or default_start, end=end_date or default_end
    )
    return SalesReport(**report)


@router.get(
    "/reports/sales.csv",
    summary="Download the daily sales figures as CSV",
    response_class=StreamingResponse,
)
def sales_report_csv(
    db: DbSession,
    admin: AdminUser,
    start_date: date | None = Query(None),
    end_date: date | None = Query(None),
) -> StreamingResponse:
    default_start, default_end = _default_range()
    start = start_date or default_start
    end = end_date or default_end
    report = admin_order_service.sales_report(db, start=start, end=end)

    buffer = io.StringIO()
    writer = csv.writer(buffer)
    # Rupees, not paise: this file gets opened in Excel by a human.
    writer.writerow(
        ["Date", "Orders", "Revenue (INR)", "Delivery fees (INR)", "Cash orders", "Online orders"]
    )
    for row in report["by_day"]:
        writer.writerow(
            [
                row["day"].isoformat(),
                row["order_count"],
                f"{paise_to_rupees(row['revenue_paise']):.2f}",
                f"{paise_to_rupees(row['delivery_fee_paise']):.2f}",
                row["cod_count"],
                row["online_count"],
            ]
        )

    writer.writerow([])
    writer.writerow(["Total orders", report["order_count"]])
    writer.writerow(["Total revenue (INR)", f"{paise_to_rupees(report['revenue_paise']):.2f}"])
    writer.writerow(["Delivered", report["delivered_count"]])
    writer.writerow(["Cancelled or rejected", report["cancelled_count"]])
    writer.writerow(["Refunded (INR)", f"{paise_to_rupees(report['refunded_paise']):.2f}"])

    writer.writerow([])
    writer.writerow(["Best sellers"])
    writer.writerow(["Product", "Pack", "SKU", "Units sold", "Revenue (INR)"])
    for product in report["top_products"]:
        writer.writerow(
            [
                product["product_name"],
                product["variant_label"],
                product["sku"],
                product["qty_sold"],
                f"{paise_to_rupees(product['revenue_paise']):.2f}",
            ]
        )

    buffer.seek(0)
    filename = f"abhinav-marketing-sales-{start.isoformat()}-to-{end.isoformat()}.csv"
    return StreamingResponse(
        iter([buffer.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get(
    "/audit-log",
    response_model=list[AuditEntryPublic],
    summary="Who changed what",
    description="Filter by entity to answer questions like 'who changed this price?'.",
)
def audit_log(
    db: DbSession,
    admin: AdminUser,
    entity_type: str | None = Query(None, max_length=40),
    entity_id: str | None = Query(None, max_length=40),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
) -> list[AuditEntryPublic]:
    entries = audit_service.list_entries(
        db, entity_type=entity_type, entity_id=entity_id, page=page, page_size=page_size
    )
    return [
        AuditEntryPublic(
            id=entry.id,
            actor_email=entry.actor_email,
            action=entry.action,
            entity_type=entry.entity_type,
            entity_id=entry.entity_id,
            summary=entry.summary,
            before=entry.before,
            after=entry.after,
            created_at=entry.created_at.isoformat(),
        )
        for entry in entries
    ]
