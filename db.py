"""PostgreSQL 持久化 —— 用户账号/凭证存储.

连接方式：默认连本机 5432，数据库名 `shopee`。
可通过环境变量 `PG_DSN` 覆盖，如：

    set PG_DSN=postgresql://user:pass@host:5432/dbname

使用前先初始化表：

    python -c "import db; db.init_db()"
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Optional

import psycopg2
import psycopg2.extras

DSN = os.getenv("PG_DSN", "dbname=shopee user=postgres password=postgres host=localhost")

_NOW_TS = "EXTRACT(EPOCH FROM NOW())::BIGINT"  # 当前 Unix 时间戳（秒）


def _get_conn(**kwargs):
    return psycopg2.connect(DSN, **kwargs)


# ── 表结构 ──────────────────────────────────────────────

def init_db():
    """创建 users 表（幂等）. 部署后运行一次."""
    with _get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                CREATE TABLE IF NOT EXISTS users (
                    id               SERIAL PRIMARY KEY,
                    phone            VARCHAR(20) UNIQUE NOT NULL,
                    password         TEXT NOT NULL,
                    spc_f            TEXT,
                    spc_cnsc_session TEXT,
                    shop_id          INTEGER,
                    updated_at       BIGINT DEFAULT EXTRACT(EPOCH FROM NOW())::BIGINT
                )
            """)
        conn.commit()


# ── 数据模型 ────────────────────────────────────────────

@dataclass
class User:
    id: int
    phone: str
    password: str
    spc_f: Optional[str] = None
    spc_cnsc_session: Optional[str] = None
    shop_id: Optional[int] = None
    updated_at: Optional[int] = None  # Unix 时间戳（秒）


# ── CRUD ────────────────────────────────────────────────

def get_user(phone: str) -> Optional[User]:
    """按手机号查找用户."""
    with _get_conn(cursor_factory=psycopg2.extras.RealDictCursor) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM users WHERE phone = %s", (phone,))
            row = cur.fetchone()
            return User(**row) if row else None


def upsert_user(
    phone: str,
    password: str,
    spc_f: Optional[str] = None,
    spc_cnsc_session: Optional[str] = None,
    shop_id: Optional[int] = None,
) -> User:
    """插入新用户或更新已有用户的凭证."""
    with _get_conn(cursor_factory=psycopg2.extras.RealDictCursor) as conn:
        with conn.cursor() as cur:
            cur.execute(f"""
                INSERT INTO users (phone, password, spc_f, spc_cnsc_session, shop_id, updated_at)
                VALUES (%s, %s, %s, %s, %s, {_NOW_TS})
                ON CONFLICT (phone) DO UPDATE SET
                    password        = COALESCE(NULLIF(%s, ''),        users.password),
                    spc_f           = COALESCE(NULLIF(%s, ''),        users.spc_f),
                    spc_cnsc_session= COALESCE(NULLIF(%s, ''),        users.spc_cnsc_session),
                    shop_id         = COALESCE(%s,                    users.shop_id),
                    updated_at      = {_NOW_TS}
                RETURNING *
            """, (phone, password, spc_f, spc_cnsc_session, shop_id,
                  password, spc_f, spc_cnsc_session, shop_id))
            row = cur.fetchone()
            conn.commit()
            return User(**row)


def update_session(phone: str, spc_f: str, spc_cnsc_session: str):
    """仅更新登录凭证（简化版 upsert，方便登录成功后调用）. 用户已存在时使用."""
    with _get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(f"""
                UPDATE users
                SET spc_f = %s, spc_cnsc_session = %s, updated_at = {_NOW_TS}
                WHERE phone = %s
            """, (spc_f, spc_cnsc_session, phone))
        conn.commit()


def list_users() -> list[User]:
    """列出所有用户."""
    with _get_conn(cursor_factory=psycopg2.extras.RealDictCursor) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM users ORDER BY id")
            return [User(**row) for row in cur.fetchall()]
