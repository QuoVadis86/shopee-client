"""测试：DB 恢复 → set_shop → 进账报表（完整 cookie 链）."""
import time
from sdk.client import Client
from sdk.tools import Tools
from sdk.utils import fmt_thb
import sdk.__db as __db

cli = Client(phone="8613107126910", password="sweethome2025", shop_id=1559774209)
print(f"DB cookies: { {k: v[:20] for k, v in cli._cookies.items()} }")

# 清掉过期 session，只留 SPC_F 重新登录
spc_f = cli._cookies.get("SPC_F", "")
cli._cookies = {"SPC_F": spc_f}
__db.update_session(cli.phone, spc_f, "")

ok = cli.login()
print(f"\nlogin() → {ok}")
print(f"cookies after login: { {k: v[:25] for k, v in cli._cookies.items()} }")
if not ok:
    print(f"need_vcode={cli.need_vcode}")
    exit(1)

ok = cli.set_shop()
print(f"\nset_shop() → {ok}")
if ok:
    print(f"  shop: {cli._last_shop_data}")
print(f"cookies after set_shop: { {k: v[:25] for k, v in cli._cookies.items()} }")

tools = Tools(cli)
result = tools.sum_income(
    start_time=1735689600, end_time=int(time.time()), limit=100,
)
print(f"\n=== 2025~ 进账报表 ===")
print(f"笔数: {result['count']}")
print(f"金额: {fmt_thb(result['total_raw'])}")
if result["items"]:
    for item in result["items"]:
        print(f"  {item['display_name']}  {fmt_thb(item['income_amount'])}")
else:
    print("(空)")
