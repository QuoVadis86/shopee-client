"""PostgreSQL 持久化 —— 用户账号/凭证存储.

连接方式：默认连本机 5432，数据库名 `shopee`。
可通过环境变量 `PG_DSN` 覆盖，如：

    set PG_DSN=postgresql://user:pass@host:5432/dbname

使用前先初始化表：

    python -c "import sdk.__db; sdk.__db.init_db()"
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from typing import Optional

import psycopg2
import psycopg2.extras

DSN = os.getenv(
    "PG_DSN", "dbname=shopee user=postgres password=postgres host=localhost")

_NOW_TS = "EXTRACT(EPOCH FROM NOW())::BIGINT"  # 当前 Unix 时间戳（秒）


def _get_conn(**kwargs):
    return psycopg2.connect(DSN, **kwargs)


# ── 表结构 ──────────────────────────────────────────────

def init_db():
    """创建 users / shops 表（幂等）. 部署后运行一次."""
    with _get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                CREATE TABLE IF NOT EXISTS users (
                    id               SERIAL PRIMARY KEY,
                    phone            VARCHAR(20) UNIQUE NOT NULL,
                    password         TEXT NOT NULL,
                    updated_at       BIGINT DEFAULT EXTRACT(EPOCH FROM NOW())::BIGINT,
                    created_at       BIGINT DEFAULT EXTRACT(EPOCH FROM NOW())::BIGINT,
                    deleted_at       BIGINT
                )
            """)
            cur.execute("""
                CREATE TABLE IF NOT EXISTS shops (
                    id               SERIAL PRIMARY KEY,
                    user_id          INTEGER NOT NULL,
                    name             TEXT NOT NULL,
                    shopee_id        INTEGER NOT NULL,
                    cookies          JSONB,
                    updated_at       BIGINT DEFAULT EXTRACT(EPOCH FROM NOW())::BIGINT,
                    created_at       BIGINT DEFAULT EXTRACT(EPOCH FROM NOW())::BIGINT,
                    deleted_at       BIGINT
                )
            """)
            # 索引：按 user_id 查 shops
            cur.execute("""
                CREATE INDEX IF NOT EXISTS idx_shops_user_id ON shops(user_id)
            """)
        conn.commit()


# ── 数据模型 ────────────────────────────────────────────

@dataclass
class User:
    id: int
    phone: str
    password: str
    shops: list[Shop] = field(default_factory=list)  # 非持久字段，联查填充
    updated_at: Optional[int] = None  # Unix 时间戳（秒）
    created_at: Optional[int] = None
    deleted_at: Optional[int] = None


@dataclass
class Shop:
    id: int
    user_id: int
    name: str
    shopee_id: int                     # Shopee 店铺 ID
    cookies: Optional[dict] = None
    updated_at: Optional[int] = None   # Unix 时间戳（秒）
    created_at: Optional[int] = None
    deleted_at: Optional[int] = None


# ── 行 → dataclass 辅助 ────────────────────────────────

def _row_to_user(row: tuple, columns: list[str]) -> User:
    kwargs = dict(zip(columns, row))
    kwargs["shops"] = []  # 默认空列表，不在这里填充
    return User(**kwargs)


def _row_to_shop(row: tuple, columns: list[str]) -> Shop:
    kwargs = dict(zip(columns, row))
    # cookies 从 JSONB 反序列化
    if kwargs.get("cookies") is not None and isinstance(kwargs["cookies"], str):
        kwargs["cookies"] = json.loads(kwargs["cookies"])
    return Shop(**kwargs)


# ── User CRUD ───────────────────────────────────────────

def create_user(phone: str, password: str) -> User:
    """创建用户，返回完整 User 对象."""
    with _get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                INSERT INTO users (phone, password)
                VALUES (%s, %s)
                RETURNING id, phone, password, updated_at, created_at, deleted_at
            """, (phone, password))
            row = cur.fetchone()
        conn.commit()
    columns = ["id", "phone", "password", "updated_at", "created_at", "deleted_at"]
    return _row_to_user(row, columns)


def get_user(user_id: int) -> Optional[User]:
    """按 ID 查询用户（未删除的）."""
    with _get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT id, phone, password, updated_at, created_at, deleted_at
                FROM users
                WHERE id = %s AND deleted_at IS NULL
            """, (user_id,))
            row = cur.fetchone()
    if row is None:
        return None
    columns = ["id", "phone", "password", "updated_at", "created_at", "deleted_at"]
    return _row_to_user(row, columns)


def get_user_by_phone(phone: str) -> Optional[User]:
    """按手机号查询用户（未删除的）."""
    with _get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT id, phone, password, updated_at, created_at, deleted_at
                FROM users
                WHERE phone = %s AND deleted_at IS NULL
            """, (phone,))
            row = cur.fetchone()
    if row is None:
        return None
    columns = ["id", "phone", "password", "updated_at", "created_at", "deleted_at"]
    return _row_to_user(row, columns)


def update_user(user: User) -> None:
    """更新用户（phone / password）. 自动刷新 updated_at."""
    with _get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                UPDATE users
                SET phone = %s,
                    password = %s,
                    updated_at = {now}
                WHERE id = %s AND deleted_at IS NULL
            """.format(now=_NOW_TS), (user.phone, user.password, user.id))
        conn.commit()


def soft_delete_user(user_id: int) -> None:
    """软删除用户."""
    with _get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                UPDATE users
                SET deleted_at = {now}
                WHERE id = %s AND deleted_at IS NULL
            """.format(now=_NOW_TS), (user_id,))
        conn.commit()


# ── Shop CRUD ───────────────────────────────────────────

def create_shop(user_id: int, name: str, shopee_id: int,
                cookies: Optional[dict] = None) -> Shop:
    """为用户创建店铺，返回完整 Shop 对象."""
    cookies_json = json.dumps(cookies) if cookies is not None else None
    with _get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                INSERT INTO shops (user_id, name, shopee_id, cookies)
                VALUES (%s, %s, %s, %s)
                RETURNING id, user_id, name, shopee_id, cookies,
                          updated_at, created_at, deleted_at
            """, (user_id, name, shopee_id, cookies_json))
            row = cur.fetchone()
        conn.commit()
    columns = ["id", "user_id", "name", "shopee_id", "cookies",
               "updated_at", "created_at", "deleted_at"]
    return _row_to_shop(row, columns)


def get_shop_by_shopee_id(shopee_id: int) -> Optional[Shop]:
    """按 Shopee 店铺 ID 查询店铺（未删除的）."""
    with _get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT id, user_id, name, shopee_id, cookies,
                       updated_at, created_at, deleted_at
                FROM shops
                WHERE shopee_id = %s AND deleted_at IS NULL
            """, (shopee_id,))
            row = cur.fetchone()
    if row is None:
        return None
    columns = ["id", "user_id", "name", "shopee_id", "cookies",
               "updated_at", "created_at", "deleted_at"]
    return _row_to_shop(row, columns)


def get_shop(shop_id: int) -> Optional[Shop]:
    """按 ID 查询店铺（未删除的）."""
    with _get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT id, user_id, name, shopee_id, cookies,
                       updated_at, created_at, deleted_at
                FROM shops
                WHERE id = %s AND deleted_at IS NULL
            """, (shop_id,))
            row = cur.fetchone()
    if row is None:
        return None
    columns = ["id", "user_id", "name", "shopee_id", "cookies",
               "updated_at", "created_at", "deleted_at"]
    return _row_to_shop(row, columns)


def get_shops_by_user(user_id: int) -> list[Shop]:
    """查询某个用户的所有店铺（未删除的）."""
    with _get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT id, user_id, name, shopee_id, cookies,
                       updated_at, created_at, deleted_at
                FROM shops
                WHERE user_id = %s AND deleted_at IS NULL
                ORDER BY id
            """, (user_id,))
            rows = cur.fetchall()
    columns = ["id", "user_id", "name", "shopee_id", "cookies",
               "updated_at", "created_at", "deleted_at"]
    return [_row_to_shop(r, columns) for r in rows]


def update_shop(shop: Shop) -> None:
    """更新店铺信息. 自动刷新 updated_at."""
    cookies_json = json.dumps(shop.cookies) if shop.cookies is not None else None
    with _get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                UPDATE shops
                SET name = %s,
                    shopee_id = %s,
                    cookies = %s,
                    updated_at = {now}
                WHERE id = %s AND deleted_at IS NULL
            """.format(now=_NOW_TS),
                        (shop.name, shop.shopee_id, cookies_json, shop.id))
        conn.commit()


def soft_delete_shop(shop_id: int) -> None:
    """软删除店铺."""
    with _get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                UPDATE shops
                SET deleted_at = {now}
                WHERE id = %s AND deleted_at IS NULL
            """.format(now=_NOW_TS), (shop_id,))
        conn.commit()


# ── 联查 ────────────────────────────────────────────────

def get_user_with_shops(user_id: int) -> Optional[User]:
    """查询用户并附带其所有店铺列表."""
    user = get_user(user_id)
    if user is None:
        return None
    user.shops = get_shops_by_user(user_id)
    return user
