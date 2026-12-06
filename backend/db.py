# -*- coding: utf-8 -*-
from __future__ import annotations
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

DATA = Path(os.environ.get("CHEESECAVE_DATA") or "/data")
DB_PATH = DATA / "cheesecave.sqlite3"

SCHEMA = """
CREATE TABLE IF NOT EXISTS milk_tank(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  tank_no TEXT NOT NULL,
  farm TEXT NOT NULL,
  liters REAL NOT NULL,
  status TEXT NOT NULL,
  note TEXT,
  actor TEXT,
  created_at TEXT,
  updated_at TEXT
);
CREATE TABLE IF NOT EXISTS curd_cut(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  curd_no TEXT NOT NULL,
  tank_no TEXT NOT NULL,
  cut_min REAL NOT NULL,
  status TEXT NOT NULL,
  note TEXT,
  actor TEXT,
  created_at TEXT,
  updated_at TEXT
);
CREATE TABLE IF NOT EXISTS press_form(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  press_no TEXT NOT NULL,
  curd_no TEXT NOT NULL,
  press_bar REAL NOT NULL,
  status TEXT NOT NULL,
  note TEXT,
  actor TEXT,
  created_at TEXT,
  updated_at TEXT
);
CREATE TABLE IF NOT EXISTS brine_bath(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  brine_no TEXT NOT NULL,
  press_no TEXT NOT NULL,
  salt_pct REAL NOT NULL,
  status TEXT NOT NULL,
  note TEXT,
  actor TEXT,
  created_at TEXT,
  updated_at TEXT
);
CREATE TABLE IF NOT EXISTS cave_rack(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  rack_no TEXT NOT NULL,
  brine_no TEXT NOT NULL,
  shelf TEXT NOT NULL,
  status TEXT NOT NULL,
  note TEXT,
  actor TEXT,
  created_at TEXT,
  updated_at TEXT
);
CREATE TABLE IF NOT EXISTS flip_patrol(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  flip_no TEXT NOT NULL,
  rack_no TEXT NOT NULL,
  flip_n REAL NOT NULL,
  status TEXT NOT NULL,
  note TEXT,
  actor TEXT,
  created_at TEXT,
  updated_at TEXT
);
CREATE TABLE IF NOT EXISTS ripen_judge(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ripen_no TEXT NOT NULL,
  rack_no TEXT NOT NULL,
  days REAL NOT NULL,
  status TEXT NOT NULL,
  note TEXT,
  actor TEXT,
  created_at TEXT,
  updated_at TEXT
);
CREATE TABLE IF NOT EXISTS crate_seal(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  crate_no TEXT NOT NULL,
  ripen_no TEXT NOT NULL,
  box_code TEXT NOT NULL,
  status TEXT NOT NULL,
  note TEXT,
  actor TEXT,
  created_at TEXT,
  updated_at TEXT
);
CREATE TABLE IF NOT EXISTS users(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  username TEXT UNIQUE NOT NULL,
  password TEXT NOT NULL,
  role TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS audit_log(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  table_name TEXT, row_id INTEGER, action TEXT, detail TEXT, actor TEXT, created_at TEXT
);
-- ===== 温区改绑双写域（cheesecave-09）=====
-- 温区目录
CREATE TABLE IF NOT EXISTS cave_zone(
  zone_code TEXT PRIMARY KEY,
  zone_name TEXT NOT NULL,
  temp_c REAL NOT NULL,
  status TEXT NOT NULL DEFAULT '启用',
  note TEXT,
  actor TEXT,
  created_at TEXT,
  updated_at TEXT
);
-- 架↔温区绑定主表：同一架同一时刻只允许一条 formal active（部分唯一索引兜底双挂）
CREATE TABLE IF NOT EXISTS rack_zone_binding(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  binding_no TEXT NOT NULL UNIQUE,
  rack_no TEXT NOT NULL,
  zone_code TEXT NOT NULL,
  bind_kind TEXT NOT NULL DEFAULT 'formal',
  status TEXT NOT NULL DEFAULT 'active',
  valid_from TEXT,
  valid_to TEXT,
  source_ref TEXT,
  actor TEXT,
  note TEXT,
  created_at TEXT,
  updated_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_rzb_rack_status ON rack_zone_binding(rack_no, status);
CREATE UNIQUE INDEX IF NOT EXISTS uq_rzb_one_active_formal
  ON rack_zone_binding(rack_no) WHERE status='active' AND bind_kind='formal';
-- 正式改温账册（改温计数唯一来源；半写/拒写不得落 formal）
CREATE TABLE IF NOT EXISTS zone_change(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  change_no TEXT NOT NULL UNIQUE,
  rack_no TEXT NOT NULL,
  old_zone_code TEXT,
  new_zone_code TEXT NOT NULL,
  path TEXT NOT NULL,
  state TEXT NOT NULL,
  voucher_no TEXT,
  binding_no TEXT,
  unbind_audit_id INTEGER,
  reject_code TEXT,
  actor TEXT,
  note TEXT,
  created_at TEXT,
  updated_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_zc_rack_state ON zone_change(rack_no, state);
-- 乙路径独立凭证：改温意图物化，待升正 / 已升正 / 已拒绝
CREATE TABLE IF NOT EXISTS zone_change_voucher(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  voucher_no TEXT NOT NULL UNIQUE,
  rack_no TEXT NOT NULL,
  old_zone_code TEXT,
  new_zone_code TEXT NOT NULL,
  status TEXT NOT NULL,
  intent_detail TEXT,
  actor TEXT,
  note TEXT,
  created_at TEXT,
  updated_at TEXT,
  promoted_at TEXT,
  promotion_change_no TEXT
);
CREATE INDEX IF NOT EXISTS idx_zcv_status ON zone_change_voucher(status);
-- 缺解绑/双挂/争用拒因账（详情与队列同码来源）
CREATE TABLE IF NOT EXISTS zone_reject(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  rack_no TEXT,
  code TEXT NOT NULL,
  path TEXT,
  message TEXT,
  payload TEXT,
  actor TEXT,
  created_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_zr_rack ON zone_reject(rack_no, id);
"""


def now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def connect() -> sqlite3.Connection:
    DATA.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=8.0)
    conn.row_factory = sqlite3.Row
    # 并发双改温时写锁等待，配合 BEGIN IMMEDIATE 串行化
    conn.execute("PRAGMA busy_timeout=8000")
    return conn


def ensure_db() -> None:
    with connect() as conn:
        conn.executescript(SCHEMA)
        conn.commit()


def audit(table: str, row_id: int, action: str, detail: str, actor: str) -> None:
    with connect() as conn:
        conn.execute(
            "INSERT INTO audit_log(table_name, row_id, action, detail, actor, created_at) VALUES (?,?,?,?,?,?)",
            (table, row_id, action, detail, actor, now_iso()),
        )
        conn.commit()
