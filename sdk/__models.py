"""Shopee 卖家中心 API 数据模型.

每个接口对应的请求/响应结构体定义在此处，
便于 ``core`` 和 ``client`` 共同引用。
"""

from __future__ import annotations

from dataclasses import dataclass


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


# ── 进账报表生成状态 ────────────────────────────────────

@dataclass
class IncomeStatementStatusItem:
    """进账报表生成状态项."""
    document_id: int
    file_name: str
    status: int                # 状态码（如 2=已完成）
    generated_time: int
