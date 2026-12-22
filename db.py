"""
db.py — จัดการการเชื่อมต่อฐานข้อมูลแบบ Dual-Mode (TiDB Cloud MySQL + SQLite Fallback)
- แก้บั๊ก SQLite execute() คืนค่า lastrowid เก่าเมื่อรัน UPDATE/DELETE
- แก้รูปแบบ TLS SSL dict สำหรับ PyMySQL ให้ต่อ TiDB Cloud Serverless ได้เสถียร
- แปลง placeholder '?' เป็น '%s' อัตโนมัติเมื่อทำงานบน MySQL/TiDB เพื่อกัน SQL Injection
"""
from __future__ import annotations

import os
import sqlite3
from typing import Any
from urllib.parse import unquote, urlparse

from flask import g

import config

try:
    import pymysql
    import pymysql.cursors
except ImportError:
    pymysql = None

try:
    import certifi
except ImportError:
    certifi = None


def parse_mysql_url(url: str) -> dict[str, Any]:
    parsed = urlparse(url)
    return {
        "host": parsed.hostname or "",
        "port": parsed.port or 4000,
        "user": unquote(parsed.username or ""),
        "password": unquote(parsed.password or ""),
        "database": (parsed.path or "/test").lstrip("/") or "test",
    }


def get_mysql_settings() -> dict[str, Any] | None:
    if config.DATABASE_URL and config.DATABASE_URL.lower().startswith(
        ("mysql://", "mysql+pymysql://", "tidb://")
    ):
        return parse_mysql_url(config.DATABASE_URL)
    if config.TIDB_HOST and config.TIDB_USER:
        return {
            "host": config.TIDB_HOST,
            "port": config.TIDB_PORT,
            "user": config.TIDB_USER,
            "password": config.TIDB_PASSWORD,
            "database": config.TIDB_DB,
        }
    return None


def get_db_engine() -> str:
    return "tidb" if (get_mysql_settings() and pymysql is not None) else "sqlite"


def is_tidb() -> bool:
    return get_db_engine() == "tidb"


def _connect_tidb():
    settings = get_mysql_settings()
    if not settings:
        raise RuntimeError("ยังไม่ได้ตั้งค่าการเชื่อมต่อ TiDB Cloud")
    ca_path = config.TIDB_SSL_CA or (certifi.where() if certifi else None)
    # PyMySQL ใช้ dict ของ TLS options โดยตรง (ห้ามซ้อน key {"ssl": {}})
    ssl_cfg = {"ca": ca_path} if (ca_path and os.path.exists(ca_path)) else {}

    return pymysql.connect(
        host=settings["host"],
        port=settings["port"],
        user=settings["user"],
        password=settings["password"],
        database=settings["database"],
        charset="utf8mb4",
        cursorclass=pymysql.cursors.DictCursor,
        autocommit=False,
        ssl=ssl_cfg,
        connect_timeout=10,
        read_timeout=15,
        write_timeout=15,
    )


def _connect_sqlite():
    conn = sqlite3.connect(config.SQLITE_PATH, timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA busy_timeout = 5000;")
    return conn


def get_db():
    if "db_conn" not in g:
        if is_tidb():
            g.db_conn = _connect_tidb()
            g.db_engine = "tidb"
        else:
            g.db_conn = _connect_sqlite()
            g.db_engine = "sqlite"
    return g.db_conn


def close_db(e=None):
    conn = g.pop("db_conn", None)
    g.pop("db_engine", None)
    if conn is not None:
        try:
            conn.close()
        except Exception:
            pass


def _adapt_sql(sql: str, engine: str) -> str:
    return sql.replace("?", "%s") if engine == "tidb" else sql


def _is_insert(sql: str) -> bool:
    return sql.lstrip().upper().startswith("INSERT")


def query_all(sql: str, params: tuple | list = ()) -> list[dict[str, Any]]:
    conn = get_db()
    engine = g.get("db_engine", "sqlite")
    adapted = _adapt_sql(sql, engine)
    if engine == "tidb":
        with conn.cursor() as cur:
            cur.execute(adapted, tuple(params))
            return list(cur.fetchall())
    cur = conn.execute(adapted, tuple(params))
    return [dict(row) for row in cur.fetchall()]


def query_one(sql: str, params: tuple | list = ()) -> dict[str, Any] | None:
    rows = query_all(sql, params)
    return rows[0] if rows else None


def execute(sql: str, params: tuple | list = (), commit: bool = False) -> int:
    """
    รัน INSERT/UPDATE/DELETE/DDL
    - ถ้าเป็น INSERT คืนค่า lastrowid
    - คำสั่งอื่นคืนค่า rowcount (ป้องกันบั๊ก SQLite คืน lastrowid ค้างจากคำสั่งก่อนหน้า)
    """
    conn = get_db()
    engine = g.get("db_engine", "sqlite")
    adapted = _adapt_sql(sql, engine)
    if engine == "tidb":
        with conn.cursor() as cur:
            cur.execute(adapted, tuple(params))
            result = cur.lastrowid if _is_insert(sql) else cur.rowcount
        if commit:
            conn.commit()
        return int(result or 0)
    cur = conn.execute(adapted, tuple(params))
    if commit:
        conn.commit()
    return int((cur.lastrowid if _is_insert(sql) else cur.rowcount) or 0)


def execute_rowcount(sql: str, params: tuple | list = (), commit: bool = False) -> int:
    """คืนค่าจำนวนแถวที่ได้รับผลกระทบ (ใช้ตรวจสอบ atomic update เช่น ตัดสต็อก/แต้ม)"""
    conn = get_db()
    engine = g.get("db_engine", "sqlite")
    adapted = _adapt_sql(sql, engine)
    if engine == "tidb":
        with conn.cursor() as cur:
            cur.execute(adapted, tuple(params))
            affected = cur.rowcount
        if commit:
            conn.commit()
        return int(affected or 0)
    cur = conn.execute(adapted, tuple(params))
    if commit:
        conn.commit()
    return int(cur.rowcount or 0)


def table_columns(table_name: str) -> set[str]:
    """ตรวจสอบรายชื่อคอลัมน์ในตาราง (ใช้ทำ safe migration)"""
    engine = g.get("db_engine", get_db_engine())
    if engine == "tidb":
        rows = query_all(f"SHOW COLUMNS FROM `{table_name}`")
        return {r["Field"] for r in rows}
    rows = query_all(f"PRAGMA table_info(`{table_name}`)")
    return {r["name"] for r in rows}


def is_duplicate_error(exc: Exception) -> bool:
    if isinstance(exc, sqlite3.IntegrityError) and "UNIQUE" in str(exc).upper():
        return True
    if pymysql and isinstance(exc, pymysql.err.IntegrityError) and exc.args and exc.args[0] == 1062:
        return True
    return False


def is_fk_error(exc: Exception) -> bool:
    if isinstance(exc, sqlite3.IntegrityError) and "FOREIGN KEY" in str(exc).upper():
        return True
    if pymysql and isinstance(exc, pymysql.err.IntegrityError) and exc.args and exc.args[0] in (1451, 1452):
        return True
    return False


def commit():
    get_db().commit()


def rollback():
    conn = g.get("db_conn")
    if conn is not None:
        try:
            conn.rollback()
        except Exception:
            pass
