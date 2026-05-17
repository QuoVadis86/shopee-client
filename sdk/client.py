"""Shopee 卖家中心 SDK 客户端.

维护 ``self._cookies`` 管理所有 cookie 的传递和持久化，
底层调 ``core`` 的纯函数发请求。
"""

import os
import time

from . import __core as core
from . import __db as db
from .__models import IncomeDetail, IncomeStatementItem


class Client:
    def __init__(self, shopee_id: int = 0):
        self.shop = db.get_shop_by_shopee_id(shopee_id)
        if not self.shop:
            raise ValueError("店铺不存在")
        self.cookies = self.shop.cookies
        if not self.cookies:
            raise ValueError("店铺未绑定或登录过，缺乏 cookie 数据")

    @property
    def _cache_dir(self) -> str:
        return os.path.join(
            os.path.dirname(os.path.dirname(__file__)),
            "instance", "income", str(self.shop.shopee_id),
        )

    def _cache_path(self, date_str: str, payout_id: str) -> str:
        return os.path.join(self._cache_dir, f"{date_str}_{payout_id}.pdf")

    def _load_from_cache(self, date_str: str, payout_id: str
                         ) -> list[IncomeDetail] | None:
        p = self._cache_path(date_str, payout_id)
        if os.path.exists(p):
            return [core.parse_shopee_pdf(p)]
        return None

    def get_income_report(
        self,
        start_time: int,
        end_time: int,
    ) -> list[IncomeDetail]:
        """获取所有进账报表详情（优先走本地缓存）.

        Args:
            start_time: 起始时间（Unix 时间戳，秒）
            end_time:   结束时间（Unix 时间戳，秒）
        """
        # ── Step 1: 获取所有报表列表项 ──
        print("[1/3] 正在遍历进账报表列表...")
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
            print(f"  已获取 {len(items)} 条记录", end="")
            if not resp.data.next_page or not resp.data.next_page.cursor:
                print("（全部获取完毕）")
                break
            print("，继续下一页...")
            cursor = resp.data.next_page.cursor

        if not items:
            print("  未找到任何进账报表记录")
            return []

        # ── Step 2/3: 逐条处理（先查缓存，没有再全流程） ──
        total = len(items)
        print(f"[2/3] 逐条处理（{total} 条）...")
        details: list[IncomeDetail] = []
        for i, item in enumerate(items, 1):
            print(f"  [{i}/{total}] {item.start_date}...", end="")

            # 先查缓存
            cached = self._load_from_cache(item.start_date, item.payout_id)
            if cached is not None:
                details.extend(cached)
                print(f" ✓（缓存）")
                continue

            # 申请 → 轮询 → 下载
            yyyymmdd = item.start_date.replace("-", "")
            gen = core.request_income_statement(
                statement_type="fixed_date",
                start_time=yyyymmdd,
                end_time=yyyymmdd,
                payout_ids=[item.payout_id],
                cookies=self.cookies,
            )
            self.cookies.update(gen.cookies)
            if not gen.data:
                print(" ✗ 申请失败")
                continue

            doc_id = gen.data.document_id
            while True:
                sr = core.get_income_statement_status(
                    document_ids=[doc_id], cookies=self.cookies,
                )
                self.cookies.update(sr.cookies)
                if all(s.status == 2 for s in (sr.data or [])):
                    break
                time.sleep(2)

            dr = core.get_income_detail(
                document_id=doc_id,
                shopee_id=self.shop.shopee_id,
                cookies=self.cookies,
            )
            self.cookies.update(dr.cookies)
            if not dr.data:
                print(" ✗ 下载失败")
                continue

            # 存到本地缓存
            if dr.response:
                os.makedirs(self._cache_dir, exist_ok=True)
                with open(self._cache_path(item.start_date, item.payout_id), "wb") as f:
                    f.write(dr.response.content)

            details.extend(dr.data)
            print(f" ✓")

        print(f"全部完成，共 {len(details)} 份报表详情")
        return details


if __name__ == "__main__":
    client = Client(shopee_id=1559774209)
    result = client.get_income_report(
        start_time=1751299200,
        end_time=1778947199,
    )
    for d in result:
        print(d.statement_date, d.total_disbursement_THB)