"""Shopee 卖家中心 API 端点与通用配置.

所有 URL 按接口分组，便于维护和切换环境。
"""

# ── 通用请求头 ──────────────────────────────────────────
# 所有 API 请求共用，模拟 Chrome 浏览器行为

COMMON_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/147.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
    "Accept-Encoding": "gzip, deflate, br, zstd",
}


# ── 登录 ────────────────────────────────────────────────
# 卖家中心账号密码登录

LOGIN_URL = "https://seller.shopee.cn/api/cnsc/selleraccount/login/"


# ── 短信验证码 ──────────────────────────────────────────
# TODO: 确认接口 URL 和参数后补全

SEND_VCODE_URL = ""  # 发送验证码
GET_VCODE_URL = ""   # 获取验证码


# ── 店铺管理 ────────────────────────────────────────────
# 绑定/切换 Shopee 店铺

SET_SHOP_URL = "https://seller.shopee.cn/api/cnsc/selleraccount/get_or_set_shop/"


# ── 进账报表 ────────────────────────────────────────────
# 获取可生成的进账报表列表（含分页）

GET_INCOME_URL = (
    "https://seller.shopee.cn/api/v4/accounting/cbpc/seller_income/"
    "income_statement/get_generatable_income_statements"
)

# 提交申请，生成进账报表 PDF

REQUEST_INCOME_URL = (
    "https://seller.shopee.cn/api/v4/accounting/cbpc/seller_income/"
    "income_statement/request_income_statement_batch_generate"
)

# 查询进账报表生成状态（按 document_id）

GET_INCOME_STATUS_URL = (
    "https://seller.shopee.cn/api/v4/accounting/cbpc/seller_income/"
    "income_statement/get_generated_income_statements_by_ids"
)

# 下载进账报表 PDF 文件（GET，参数 ?document_id=xxx）

DOWNLOAD_INCOME_URL = (
    "https://seller.shopee.cn/api/v4/accounting/cbpc/seller_income/"
    "income_statement/download_income_statement_file"
)


# ── 钱包/交易记录 ──────────────────────────────────────
# 营销钱包交易流水（含广告扣费、充值等）

TRANSACTION_URL = (
    "https://seller.shopee.cn/api/pas/v1/transaction_history/get/"
)
