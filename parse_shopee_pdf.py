"""
Shopee Thailand Payment Statement Parser
解析 Shopee 泰国站对账单 PDF，返回字典

支持:
  - 本地文件路径
  - 远程 URL (自动下载)

返回 Python dict，包含所有解析字段。

用法:
    from parse_shopee_pdf import parse_shopee_pdf

    # 本地文件
    result = parse_shopee_pdf("statement.pdf")

    # 远程 URL
    result = parse_shopee_pdf("https://example.com/statement.pdf")

    # 批量解析目录
    import os
    results = [parse_shopee_pdf(os.path.join(dir, f))
               for f in os.listdir(dir) if f.endswith(".pdf")]
"""

import re
import os
import io
import tempfile
from urllib.request import urlopen
from urllib.parse import urlparse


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


def parse_shopee_pdf(source: str) -> dict:
    """
    解析 Shopee 泰国站对账单 PDF

    参数:
        source: 本地文件路径 或 HTTP/HTTPS URL

    返回:
        dict，包含所有解析字段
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
        result["总拨款金额_THB"] = net_line["value"]

    if not detail_lines:
        return result

    # ---- 按序识别字段 ----
    result["买家支付的商品金额"] = abs(detail_lines[0]["value"])

    idx = 1

    def peek():
        return detail_lines[idx] if idx < len(detail_lines) else None
    def consume():
        nonlocal idx
        if idx < len(detail_lines):
            idx += 1
            return detail_lines[idx - 1]
        return None

    # 买家运费（正数）
    line2 = peek()
    if line2 and line2["value"] > 0:
        result["买家支付运费"] = line2["value"]
        consume()

    # 卖家运费（带 ? 的负数）
    seller = peek()
    if seller and seller["has_question"] and seller["value"] < 0:
        result["卖家支付运费"] = seller["value"]
        consume()

    # Shopee运费补贴
    subsidy = peek()
    if subsidy and subsidy["has_shopee"] and subsidy["value"] > 0:
        result["Shopee运费补贴"] = subsidy["value"]
        consume()
    else:
        subsidy2 = peek()
        if subsidy2 and subsidy2["value"] > 0:
            result["Shopee运费补贴"] = subsidy2["value"]
            consume()

    # ---- 剩余的负数列：有序识别 ----
    remaining = []
    while peek() is not None:
        remaining.append(consume())

    # Step 1: 分离预扣税 (带 **)
    tax_items = [x for x in remaining if x["has_star"]]
    main_items = [x for x in remaining if not x["has_star"]]
    for tax in tax_items:
        result["预扣税"] = tax["value"]

    # Step 2: 分类剩余负数
    def classify(items, result):
        if not items:
            return
        # 找平台基础设施费 (金额 -1 ~ -10)
        plat_idx = None
        for i, it in enumerate(items):
            if -10 <= it["value"] < 0:
                plat_idx = i
                break
        if plat_idx is not None:
            result["平台基础设施费"] = items[plat_idx]["value"]
            before = items[:plat_idx]
            after = items[plat_idx + 1:]
            if len(before) == 1:
                result["佣金"] = before[0]["value"]
            elif len(before) >= 2:
                result["佣金"] = before[-1]["value"]
                for j in range(len(before) - 1):
                    k = "卖家赞助的优惠券" if j == 0 else f"其他扣款_{j}"
                    result[k] = before[j]["value"]
            if len(after) == 1:
                result["交易手续费"] = after[0]["value"]
            elif len(after) >= 2:
                result["交易手续费"] = after[0]["value"]
                for j in range(1, len(after)):
                    k = "营销佣金" if j == 1 else f"扣款_{j}"
                    result[k] = after[j]["value"]
        else:
            if len(items) == 1:
                result["交易手续费"] = items[0]["value"]
            elif len(items) == 2:
                result["佣金"] = items[0]["value"]
                result["交易手续费"] = items[1]["value"]
            elif len(items) >= 3:
                result["交易手续费"] = items[-1]["value"]
                result["佣金"] = items[-2]["value"]
                for j in range(len(items) - 2):
                    k = "卖家赞助的优惠券" if j == 0 else f"其他扣款_{j}"
                    result[k] = items[j]["value"]

    classify(main_items, result)

    # ---- USD ----
    usd_match = re.search(r"USD\)\s*:?([\d.]+)\s+([\d,]+\.\d{2})", clean)
    if usd_match:
        result["总拨款金额_USD"] = float(usd_match.group(2).replace(",", ""))
        result["汇率"] = float(usd_match.group(1))

    # ---- 验证 ----
    vals = []
    for k, v in result.items():
        if isinstance(v, (int, float)) and k not in ("汇率", "总拨款金额_USD", "总拨款金额_THB"):
            vals.append(v)
    calc = sum(vals)
    actual = result.get("总拨款金额_THB", 0)
    if actual and abs(calc - actual) > 1:
        result["_验证差异"] = round(calc - actual, 2)

    return result


if __name__ == "__main__":
    import sys
    import json

    if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help"):
        print("用法: python parse_shopee_pdf.py <pdf路径 或 URL>")
        sys.exit(0)

    result = parse_shopee_pdf(sys.argv[1])
    print(json.dumps(result, ensure_ascii=False, indent=2))
