"""Shopee 卖家中心 API 纯函数封装.

通过 ``cookies`` 参数传入已有 cookie，
返回 ``ApiResult.cookies`` 是服务端 set-cookie 解析结果。
"""

import hashlib
import os
import shutil
import tempfile
import zipfile

import httpx
from dataclasses import dataclass, field
from typing import Generic, Optional, TypeVar

from utils import _json, parse_shopee_pdf, parse_zip_pdfs
from __api import (
    COMMON_HEADERS,
    DOWNLOAD_INCOME_URL,
    GET_INCOME_STATUS_URL,
    GET_INCOME_URL,
    GET_VCODE_URL,
    LOGIN_URL,
    REQUEST_INCOME_URL,
    SEND_VCODE_URL,
    SET_SHOP_URL,
)
from __models import (
    CursorPage,
    IncomeDetail,
    IncomeStatementData,
    IncomeStatementItem,
    IncomeStatementStatusItem,
    RequestIncomeStatementData,
)

T = TypeVar("T")


@dataclass
class ApiResult(Generic[T]):
    """API 调用结果. ``data`` 类型由泛型参数指定."""

    success: bool
    cookies: dict[str, str] = field(default_factory=dict)
    data: T | None = None
    response: httpx.Response | None = None


# ── 登录 ──────────────────────────────────────────────────

def login(
    phone: str,
    password: str,
    cookies: Optional[dict[str, str]] = None,
    vcode: str = "",
) -> ApiResult[dict]:
    """登录 Shopee 卖家中心.

    Args:
        phone:    手机号（含国家码）
        password: 明文密码，内部自动 MD5
        cookies:  已有 cookie（如 SPC_F）
        vcode:    短信验证码（需要时传入）
    """
    password_hash = hashlib.md5(password.encode()).hexdigest()
    payload = {
        "password_hash": password_hash,
        "remember": "true",
        "otp_type": "-1",
        "subaccount_phone": phone,
    }
    if vcode:
        payload["vcode"] = vcode

    resp = httpx.post(LOGIN_URL, data=payload,
                      headers=COMMON_HEADERS, cookies=cookies)
    data = _json(resp)
    return ApiResult(
        success=data is not None,
        cookies=dict(resp.cookies),
        data=data,
        response=resp,
    )


# ── 发送验证码 ────────────────────────────────────────────

def send_vcode(
    phone: str,
    cookies: Optional[dict[str, str]] = None,
) -> ApiResult[dict]:
    """发送短信验证码.

    TODO: 确认接口 URL 和参数后补全.
    """
    raise NotImplementedError("send_vcode 接口地址未知")
def get_vcode(
    phone: str,
    cookies: Optional[dict[str, str]] = None,
) -> ApiResult[dict]:
    """获取短信验证码.

    TODO: 确认接口 URL 和参数后补全.
    """
    raise NotImplementedError("get_vcode 接口地址未知")


# ── 设置店铺 ──────────────────────────────────────────────

def set_shop(
    shop_id: int,
    cookies: Optional[dict[str, str]] = None,
) -> ApiResult[dict]:
    """绑定/获取店铺信息.

    Args:
        shop_id: 店铺 ID
        cookies: 已有 cookie（必须含 SPC_CNSC_SESSION）
    """
    payload = {
        "cnsc_shop_id": shop_id,
    }

    resp = httpx.post(SET_SHOP_URL, json=payload,
                      headers=COMMON_HEADERS, cookies=cookies)
    return ApiResult(
        success=resp.is_success,
        cookies=dict(resp.cookies),
        data=_json(resp),
        response=resp,
    )


def get_income_report(
    start_time: int,
    end_time: int,
    cursor: str = "eyJQYXlvdXRJRCI6MCwiQ3RpbWUiOjB9Cg==", #{"PayoutID":0,"Ctime":0} 转为 Base64
    limit: int = 20,
    direction: int = 0, #1 从start_time开始, 往previous方向 0 从end_time开始, 往next方向
    cookies: Optional[dict[str, str]] = None,
) -> ApiResult[IncomeStatementData]:
    """获取进账报表.

    Args:
        start_time: 起始时间（Unix 时间戳，秒）
        end_time:   结束时间（Unix 时间戳，秒）
        limit:      最大返回记录数
        cookies:    已有 cookie（必须含 SPC_CNSC_SESSION）
    """
    payload = {
        "statement_type": "fixed_date",
        "start_time": start_time,
        "end_time": end_time,
        "pagination_info": {
            "cursor": cursor,
            "limit": limit,
            "direction": direction,
        },
    }

    resp = httpx.post(GET_INCOME_URL, json=payload, headers=COMMON_HEADERS, cookies=cookies)
    if resp.status_code != 200:
       raise Exception(f"获取进账报表失败: {resp.status_code}")
    raw = _json(resp)
    data_raw = raw.get("data")
    items = [IncomeStatementItem(**item) for item in data_raw.get("list", [])]
    prev = data_raw.get("previous_page")
    next_ = data_raw.get("next_page")
    data = IncomeStatementData(
        list=items,
        previous_page=CursorPage(**prev) if prev else None,
        next_page=CursorPage(**next_) if next_ else None,
    )
    return ApiResult(
        success=resp.is_success,
        cookies=dict(resp.cookies),
        data=data,
        response=resp,
    )


# ── 申请生成进账报表 PDF ───────────────────────────────

def request_income_statement(
    statement_type: str,
    start_time: str,
    end_time: str,
    payout_ids: list[str] | None = None,
    cookies: Optional[dict[str, str]] = None,
) -> ApiResult[RequestIncomeStatementData]:
    """申请生成进账报表 PDF.

    .. note::

        **日期格式注意** — ``start_time`` / ``end_time`` 是 ``YYYYMMDD``
        （如 ``"20251001"``），与
        :attr:`IncomeStatementItem.start_date` 的 ``YYYY-MM-DD``
        （如 ``"2025-10-01"``）**不同**，不要混用。

    Args:
        statement_type: 报表类型，如 ``"fixed_date"``
        start_time:     起始日期，格式 ``YYYYMMDD``（如 ``"20251001"``）
        end_time:       结束日期，格式 ``YYYYMMDD``（如 ``"20251001"``）
        payout_ids:     可选。传 ``None`` 则批量生成整个日期范围内的所有报表（返回 ZIP）
        cookies:        已有 cookie（必须含 SPC_CNSC_SESSION）
    """
    payload: dict = {
        "statement_type": statement_type,
        "start_time": start_time,
        "end_time": end_time,
    }
    if payout_ids is not None:
        payload["payout_ids"] = payout_ids

    resp = httpx.post(REQUEST_INCOME_URL, json=payload,
                      headers=COMMON_HEADERS, cookies=cookies)
    raw = _json(resp)
    data = RequestIncomeStatementData(document_id=raw["document_id"]) if raw else None
    return ApiResult(
        success=resp.is_success,
        cookies=dict(resp.cookies),
        data=data,
        response=resp,
    )


# ── 查询进账报表生成状态 ───────────────────────────────

def get_income_statement_status(
    document_ids: list[int],
    cookies: Optional[dict[str, str]] = None,
) -> ApiResult[list[IncomeStatementStatusItem]]:
    """查询进账报表 PDF 的生成状态.

    Args:
        document_ids: 要查询状态的 document_id 列表
        cookies:      已有 cookie（必须含 SPC_CNSC_SESSION）

    Returns:
        ``ApiResult.data`` 为状态列表，每个元素包含
        ``document_id`` / ``file_name`` / ``status`` / ``generated_time``.
    """
    payload = {"document_ids": document_ids}

    resp = httpx.post(GET_INCOME_STATUS_URL, json=payload,
                      headers=COMMON_HEADERS, cookies=cookies)
    raw = _json(resp)
    items = [IncomeStatementStatusItem(**item) for item in raw.get("list", [])] if raw else []
    return ApiResult(
        success=resp.is_success,
        cookies=dict(resp.cookies),
        data=items,
        response=resp,
    )


# ── 下载进账报表 PDF ───────────────────────────────────

def get_income_detail(
    document_id: int,
    save: bool = False,
    cookies: Optional[dict[str, str]] = None,
) -> ApiResult[list[IncomeDetail]]:
    """获取进账报表详情（下载 → 解析 PDF/ZIP 返回结构化数据）.

    自动识别响应是单一 PDF 还是 ZIP 压缩包（同一天多笔 payout 时），
    统一返回 ``list[IncomeDetail]``。

    Args:
        document_id: 要获取详情的报表 document_id
        save:        是否将 PDF 保存到 ``instance/income/{日期}.pdf``
        cookies:     已有 cookie（必须含 SPC_CNSC_SESSION）
    """
    resp = httpx.get(
        DOWNLOAD_INCOME_URL,
        params={"document_id": document_id},
        headers=COMMON_HEADERS,
        cookies=cookies,
    )
    if not resp.is_success:
        return ApiResult(
            success=False,
            cookies=dict(resp.cookies),
            data=[],
            response=resp,
        )

    # 保存到临时文件，判断是 ZIP 还是单一 PDF
    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as f:
        f.write(resp.content)
        tmp_path = f.name

    _instance_dir = os.path.join(
        os.path.dirname(os.path.dirname(__file__)), "instance", "income"
    )

    try:
        if zipfile.is_zipfile(tmp_path):
            details = parse_zip_pdfs(tmp_path, _instance_dir if save else None)
        else:
            detail = parse_shopee_pdf(tmp_path)
            if save:
                os.makedirs(_instance_dir, exist_ok=True)
                save_path = os.path.join(_instance_dir, f"{detail.statement_date}.pdf")
                shutil.move(tmp_path, save_path)
            else:
                os.unlink(tmp_path)
            details = [detail]
    except Exception:
        os.unlink(tmp_path)
        raise

    return ApiResult(
        success=True,
        cookies=dict(resp.cookies),
        data=details,
        response=resp,
    )


# if __name__ == "__main__":
#     print(login("", "123456"))