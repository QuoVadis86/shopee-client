"""进账报表业务逻辑."""
from calendar import monthrange
from datetime import datetime

from sdk.client import Client


class SummaryData:
    """汇总数据."""
    def __init__(self, year: int, months: list[int]):
        self.year = year
        self.months = months
        self.total_count = 0
        self.total_disbursement_THB = 0.0
        self.buyer_item_amount = 0.0
        self.buyer_shipping_fee = 0.0
        self.seller_shipping_fee = 0.0
        self.shopee_shipping_subsidy = 0.0
        self.withholding_tax = 0.0
        self.platform_infra_fee = 0.0
        self.commission = 0.0
        self.seller_sponsored_coupon = 0.0
        self.other_deductions = 0.0
        self.transaction_fee = 0.0
        self.marketing_commission = 0.0
        self.deductions = 0.0
        self.total_disbursement_USD = 0.0
        self.total_platform_fees = 0.0  # 平台所有扣费总额


def _summarize_month(year: int, month: int,
                     shopee_id: int, s: SummaryData) -> None:
    """查询某个月并累加到 SummaryData."""
    _, last_day = monthrange(year, month)
    start_ts = int(datetime(year, month, 1).timestamp())
    end_ts = int(datetime(year, month, last_day, 23, 59, 59).timestamp())

    client = Client(shopee_id=shopee_id)
    details = client.get_income_report(start_time=start_ts, end_time=end_ts)

    s.total_count += len(details)
    for d in details:
        s.total_disbursement_THB += d.total_disbursement_THB
        s.buyer_item_amount += d.buyer_item_amount
        s.buyer_shipping_fee += d.buyer_shipping_fee
        s.seller_shipping_fee += d.seller_shipping_fee
        s.shopee_shipping_subsidy += d.shopee_shipping_subsidy
        s.withholding_tax += d.withholding_tax
        s.platform_infra_fee += d.platform_infra_fee
        s.commission += d.commission
        s.seller_sponsored_coupon += d.seller_sponsored_coupon
        s.other_deductions += sum(d.other_deductions)
        s.transaction_fee += d.transaction_fee
        s.marketing_commission += d.marketing_commission
        s.deductions += sum(d.deductions)
        s.total_disbursement_USD += d.total_disbursement_USD
        # 平台扣费 = 佣金 + 交易费 + 服务费 + 营销费 + 优惠券 + 其他扣款
        s.total_platform_fees += (
            d.commission + d.transaction_fee + d.platform_infra_fee
            + d.marketing_commission + d.seller_sponsored_coupon
            + sum(d.other_deductions) + sum(d.deductions)
        )


def get_summary(year: int, months: list[int],
                shopee_id: int) -> SummaryData:
    """获取指定多个月的进账报表汇总."""
    s = SummaryData(year, months)
    for month in months:
        _summarize_month(year, month, shopee_id, s)
    return s
