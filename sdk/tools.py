"""业务工具类 —— 封装 Client 的聚合操作.

用法::

    from client import Client
    from tools import Tools

    cli = Client(phone="...", password="...", shop_id=123)
    tools = Tools(cli)

    # 计算一段时间所有进账的总和
    result = tools.sum_income(start_time=1751299200, end_time=1778947199)
    print(result["total_thb"])   # 12345.67 THB
    print(result["count"])       # 42 笔
"""

from __future__ import annotations

from typing import Any

from sdk.client import Client
from sdk.utils import to_thb


class Tools:
    """聚合工具，对 Client 的 API 做组合/聚合/自动化操作。"""

    def __init__(self, client: Client):
        self.client = client

    # ── 进账报表 ─────────────────────────────────────────────

    def sum_income(
        self,
        start_time: int,
        end_time: int,
        limit: int = 100,
    ) -> dict[str, Any]:
        """计算指定时间区间所有进账报表的总金额（自动遍历全部分页）。

        Args:
            start_time: 起始时间戳（秒）
            end_time:   截止时间戳（秒）
            limit:      每页条数（最大 100 以减少请求次数）

        Returns:
            {
                "total_raw": 456000000,   # 最小单位累计
                "total_thb": 4560.0,      # 泰铢
                "count": 12,              # 报表笔数
                "items": [                # 完整明细
                    {"display_name": "付款报表：2025/12/09", "income_amount": 42300000, ...},
                ],
            }
        """
        items: list[dict] = []
        total_raw = 0
        cursor = ""
        direction = 1

        while True:
            resp = self.client.get_income_statements(
                start_time=start_time,
                end_time=end_time,
                cursor=cursor,
                limit=limit,
                direction=direction,
            )
            data = resp.json()
            if data.get("code") != 0:
                break

            batch = data.get("data", {}).get("list", [])
            items.extend(batch)
            for item in batch:
                total_raw += item.get("income_amount", 0)

            # 检查是否有下一页
            next_page = data.get("data", {}).get("next_page")
            if not next_page or not next_page.get("cursor"):
                break

            cursor = next_page["cursor"]
            direction = next_page["direction"]

        return {
            "total_raw": total_raw,
            "total_thb": round(to_thb(total_raw), 2),
            "count": len(items),
            "items": items,
        }
