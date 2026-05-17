"""Shopee 卖家中心 SDK 客户端.

维护 ``self._cookies`` 管理所有 cookie 的传递和持久化，
底层调 ``core`` 的纯函数发请求。
"""

from typing import Optional

import __core as core
import __db as db
from __models import IncomeStatementItem


class Client:
    def __init__(self, shopee_id: int = 0):
        self.shop = db.get_shop_by_shopee_id(shopee_id)
        if not self.shop:
            raise ValueError("店铺不存在")
        self.cookies = self.shop.cookies
        if not self.cookies:
            raise ValueError("店铺未绑定或登录过，缺乏 cookie 数据")

    def get_income_report(
        self,
        start_time: int,
        end_time: int,
    ) -> list[IncomeStatementItem]:
        """获取所有进账报表（自动遍历全部分页）."""
        cursor = "eyJQYXlvdXRJRCI6MCwiQ3RpbWUiOjB9Cg=="
        items: list[IncomeStatementItem] = []
        while True:
            resp = core.get_income_report(
                start_time=start_time,
                end_time=end_time,
                cursor=cursor,
                cookies=self.cookies,
            )
            if not resp.data:
                break
            self.cookies.update(resp.cookies)
            items.extend(resp.data.list)

            # 检查是否有下一页
            if not resp.data.next_page or not resp.data.next_page.cursor:
                print("已获取所有记录 总数:", len(items))
                break

            print(f"已获取 {len(items)} 条记录，继续请求下一页...,当前页为: {cursor}")
            cursor = resp.data.next_page.cursor
            print(f"下一页为: {cursor}")
        return items
            
if __name__ == "__main__":
    client = Client(shopee_id=1559774209)
    print(client.cookies)
    client.get_income_report(start_time=1751299200, end_time=1778947199)