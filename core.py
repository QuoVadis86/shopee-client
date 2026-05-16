"""Shopee 卖家中心 API 纯函数封装.

所有函数**不维护状态**，通过 ``cookies`` 参数传入已有 cookie，
返回 ``ApiResult.cookies`` 是服务端 set-cookie 解析结果。
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from typing import Optional

import httpx

LOGIN_URL = "https://seller.shopee.cn/api/cnsc/selleraccount/login/"
SET_SHOP_URL = "https://seller.shopee.cn/api/cnsc/selleraccount/get_or_set_shop/"
SEND_VCODE_URL = ""  # TODO: 填入发送验证码接口地址

COMMON_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/147.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
    "Accept-Encoding": "gzip, deflate, br, zstd",
}


def _build_headers(cookies: Optional[dict[str, str]] = None) -> dict[str, str]:
    """构造公共 headers，含 Cookie 头."""
    h = dict(COMMON_HEADERS)
    if cookies:
        h["Cookie"] = "; ".join(f"{k}={v}" for k, v in cookies.items())
    return h


def _try_json(resp: httpx.Response) -> dict | None:
    try:
        return resp.json()
    except Exception:
        return None


@dataclass
class ApiResult:
    """API 调用结果."""

    success: bool
    cookies: dict[str, str] = field(default_factory=dict)
    data: dict | None = None
    response: httpx.Response | None = None


# ── 登录 ──────────────────────────────────────────────────

def login(
    phone: str,
    password: str,
    cookies: Optional[dict[str, str]] = None,
    vcode: str = "",
) -> ApiResult:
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

    headers = _build_headers(cookies)
    headers["Content-Type"] = "application/x-www-form-urlencoded"

    with httpx.Client(verify=False) as client:
        resp = client.post(LOGIN_URL, data=payload, headers=headers)
        data = _try_json(resp)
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
) -> ApiResult:
    """发送短信验证码.

    TODO: 确认接口 URL 和参数后补全.
    """
    raise NotImplementedError("send_vcode 接口地址未知")


# ── 设置店铺 ──────────────────────────────────────────────

def set_shop(
    shop_id: int,
    cookies: Optional[dict[str, str]] = None,
) -> ApiResult:
    """绑定/获取店铺信息.

    Args:
        shop_id: 店铺 ID
        cookies: 已有 cookie（必须含 SPC_CNSC_SESSION）
    """
    headers = _build_headers(cookies)
    headers["Content-Type"] = "application/json"

    with httpx.Client(verify=False) as client:
        resp = client.post(SET_SHOP_URL, json={"cnsc_shop_id": shop_id}, headers=headers)
        return ApiResult(
            success=resp.is_success,
            cookies=dict(resp.cookies),
            data=_try_json(resp),
            response=resp,
        )
