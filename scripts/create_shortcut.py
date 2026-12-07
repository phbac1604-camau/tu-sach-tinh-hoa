#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tạo Shortcut ngoài màn hình Desktop tên 'Tủ Sách Tinh Hoa' trỏ trực tiếp tới D:\\Projects\\TuSach_TinhHoa\\index.html."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

BASE_DIR = Path(__file__).resolve().parent.parent
TARGET_HTML = BASE_DIR / "index.html"


def create_desktop_shortcut() -> Path:
    ps_desk = subprocess.check_output(
        ["powershell", "-NoProfile", "-Command", "[Environment]::GetFolderPath('Desktop')"],
        text=True,
        encoding="utf-8",
        errors="replace",
    ).strip()

    candidates = []
    if ps_desk:
        candidates.append(Path(ps_desk))
    candidates.append(Path.home() / "OneDrive" / "Desktop")
    candidates.append(Path.home() / "Desktop")

    created_paths = []
    seen = set()
    for desk in candidates:
        if not desk.exists():
            continue
        norm = str(desk.resolve()).lower()
        if norm in seen:
            continue
        seen.add(norm)

        tmp_lnk = desk / "TuSachTinhHoa_tmp.lnk"
        final_lnk = desk / "Tủ Sách Tinh Hoa.lnk"

        ps_cmd = (
            f"$wsh = New-Object -ComObject WScript.Shell; "
            f"$sc = $wsh.CreateShortcut('{tmp_lnk}'); "
            f"$sc.TargetPath = '{TARGET_HTML}'; "
            f"$sc.WorkingDirectory = '{BASE_DIR}'; "
            f"$sc.IconLocation = 'shell32.dll,14'; "
            f"$sc.Save()"
        )
        subprocess.run(["powershell", "-NoProfile", "-Command", ps_cmd], check=True)
        if final_lnk.exists():
            final_lnk.unlink()
        tmp_lnk.replace(final_lnk)
        created_paths.append(final_lnk)
        print(f"[OK] Đã tạo Shortcut Desktop: {final_lnk}")

    if not created_paths:
        raise RuntimeError("Không tìm thấy thư mục Desktop trên hệ thống.")
    return created_paths[0]


if __name__ == "__main__":
    create_desktop_shortcut()
