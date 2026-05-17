"""工具函数."""

from __future__ import annotations
import re
import os
import io
import shutil
import tempfile
import zipfile
from urllib.request import urlopen
from urllib.parse import urlparse
import httpx

from .__models import IncomeDetail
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
def _json(resp: httpx.Response) -> dict | None:
    try:
        return resp.json()
    except Exception:
        return None

def _read_pdf(source) -> str:
    """从本地文件或 URL 读取 PDF，返回文本内容"""
    text = ""

    # 判断是否为 URL
    parsed = urlparse(source)
    is_url = parsed.scheme in ("http", "https")

    try:
        if is_url:
            with urlopen(source, timeout=30) as resp:
                data = resp.read()
            import pdfplumber
            with pdfplumber.open(io.BytesIO(data)) as pdf:
                for page in pdf.pages:
                    t = page.extract_text()
                    if t:
                        text += t + "\n"
        else:
            import pdfplumber
            with pdfplumber.open(source) as pdf:
                for page in pdf.pages:
                    t = page.extract_text()
                    if t:
                        text += t + "\n"
    except Exception as e:
        raise ValueError(f"无法读取PDF: {e}")

    if not text.strip():
        raise ValueError("PDF内容为空或无法提取文本")
    return text


def parse_shopee_pdf(source: str) -> IncomeDetail:
    """
    解析 Shopee 泰国站对账单 PDF

    参数:
        source: 本地文件路径 或 HTTP/HTTPS URL

    返回:
        ``IncomeDetail`` 结构体，所有数值字段默认为 ``0.0``，未出现在 PDF 中的字段不会缺失。

    说明:
        - 负数表示从应付金额中扣除的项（费用/佣金等）；正数表示增加项（退款、补贴等）。
    """
    # 判断是否为 URL
    parsed_url = urlparse(source)
    is_url = parsed_url.scheme in ("http", "https")

    text = _read_pdf(source)

    # ---- 基本信息 ----
    date_match = re.search(r"Statement for (\d{4}-\d{2}-\d{2})", text)
    statement_date = date_match.group(1) if date_match else ""
    payee_match = re.search(r"Payee ID\s*:(\d+)", text)
    payee_id = payee_match.group(1) if payee_match else ""

    # ---- 清理文本 ----
    clean = re.sub(r"[^\x20-\x7E\n]", " ", text)
    clean = re.sub(r" {3,}", "  ", clean)
    lines = [l.strip() for l in clean.split("\n") if l.strip()]

    # ---- 定位 (THB) 头部 ----
    thb_idx = None
    for i, line in enumerate(lines):
        if "(THB)" in line and i + 1 < len(lines):
            thb_idx = i
            break
    if thb_idx is None:
        raise ValueError("未找到 (THB) 头部，文件格式不匹配")

    # ---- 收集数据行 ----
    data_lines = []
    for i in range(thb_idx + 1, len(lines)):
        line = lines[i]
        if "(THB)" in line or "Excel" in line:
            break
        data_lines.append(line)

    if not data_lines:
        raise ValueError("THB 头后无数据")

    # ---- 解析每行 ----
    parsed = []
    for line in data_lines:
        m = re.search(r"(-?\s*)([\d,]+\.\d{2}|[\d,]+)$", line)
        if not m:
            continue
        prefix = m.group(1).strip()
        raw_val = m.group(2).replace(",", "")
        value = float(raw_val) if "." in raw_val else int(raw_val)
        if prefix and prefix.startswith("-"):
            value = -abs(value)
        parsed.append({
            "value": value,
            "is_integer": "." not in raw_val,
            "has_question": "?" in line,
            "has_shopee": "Shopee" in line or "shopee" in line,
            "has_star": "**" in line,
        })

    if not parsed:
        raise ValueError("未找到金额数据")

    # ---- 分离净收入和明细 ----
    net_line = None
    detail_lines = []
    for item in parsed:
        if item["is_integer"] and net_line is None:
            net_line = item
        else:
            detail_lines.append(item)
    if net_line is None and parsed:
        net_line = parsed[-1]
        detail_lines = parsed[:-1]

    result = {
        "statement_date": statement_date,
        "payee_id": payee_id,
        "filename": os.path.basename(source) if not is_url else source,
    }
    if net_line:
        result["total_disbursement_THB"] = net_line["value"]

    if not detail_lines:
        return result

    # ---- 按序识别字段 ----
    result["buyer_item_amount"] = abs(detail_lines[0]["value"])

    idx = 1

    def peek():
        return detail_lines[idx] if idx < len(detail_lines) else None
    def consume():
        nonlocal idx
        if idx < len(detail_lines):
            idx += 1
            return detail_lines[idx - 1]
        return None

    # buyer shipping fee (positive)
    line2 = peek()
    if line2 and line2["value"] > 0:
        result["buyer_shipping_fee"] = line2["value"]
        consume()

    # seller shipping fee (negative with ?)
    seller = peek()
    if seller and seller["has_question"] and seller["value"] < 0:
        result["seller_shipping_fee"] = seller["value"]
        consume()

    # Shopee shipping subsidy
    subsidy = peek()
    if subsidy and subsidy["has_shopee"] and subsidy["value"] > 0:
        result["shopee_shipping_subsidy"] = subsidy["value"]
        consume()
    else:
        subsidy2 = peek()
        if subsidy2 and subsidy2["value"] > 0:
            result["shopee_shipping_subsidy"] = subsidy2["value"]
            consume()

    # ---- 剩余的负数列：有序识别 ----
    remaining = []
    while peek() is not None:
        remaining.append(consume())

    # Step 1: 分离预扣税 (带 **)
    tax_items = [x for x in remaining if x["has_star"]]
    main_items = [x for x in remaining if not x["has_star"]]
    for tax in tax_items:
        result["withholding_tax"] = tax["value"]

    # Step 2: 分类剩余负数
    def classify(items, result):
        if not items:
            return
        # find platform infrastructure fee (amount -1 ~ -10)
        plat_idx = None
        for i, it in enumerate(items):
            if -10 <= it["value"] < 0:
                plat_idx = i
                break
        if plat_idx is not None:
            result["platform_infra_fee"] = items[plat_idx]["value"]
            before = items[:plat_idx]
            after = items[plat_idx + 1:]
            if len(before) == 1:
                result["commission"] = before[0]["value"]
            elif len(before) >= 2:
                result["commission"] = before[-1]["value"]
                for j in range(len(before) - 1):
                    k = "seller_sponsored_coupon" if j == 0 else f"other_deduction_{j}"
                    result[k] = before[j]["value"]
            if len(after) == 1:
                result["transaction_fee"] = after[0]["value"]
            elif len(after) >= 2:
                result["transaction_fee"] = after[0]["value"]
                for j in range(1, len(after)):
                    k = "marketing_commission" if j == 1 else f"deduction_{j}"
                    result[k] = after[j]["value"]
        else:
            if len(items) == 1:
                result["transaction_fee"] = items[0]["value"]
            elif len(items) == 2:
                result["commission"] = items[0]["value"]
                result["transaction_fee"] = items[1]["value"]
            elif len(items) >= 3:
                result["transaction_fee"] = items[-1]["value"]
                result["commission"] = items[-2]["value"]
                for j in range(len(items) - 2):
                    k = "seller_sponsored_coupon" if j == 0 else f"other_deduction_{j}"
                    result[k] = items[j]["value"]

    classify(main_items, result)

    # ---- USD ----
    usd_match = re.search(r"USD\)\s*:?([\d.]+)\s+([\d,]+\.\d{2})", clean)
    if usd_match:
        result["total_disbursement_USD"] = float(usd_match.group(2).replace(",", ""))
        result["exchange_rate"] = float(usd_match.group(1))

    # ---- 验证 ----
    vals = []
    for k, v in result.items():
        if isinstance(v, (int, float)) and k not in ("exchange_rate", "total_disbursement_USD", "total_disbursement_THB"):
            vals.append(v)
    calc = sum(vals)
    actual = result.get("total_disbursement_THB", 0)
    validation_diff = round(calc - actual, 2) if actual and abs(calc - actual) > 1 else 0.0

    # 收集动态命名的扣款项
    other_deductions = []
    deductions = []
    for k in list(result):
        if k.startswith("other_deduction_"):
            other_deductions.append(result.pop(k))
        elif k.startswith("deduction_"):
            deductions.append(result.pop(k))

    return IncomeDetail(
        statement_date=result.get("statement_date", ""),
        payee_id=result.get("payee_id", ""),
        filename=result.get("filename", ""),
        total_disbursement_THB=result.get("total_disbursement_THB", 0.0),
        buyer_item_amount=result.get("buyer_item_amount", 0.0),
        buyer_shipping_fee=result.get("buyer_shipping_fee", 0.0),
        seller_shipping_fee=result.get("seller_shipping_fee", 0.0),
        shopee_shipping_subsidy=result.get("shopee_shipping_subsidy", 0.0),
        withholding_tax=result.get("withholding_tax", 0.0),
        platform_infra_fee=result.get("platform_infra_fee", 0.0),
        commission=result.get("commission", 0.0),
        seller_sponsored_coupon=result.get("seller_sponsored_coupon", 0.0),
        other_deductions=other_deductions,
        transaction_fee=result.get("transaction_fee", 0.0),
        marketing_commission=result.get("marketing_commission", 0.0),
        deductions=deductions,
        total_disbursement_USD=result.get("total_disbursement_USD", 0.0),
        exchange_rate=result.get("exchange_rate", 0.0),
        validation_difference=validation_diff,
    )


def parse_zip_pdfs(zip_path: str, save_dir: str | None = None) -> list[IncomeDetail]:
    """解析 ZIP 包中的每个 PDF，可选保存到本地.

    同一天多份 PDF 时保存为子目录形式，
    便于 ``get_income_detail`` 按日期命中缓存：

    - 单份 → ``{save_dir}/2026-02-26.pdf``
    - 多份 → ``{save_dir}/2026-02-26/1.pdf``

    Args:
        zip_path: ZIP 文件路径
        save_dir: 指定保存目录（传 ``None`` 则不保留文件）

    Returns:
        按 ZIP 内文件排序后的 ``IncomeDetail`` 列表
    """
    extract_dir = tempfile.mkdtemp()
    try:
        with zipfile.ZipFile(zip_path) as zf:
            zf.extractall(extract_dir)
        pdf_files = sorted(
            os.path.join(extract_dir, f)
            for f in os.listdir(extract_dir)
            if f.lower().endswith(".pdf")
        )
        if not pdf_files:
            raise ValueError("ZIP 中未找到 PDF 文件")

        # 先全部解析，再按日期分组保存
        parsed = [(parse_shopee_pdf(p), p) for p in pdf_files]
        details = [d for d, _ in parsed]

        if save_dir:
            os.makedirs(save_dir, exist_ok=True)
            by_date: dict[str, list[tuple[IncomeDetail, str]]] = {}
            for item in parsed:
                by_date.setdefault(item[0].statement_date, []).append(item)

            for date_str, group in by_date.items():
                for idx, (_, src_path) in enumerate(group, 1):
                    suffix = f"_{idx}" if len(group) > 1 else ""
                    save_path = os.path.join(save_dir, f"{date_str}{suffix}.pdf")
                    if not os.path.exists(save_path):
                        shutil.copy2(src_path, save_path)

    finally:
        shutil.rmtree(extract_dir, ignore_errors=True)
        os.unlink(zip_path)

    return details


if __name__ == "__main__":
    # import sys
    # import json

    # if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help"):
    #     print("用法: python parse_shopee_pdf.py <pdf路径 或 URL>")
    #     sys.exit(0)

    result = parse_shopee_pdf("12 May 2026.pdf")
    print(result)
    # print(json.dumps(result, ensure_ascii=False, indent=2))
