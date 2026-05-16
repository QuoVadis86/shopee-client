# Shopee 卖家中心登录流程

## 整体链式流程图

```
 ┌─────────────────────────────────────────────────────────────┐
 │ 1. login(phone, password)          spc_f=""                  │
 │    → set-cookie: SPC_F（未验证）                               │
 └──────────────┬──────────────────────────────────────────────┘
                │
                ▼
 ┌─────────────────────────────────────────────────────────────┐
 │ 2. send_vcode(phone)              ← 需补充接口地址            │
 │    → 短信发送验证码到手机                                      │
 └──────────────┬──────────────────────────────────────────────┘
                │  用户填写收到的验证码
                ▼
 ┌─────────────────────────────────────────────────────────────┐
 │ 3. login(phone, password, spc_f, vcode)      vcode 必填      │
 │    → set-cookie: SPC_F（已验证）+ SPC_CNSC_SESSION            │
 └──────────────┬──────────────────────────────────────────────┘
                │  保存到 DB
                ▼
 ┌─────────────────────────────────────────────────────────────┐
 │ 4. set_shop(cnsc_session, shop_id)                            │
 │    → set-cookie: 新的 SPC_CNSC_SESSION（绑定到该店铺）          │
 └──────────────┬──────────────────────────────────────────────┘
                │  保存到 DB
                ▼
 ┌─────────────────────────────────────────────────────────────┐
 │ 5. 后续订单/商品接口                                           │
 │    Cookie: SPC_CNSC_SESSION=上一步得到的值                     │
 │                                                               │
 │    ≈ 20 天后过期 → 回到步骤 3（已有 SPC_F，无需验证码，直接换     │
 │    新 session）→ 如果 3 失败（SPC_F 也过期）→ 回到步骤 1        │
 └─────────────────────────────────────────────────────────────┘
```

---

## 三种登录场景详细说明

### 场景 A：首次登录 / SPF_C 已过期

```python
# 步骤 1 — 获取未验证 SPC_F
res = core.login(phone="8613107126910", password="sweethome2025")
unverified_spc_f = res.cookies.get("SPC_F")

# 步骤 2 — 触发短信（接口待补充）
# core.send_vcode(phone="8613107126910")

# 步骤 3 — 用户输入验证码后验证
res = core.login(
    phone="8613107126910",
    password="sweethome2025",
    spc_f=unverified_spc_f,
    vcode=input("输入短信验证码: "),
)
verified_spc_f = res.cookies.get("SPC_F")
session = res.cookies.get("SPC_CNSC_SESSION")
```

### 场景 B：SPC_F 仍有效，session 过期

```python
user = db.get_user("8613107126910")
res = core.login(
    phone=user.phone,
    password=user.password,
    spc_f=user.spc_f,
)
# res.success → True，无需验证码
session = res.cookies.get("SPC_CNSC_SESSION")
```

### 场景 C：全部有效，正常调用

```python
user = db.get_user("8613107126910")
shop_res = core.set_shop(
    cnsc_session=user.spc_cnsc_session,
    shop_id=1559774209,
)
db.update_session(user.phone, user.spc_f, shop_res.cookies["SPC_CNSC_SESSION"])
# 用 shop_res.cookies["SPC_CNSC_SESSION"] 调订单接口
```

---

---

## 客户端用法（推荐）

```python
from client import Client

cli = Client(
    phone="8613107126910",
    password="sweethome2025",
    shop_id=1559774209,      # 可选，不传则后续手动 set_shop()
)

# ── 正常情况（从 DB 恢复 session，直接请求）──
resp = cli.get("https://seller.shopee.cn/api/cnsc/orders/...")
# 内部自动：DB 恢复 → 若 session 过期用 SPC_F 续期 → 若首次自动 set_shop → 携带 cookie → 请求

# ── 如果连续 20 天没调用，session 过期，SPC_F 还能用 ──
# Client 在 request() 中遇到 401 自动用 SPC_F 续期后重试，你完全无感

# ── SPC_F 也过期了，需要验证码 ──
cli.login()                          # 返回 False
# cli.need_vcode → True
input_code = input(f"[{cli.phone}] 输入短信验证码: ")
cli.login(vcode=input_code)          # 返回 True
resp = cli.get("https://seller.shopee.cn/api/cnsc/orders/...")
```

### Client 方法速查

| 方法 | 用途 |
|------|------|
| `login(vcode="")` | 登录/续期，自动判断是否需要验证码 |
| `property need_vcode` | 是否需要验证码 |
| `set_shop(shop_id)` | 绑定店铺（刷新 SPC_CNSC_SESSION） |
| `request(method, url, **kwargs)` | 通用请求，自动 cookie + 续期 + 401 重试 |
| `get(url, **kwargs)` | GET 简写 |
| `post(url, **kwargs)` | POST 简写 |

### Client 自动行为

1. **初始化**：自动从 PostgreSQL 加载该手机号的 `spc_f` 和 `spc_cnsc_session`
2. **首次 `request()`**：自动检查 session → 过期则续期 → 自动 `set_shop()` → 携带 cookie 发请求
3. **`401` 响应**：自动用 `spc_f` 续期一次并重试；连 `spc_f` 都过期则抛出 `PermissionError` 提示输入验证码
4. **每次响应**：如果 `set-cookie` 有新 `SPC_CNSC_SESSION`，自动更新并写入 DB

---

## cookie 有效期说明

| Cookie | 来源 | 大致有效期 | 说明 |
|--------|------|-----------|------|
| SPC_F（未验证） | login() 首次 | 短（几分钟） | 仅用于换取验证码验证 |
| SPC_F（已验证） | login() + vcode | ≈ 很长（可能不限期） | 此后可复用跳过验证码 |
| SPC_CNSC_SESSION | login() / set_shop() | ≈ 20 天 | 主要凭证，过期后重新 login() 换新 |
| 其他（CNSC_SSO 等） | 同上 | 不定 | 辅助 cookie |

---

## PostgreSQL 表结构

库名：`shopee`（默认，可改 `PG_DSN` 环境变量）

```sql
CREATE TABLE users (
    id               SERIAL PRIMARY KEY,
    phone            VARCHAR(20) UNIQUE NOT NULL,  -- 手机号
    password         TEXT NOT NULL,                 -- 明文密码（本地库，安全可控）
    spc_f            TEXT,                          -- 已验证的 SPC_F
    spc_cnsc_session TEXT,                          -- 当前 SPC_CNSC_SESSION
    shop_id          INTEGER,                       -- 绑定的店铺 ID
    updated_at       TIMESTAMP DEFAULT NOW()
);
```

### db.py 函数速查

| 函数 | 用途 |
|------|------|
| `init_db()` | 建表，运行一次 |
| `get_user(phone)` | 查单个用户 |
| `upsert_user(phone, password, ...)` | 增/改用户 |
| `update_session(phone, spc_f, session)` | 登录成功后只更新凭证 |
| `list_users()` | 列出所有用户 |

---

## 自动化续期伪代码

```python
def ensure_session(phone: str) -> str:
    """确保有可用 session，返回 SPC_CNSC_SESSION."""
    user = db.get_user(phone)

    # 先试现有 session 是否还活着（实际调一个轻量接口检查）
    if user and user.spc_cnsc_session:
        # TODO: 调一个状态检查接口，如果 200 直接返回
        pass

    # 尝试用已验证的 SPC_F 直接换 session
    if user and user.spc_f:
        res = core.login(user.phone, user.password, spc_f=user.spc_f)
        if res.success:
            db.update_session(phone, user.spc_f, res.cookies["SPC_CNSC_SESSION"])
            return res.cookies["SPC_CNSC_SESSION"]

    # SPC_F 也过期了 → 走完整流程（需要用户输入验证码）
    res = core.login(user.phone, user.password)
    unverified_spc_f = res.cookies.get("SPC_F")
    # core.send_vcode(phone)   ← 补全后去掉注释
    vcode = input(f"[{phone}] 输入短信验证码: ")
    res = core.login(user.phone, user.password, spc_f=unverified_spc_f, vcode=vcode)
    db.update_session(phone, res.cookies["SPC_F"], res.cookies["SPC_CNSC_SESSION"])
    return res.cookies["SPC_CNSC_SESSION"]
```
