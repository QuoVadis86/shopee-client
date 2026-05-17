"""Shopee 卖家中心 API 数据模型.

每个接口对应的请求/响应结构体定义在此处，
便于 ``core`` 和 ``client`` 共同引用。
"""

from __future__ import annotations

from dataclasses import dataclass, field


# ── 进账报表 ────────────────────────────────────────────

@dataclass
class IncomeStatementItem:
    """进账报表列表项."""
    start_time: int
    end_time: int
    start_date: str
    end_date: str
    income_amount: int
    display_name: str
    payout_id: str
    filename: str


@dataclass
class CursorPage:
    """分页游标."""
    cursor: str
    limit: int
    direction: int


@dataclass
class IncomeStatementData:
    """进账报表 data 字段."""
    list: list[IncomeStatementItem]
    previous_page: CursorPage | None = None
    next_page: CursorPage | None = None


@dataclass
class RequestIncomeStatementData:
    """申请生成进账报表响应."""
    document_id: int


# ── 进账报表解析结果 ────────────────────────────────────

@dataclass
class IncomeDetail:
    """进账报表 PDF 解析结果，所有数值字段默认 ``0.0``，未出现在 PDF 中的字段不会缺失。

    所有货币值使用 float 类型。
    负数表示从应付金额中扣除的项（费用/佣金等）；正数表示增加项（退款、补贴等）。
    """

    # ── 基本信息 ──
    statement_date: str = ""           # 报表日期，格式 YYYY-MM-DD
    payee_id: str = ""                 # 收款方 ID
    filename: str = ""                 # 源文件名或 URL

    # ── 净额 ──
    total_disbursement_THB: float = 0.0  # 本次应付净额（泰铢）

    # ── 收入项（正数） ──
    buyer_item_amount: float = 0.0       # 买家商品总额（THB）
    buyer_shipping_fee: float = 0.0      # 买家承担的运费（THB）
    seller_shipping_fee: float = 0.0     # 卖家承担的运费（通常为负数，可能含 ? 表示估算，THB）
    shopee_shipping_subsidy: float = 0.0 # Shopee 补贴的运费（THB）

    # ── 扣款项（负数） ──
    withholding_tax: float = 0.0         # 预扣税（带 ** 标记的项目，THB）
    platform_infra_fee: float = 0.0      # 平台基础服务费（通常介于 -1 到 -10，THB）
    commission: float = 0.0              # 平台佣金/手续费（THB）
    seller_sponsored_coupon: float = 0.0 # 卖家补贴的券/折扣（THB）
    other_deductions: list[float] = field(default_factory=list)  # 其他扣款（按序，THB）
    transaction_fee: float = 0.0         # 交易费（THB）
    marketing_commission: float = 0.0    # 营销佣金（THB）
    deductions: list[float] = field(default_factory=list)         # 其他扣款（按序，THB）

    # ── 外币 ──
    total_disbursement_USD: float = 0.0  # 本次应付净额（美元，若存在）
    exchange_rate: float = 0.0           # 汇率（THB 每 USD）

    # ── 校验 ──
    validation_difference: float = 0.0   # 各项之和与 total_disbursement_THB 的差值（>1 时有效）


# ── 进账报表生成状态 ────────────────────────────────────

@dataclass
class IncomeStatementStatusItem:
    """进账报表生成状态项."""
    document_id: int
    file_name: str
    status: int                # 状态码（如 2=已完成）
    generated_time: int


# ── 交易流水 ────────────────────────────────────────────

@dataclass
class TransactionLogItem:
    """钱包交易流水记录."""
    date: int                  # Unix 时间戳
    transaction_group: str     # topup / deduction
    transaction_type: str
    amount: int                # 1/100,000 THB
    transaction_id: str
    paid_credit: int = 0
    free_credit: int = 0
    target_affiliate_name: str | None = None
    received_from: str = ""
    topup: dict | None = None


@dataclass
class TransactionHistoryData:
    """交易流水响应 data 字段."""
    list: list[TransactionLogItem]
    total: int
