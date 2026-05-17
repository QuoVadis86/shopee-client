"""进账报表 API 路由."""
from datetime import datetime

from fastapi import APIRouter, Query
from pydantic import BaseModel

from service.income_service import get_summary

router = APIRouter(prefix="/income", tags=["income"])


class SummaryResponse(BaseModel):
    """汇总响应."""
    year: int
    months: list[int]
    total_count: int
    total_disbursement_THB: float = 0.0
    buyer_item_amount: float = 0.0
    buyer_shipping_fee: float = 0.0
    seller_shipping_fee: float = 0.0
    shopee_shipping_subsidy: float = 0.0
    withholding_tax: float = 0.0
    platform_infra_fee: float = 0.0
    commission: float = 0.0
    seller_sponsored_coupon: float = 0.0
    other_deductions: float = 0.0
    transaction_fee: float = 0.0
    marketing_commission: float = 0.0
    deductions: float = 0.0
    total_disbursement_USD: float = 0.0


@router.get("/summary/{shopee_id}", response_model=SummaryResponse)
def summary(
    shopee_id: int,
    year: int = Query(default=None, ge=2020, le=2100, description="年份，默认当年"),
    months: list[int] = Query(default=None, ge=1, le=12, description="月份列表，默认全年"),
):
    """获取指定店铺多个月份的进账报表汇总."""
    if year is None:
        year = datetime.now().year
    if not months:
        months = list(range(1, 13))
    data = get_summary(year, sorted(set(months)), shopee_id)
    return SummaryResponse(**data.__dict__)
