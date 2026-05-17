"""进账报表业务逻辑."""
from calendar import monthrange
from datetime import datetime, timedelta
from collections import defaultdict

from sdk.client import Client
from sdk.__core import get_transaction_history
from sdk.utils import to_thb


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
        self.total_platform_fees = 0.0
        # 钱包扣款（广告费）
        self.deductions_by_type: dict[str, float] = {}
        self.total_wallet_deductions: float = 0.0


def _month_ranges(year: int, months: list[int], max_months: int = 3):
    """将月份列表按连续 + 最多 ``max_months`` 个月分组，产出 (start_ts, end_ts)."""
    groups = []
    cur: list[int] = []
    for m in months:
        if cur and (m != cur[-1] + 1 or len(cur) >= max_months):
            groups.append(cur)
            cur = []
        cur.append(m)
    if cur:
        groups.append(cur)

    for g in groups:
        _, last_day = monthrange(year, g[-1])
        start_dt = datetime(year, g[0], 1, 1, 0, 0)  # 当天 01:00:00
        # 结束日的下一天 00:59:59
        end_base = datetime(year, g[-1], last_day) + timedelta(days=1)
        end_dt = end_base.replace(hour=0, minute=59, second=59)
        yield int(start_dt.timestamp()), int(end_dt.timestamp())


def get_summary(year: int, months: list[int],
                shopee_id: int) -> SummaryData:
    """获取指定多个月的进账报表汇总（含广告费扣款）."""
    s = SummaryData(year, months)
    client = Client(shopee_id=shopee_id)

    # ── 进账报表 ──
    for month in months:
        _, last_day = monthrange(year, month)
        start_ts = int(datetime(year, month, 1).timestamp())
        end_ts = int(datetime(year, month, last_day, 23, 59, 59).timestamp())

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
            s.total_platform_fees += (
                d.commission + d.transaction_fee + d.platform_infra_fee
                + d.marketing_commission + d.seller_sponsored_coupon
                + sum(d.other_deductions) + sum(d.deductions)
            )

    # ── 钱包扣款（广告费） ──
    # 时间范围：开始日 01:00:00 → 结束日下一天 00:59:59，每段最多 6 个月
    # 接口限制：最早只能查当前时间前 6 个月，end_time 必须对齐到 00:59:59
    now = datetime.now()
    # 今天 00:00:00 → 加 3599 秒 = 今天 00:59:59（接口要求的格式）
    today_end_ts = int(datetime(now.year, now.month, now.day).timestamp()) + 3599
    # 最早可查 = 当前月往前推 6 个月的 1 号
    if now.month > 6:
        earliest_month = now.month - 6
        earliest_year = now.year
    else:
        earliest_month = now.month + 6
        earliest_year = now.year - 1
    earliest_allowed = int(datetime(earliest_year, earliest_month, 1).timestamp())

    print(f"\n[广告费] 正在获取钱包扣款（最早可查: {datetime.fromtimestamp(earliest_allowed).strftime('%Y-%m-%d')}）...")
    by_type_raw: dict[str, int] = defaultdict(int)
    has_any = False
    for start_ts, end_ts in _month_ranges(year, months):
        if start_ts < earliest_allowed:
            start_ts = earliest_allowed
        if end_ts > today_end_ts:
            end_ts = today_end_ts
        if start_ts >= end_ts:
            continue
        has_any = True
        print(f"  查询区间: {datetime.fromtimestamp(start_ts)} ~ {datetime.fromtimestamp(end_ts)}")
        offset = 0
        limit = 100
        page = 1
        while True:
            print(f"    第 {page} 页 offset={offset} limit={limit}...", end="")
            tr = get_transaction_history(
                start_time=start_ts,
                end_time=end_ts,
                limit=limit,
                offset=offset,
                cookies=client.cookies,
            )
            client.cookies.update(tr.cookies)
            if not tr.success:
                print(f" ✗ 请求失败")
                break
            if not tr.data or not tr.data.list:
                print(" ✓ 无数据")
                break
            deduction_count = 0
            for item in tr.data.list:
                if item.transaction_group == "deduction":
                    deduction_count += 1
                    by_type_raw[item.transaction_type] += item.amount
            print(f" ✓ {len(tr.data.list)} 条 (deduction: {deduction_count}), total={tr.data.total}")
            offset += limit
            page += 1
            if offset >= tr.data.total:
                break

    if not has_any:
        print("  全部超出可查范围，跳过")

    # 全部原始值累加为整数，最后统一除以 100000 转 THB
    total_raw = sum(by_type_raw.values())
    s.deductions_by_type = {
        k: round(v / 100000, 2)
        for k, v in sorted(by_type_raw.items())
    }
    s.total_wallet_deductions = round(total_raw / 100000, 2)

    print(f"  扣款类型数: {len(by_type_raw)}, 总额: {s.total_wallet_deductions:.2f} THB")

    return s
