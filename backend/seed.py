# -*- coding: utf-8 -*-
from __future__ import annotations
from db import connect, ensure_db, now_iso
from auth import ensure_users


def seed_data() -> None:
    ensure_users()
    ensure_db()
    with connect() as conn:
        # 任取第一业务表判断是否已有种子
        first = 'milk_tank'
        n = conn.execute(f"SELECT COUNT(*) AS c FROM {first}").fetchone()["c"]
        if n:
            return
        conn.execute("INSERT INTO milk_tank(tank_no, farm, liters, status, note, actor, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)", ['TANK-01', 'FARM-01', 11.0, '草稿', 'seed-milks', 'seeder', now_iso(), now_iso()])
        conn.execute("INSERT INTO curd_cut(curd_no, tank_no, cut_min, status, note, actor, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)", ['CURD-02', 'TANK-02', 12.0, '试凝', 'seed-curds', 'seeder', now_iso(), now_iso()])
        conn.execute("INSERT INTO press_form(press_no, curd_no, press_bar, status, note, actor, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)", ['PRES-03', 'CURD-03', 13.0, '待压', 'seed-presses', 'seeder', now_iso(), now_iso()])
        conn.execute("INSERT INTO brine_bath(brine_no, press_no, salt_pct, status, note, actor, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)", ['BRIN-04', 'PRES-04', 14.0, '未满', 'seed-brines', 'seeder', now_iso(), now_iso()])
        conn.execute("INSERT INTO cave_rack(rack_no, brine_no, shelf, status, note, actor, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)", ['RACK-05', 'BRIN-05', 'SHEL-05', '待上架', 'seed-racks', 'seeder', now_iso(), now_iso()])
        conn.execute("INSERT INTO flip_patrol(flip_no, rack_no, flip_n, status, note, actor, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)", ['FLIP-06', 'RACK-06', 16.0, '未齐', 'seed-flips', 'seeder', now_iso(), now_iso()])
        conn.execute("INSERT INTO ripen_judge(ripen_no, rack_no, days, status, note, actor, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)", ['RIPE-07', 'RACK-07', 17.0, '未判', 'seed-ripenings', 'seeder', now_iso(), now_iso()])
        conn.execute("INSERT INTO crate_seal(crate_no, ripen_no, box_code, status, note, actor, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)", ['CRAT-08', 'RIPE-08', 'BOX_-08', '草稿', 'seed-crates', 'seeder', now_iso(), now_iso()])
        conn.commit()
