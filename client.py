"""Shopee 卖家中心 SDK 客户端.

维护 ``self._cookies`` 管理所有 cookie 的传递和持久化，
底层调 ``core`` 的纯函数发请求。
"""
from __future__ import annotations

import httpx

import core
import db


class Client:
    def __init__(self, phone: str, password: str, shop_id: int = 0):
        self.phone = phone
        self.password = password
        self.shop_id = shop_id
        self._cookies: dict[str, str] = {}
        self._shop_bound = False
        self._last_shop_data: dict | None = None
        self._load_from_db()

    # ── DB ────────────────────────────────────────────────────

    def _load_from_db(self):
        user = db.get_user(self.phone)
        if user:
            if user.spc_f:
                self._cookies["SPC_F"] = user.spc_f
            if user.spc_cnsc_session:
                self._cookies["SPC_CNSC_SESSION"] = user.spc_cnsc_session

    def _save(self):
        spc_f = self._cookies.get("SPC_F", "")
        session = self._cookies.get("SPC_CNSC_SESSION", "")
        db.update_session(self.phone, spc_f, session)

    # ── 登录 / 续期 ──────────────────────────────────────────

    def login(self, vcode: str = "") -> bool:
        """登录或续期 session.

        - 有 SPC_F → 尝试复用（免验证码）
        - 有 SPC_F + vcode → 验证码登录
        - 都无 → 首次握手（返回未验证 SPC_F）
        """
        res = core.login(self.phone, self.password, self._cookies, vcode)
        if not res.success:
            return False

        self._cookies.update(res.cookies)
        if self._cookies.get("SPC_CNSC_SESSION"):
            self._shop_bound = False
            self._save()
            return True

        # 有 SPC_F 但无 SPC_CNSC_SESSION → 需要验证码
        self._save()
        return False

    @property
    def need_vcode(self) -> bool:
        """是否需要验证码（有 SPC_F 但无 session）. """
        return "SPC_F" in self._cookies and "SPC_CNSC_SESSION" not in self._cookies

    # ── 店铺绑定 ────────────────────────────────────────────

    def set_shop(self, shop_id: int | None = None) -> bool:
        """绑定到指定店铺."""
        sid = shop_id or self.shop_id
        if not sid:
            raise ValueError("需要 shop_id")

        if "SPC_CNSC_SESSION" not in self._cookies:
            self.login()

        res = core.set_shop(sid, self._cookies)
        if not res.success:
            return False

        self._cookies.update(res.cookies)
        self.shop_id = sid
        self._shop_bound = True
        self._last_shop_data = res.data
        self._save()
        return True

    # ── 通用请求（自动携带全量 cookie） ──────────────────────

    def request(
        self,
        method: str,
        url: str,
        *,
        retry: bool = True,
        **kwargs,
    ) -> httpx.Response:
        """通用 HTTP 请求，自动管理 cookie.

        自动完成:
          1. 确保 session 有效
          2. 确保已绑定店铺
          3. 携带全量 cookie
          4. 401 时自动续期重试一次
          5. 响应中的 set-cookie 自动更新到 ``self._cookies``
        """
        # 1. session
        if "SPC_CNSC_SESSION" not in self._cookies:
            self.login()

        # 2. 绑定店铺
        if self.shop_id and not self._shop_bound:
            self.set_shop()

        # 3. 构造请求
        cookie_str = "; ".join(f"{k}={v}" for k, v in self._cookies.items())
        headers = dict(core.COMMON_HEADERS)
        headers.update(kwargs.pop("headers", {}))
        headers["Cookie"] = cookie_str

        with httpx.Client(verify=False) as client:
            resp = client.request(method, url, headers=headers, **kwargs)

            # 4. 401 续期重试
            if resp.status_code == 401 and retry:
                if "SPC_F" in self._cookies:
                    self.login()
                else:
                    raise PermissionError(
                        f"[{self.phone}] session 过期且无 SPC_F，"
                        "请调用 login(vcode=...) 输入验证码"
                    )
                if self.shop_id:
                    self.set_shop()
                cookie_str = "; ".join(f"{k}={v}" for k, v in self._cookies.items())
                headers["Cookie"] = cookie_str
                resp = client.request(method, url, headers=headers, **kwargs)

            # 5. 更新 cookie
            resp_cookies = dict(resp.cookies)
            if resp_cookies:
                self._cookies.update(resp_cookies)
                if "SPC_CNSC_SESSION" in resp_cookies or "SPC_F" in resp_cookies:
                    self._save()

            return resp

    def get(self, url: str, **kwargs) -> httpx.Response:
        return self.request("GET", url, **kwargs)

    def post(self, url: str, **kwargs) -> httpx.Response:
        return self.request("POST", url, **kwargs)

    # ── 业务接口 ─────────────────────────────────────────────

    INCOME_STATEMENT_URL = (
        "https://seller.shopee.cn/api/v4/accounting/cbpc/"
        "seller_income/income_statement/"
        "get_generatable_income_statements"
    )

    def get_income_statements(
        self,
        start_time: int,
        end_time: int,
        cursor: str = "",
        limit: int = 10,
        direction: int = 1,
    ) -> httpx.Response:
        """获取进账报表列表."""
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
        return self.post(self.INCOME_STATEMENT_URL, json=payload)

    # ── 业务接口占位 ─────────────────────────────────────────

    def get_orders(self, **params) -> httpx.Response:
        raise NotImplementedError("get_orders 接口地址未知")

    def get_order_detail(self, order_id: str) -> httpx.Response:
        raise NotImplementedError("get_order_detail 接口地址未知")
