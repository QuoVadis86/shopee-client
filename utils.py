"""工具函数."""

from __future__ import annotations


# ── 金额单位转换 ──────────────────────────────────────────

# Shopee 进账报表的金额以 1/100,000 泰铢为最小单位存储。
# 例如接口返回 42300000，实际是 423.00000 泰铢（THB）。
_AMOUNT_SCALE = 100_000


def to_thb(amount: int) -> float:
    """将 Shopee API 返回的最小单位金额转为泰铢。

    >>> to_thb(42300000)
    423.0
    >>> to_thb(23900000)
    239.0
    """
    return amount / _AMOUNT_SCALE


def fmt_thb(amount: int) -> str:
    """将最小单位金额格式化为可读字符串。

    >>> fmt_thb(42300000)
    '423.00 THB'
    >>> fmt_thb(12345678)
    '123.46 THB'
    """
    return f"{to_thb(amount):.2f} THB"
