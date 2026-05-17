"""Shopee 卖家中心 SDK 客户端.

维护 ``self._cookies`` 管理所有 cookie 的传递和持久化，
底层调 ``core`` 的纯函数发请求。
"""

import time
from collections import defaultdict
from datetime import datetime

import __core as core
import __db as db
from __models import IncomeDetail, IncomeStatementItem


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
        save: bool = True,
        batch: bool = True,
    ) -> list[IncomeDetail]:
        """获取所有进账报表详情.

        Args:
            start_time: 起始时间（Unix 时间戳，秒）
            end_time:   结束时间（Unix 时间戳，秒）
            save:       是否将 PDF 保存到 ``instance/income/``
            batch:      为 ``True`` 时一次批量申请整个时间范围（ZIP），
                        为 ``False`` 时按天分别申请（单独 PDF）。默认批量。
        """
        # ── Step 1: 获取所有报表列表项 ──
        print("[1/4] 正在遍历进账报表列表...")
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

        if batch:
            return self._batch_download(items, start_time, end_time, save)
        else:
            return self._individual_download(items, save)

    # ── 批量模式（一次申请，返回 ZIP） ──────────────────

    def _batch_download(
        self,
        items: list[IncomeStatementItem],
        start_time: int,
        end_time: int,
        save: bool,
    ) -> list[IncomeDetail]:
        start_str = datetime.fromtimestamp(start_time).strftime("%Y%m%d")
        end_str = datetime.fromtimestamp(end_time).strftime("%Y%m%d")
        print(f"[2/4] 批量申请（{start_str} ~ {end_str}）...")
        gen = core.request_income_statement(
            statement_type="fixed_date",
            start_time=start_str,
            end_time=end_str,
            cookies=self.cookies,
        )
        self.cookies.update(gen.cookies)
        if not gen.data:
            print("  申请失败")
            return []
        doc_id = gen.data.document_id
        print(f"  → document_id={doc_id}")

        print("[3/4] 等待生成...")
        while True:
            sr = core.get_income_statement_status(
                document_ids=[doc_id],
                cookies=self.cookies,
            )
            self.cookies.update(sr.cookies)
            if all(s.status == 2 for s in (sr.data or [])):
                print("  生成完毕")
                break
            print("  生成中，等待 3 秒...")
            time.sleep(3)

        print("[4/4] 下载并解析 ZIP...")
        dr = core.get_income_detail(
            document_id=doc_id, save=save, cookies=self.cookies,
        )
        self.cookies.update(dr.cookies)
        details = dr.data or []
        print(f"全部完成，共 {len(details)} 份")
        return details

    # ── 逐天模式（每天单独申请，单独 PDF） ────────────

    def _individual_download(
        self,
        items: list[IncomeStatementItem],
        save: bool,
    ) -> list[IncomeDetail]:
        # Step 2: 按日期分组
        print("[2/4] 按日期分组申请...")
        by_date = defaultdict(list)
        for item in items:
            by_date[item.start_date].append(item.payout_id)

        doc_ids: list[int] = []
        for date_str, payout_ids in by_date.items():
            yyyymmdd = date_str.replace("-", "")
            gen = core.request_income_statement(
                statement_type="fixed_date",
                start_time=yyyymmdd,
                end_time=yyyymmdd,
                payout_ids=payout_ids,
                cookies=self.cookies,
            )
            self.cookies.update(gen.cookies)
            if gen.data:
                doc_ids.append(gen.data.document_id)
                print(f"  {date_str}: {len(payout_ids)} 条 → document_id={gen.data.document_id}")
            else:
                print(f"  {date_str}: 申请失败")

        if not doc_ids:
            print("  所有申请均失败")
            return []
        print(f"  共 {len(doc_ids)} 个生成请求")

        # Step 3: 轮询
        print("[3/4] 等待生成...")
        pending = list(doc_ids)
        while pending:
            sr = core.get_income_statement_status(
                document_ids=pending, cookies=self.cookies,
            )
            self.cookies.update(sr.cookies)
            done = {s.document_id for s in (sr.data or []) if s.status == 2}
            pending = [d for d in pending if d not in done]
            if pending:
                print(f"  剩余 {len(pending)} 个，等待 3 秒...")
                time.sleep(3)
        print("  全部生成完毕")

        # Step 4: 逐个下载
        print(f"[4/4] 下载并解析（共 {len(doc_ids)} 个）...")
        details: list[IncomeDetail] = []
        for i, doc_id in enumerate(doc_ids, 1):
            print(f"  [{i}/{len(doc_ids)}] document_id={doc_id}...", end="")
            dr = core.get_income_detail(
                document_id=doc_id, save=save, cookies=self.cookies,
            )
            self.cookies.update(dr.cookies)
            if dr.data:
                details.extend(dr.data)
                print(f" ✓ {len(dr.data)} 份")
            else:
                print(" ✗ 失败")

        print(f"全部完成，共 {len(details)} 份")
        return details


if __name__ == "__main__":
    client = Client(shopee_id=1559774209)
    result = client.get_income_report(
        start_time=1751299200,
        end_time=1778947199,
    )
    for d in result:
        print(d.statement_date, d.total_disbursement_THB)