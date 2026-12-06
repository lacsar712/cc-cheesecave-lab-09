# -*- coding: utf-8 -*-
"""pytest 引导：把 backend/ 放到 sys.path，使测试可直接 `import db` / `import services.*`。"""
from __future__ import annotations

import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))
