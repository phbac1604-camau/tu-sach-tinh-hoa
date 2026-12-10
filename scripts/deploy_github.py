#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Module 5: Tự động kiểm tra bảo mật, khởi tạo/cập nhật kho GitHub Public và kích hoạt GitHub Pages.
- Chốt chặn bảo mật bắt buộc: kiểm tra .gitignore, .nojekyll và danh sách file staged để đảm bảo
  tuyệt đối không đẩy .env, credentials.json, token.json, .venv/, backup/ lên GitHub Public.
- Tự động tạo kho lưu trữ Public mới (tu-sach-tinh-hoa hoặc thêm hậu tố nếu đã tồn tại) lần đầu,
  và tự động commit & push cập nhật trong các lần chạy tiếp theo.
- Bật GitHub Pages (nhánh main, thư mục / root) qua GitHub API và chờ xác nhận HTTP 200 OK.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import requests

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

BASE_DIR = Path(__file__).resolve().parent.parent
CONFIG_PATH = BASE_DIR / "config.json"
BACKUP_DIR = BASE_DIR / "backup"
GITIGNORE_PATH = BASE_DIR / ".gitignore"
NOJEKYLL_PATH = BASE_DIR / ".nojekyll"

REQUIRED_IGNORE_ENTRIES = [
    ".venv/",
    ".env",
    "credentials.json",
    "token.json",
    "backup/",
    "temp_pdfs/",
    "models/",
    "pdfs/",
    "*.pdf",
]

FORBIDDEN_STAGE_PATTERNS = [
    r"(^|/)\.env($|\.)",
    r"(^|/).*credentials.*\.json$",
    r"(^|/)client_secret.*\.json$",
    r"(^|/)token\.(json|pickle)$",
    r"^\.venv/",
    r"^backup/",
    r"^temp_pdfs/",
    r"^models/",
    r"^pdfs/",
    r"\.pdf$",
    r"\.onnx$",
]


def run_cmd(
    cmd: List[str],
    check: bool = True,
    capture: bool = True,
) -> subprocess.CompletedProcess:
    return subprocess.run(
        cmd,
        cwd=str(BASE_DIR),
        check=check,
        text=True,
        encoding="utf-8",
        errors="replace",
        capture_output=capture,
    )


def backup_file_if_exists(path: Path) -> None:
    if path.exists():
        BACKUP_DIR.mkdir(parents=True, exist_ok=True)
        ts = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
        dest = BACKUP_DIR / f"{path.name}.{ts}.bak"
        shutil.copy2(path, dest)


def verify_gitignore_and_nojekyll() -> None:
    if not NOJEKYLL_PATH.exists():
        NOJEKYLL_PATH.write_text("", encoding="utf-8")
        print("[OK] Đã tạo file .nojekyll")

    existing_lines: List[str] = []
    if GITIGNORE_PATH.exists():
        existing_lines = [line.strip() for line in GITIGNORE_PATH.read_text(encoding="utf-8").splitlines()]

    # Rào chắn an toàn dung lượng GitHub Pages: nếu audio_chapters/ > 400 MB thì giữ phát cục bộ/dự phòng
    audio_ch_dir = BASE_DIR / "audio_chapters"
    required = list(REQUIRED_IGNORE_ENTRIES)
    if audio_ch_dir.exists():
        total_bytes = sum(p.stat().st_size for p in audio_ch_dir.rglob("*") if p.is_file())
        total_mb = total_bytes / (1024 * 1024)
        if total_mb > 400.0:
            print(f"[WARN] audio_chapters/ đạt {total_mb:.1f} MB (> 400 MB) -> Tự động bỏ qua khỏi GitHub để tránh vượt giới hạn Pages (vẫn chạy cục bộ + Web Speech fallback).", flush=True)
            if "audio_chapters/" not in required:
                required.append("audio_chapters/")

    missing = [entry for entry in required if entry not in existing_lines]
    if missing:
        backup_file_if_exists(GITIGNORE_PATH)
        updated = existing_lines + missing
        GITIGNORE_PATH.write_text("\n".join(updated).strip() + "\n", encoding="utf-8")
        print(f"[OK] Đã bổ sung các mục bảo mật vào .gitignore: {missing}")
    else:
        print("[OK] Kiểm tra .gitignore và .nojekyll đạt chuẩn an toàn.")


def assert_no_sensitive_files_staged() -> List[str]:
    res = run_cmd(["git", "diff", "--cached", "--name-status"])
    staged_files: List[str] = []
    violations: List[str] = []

    for line in res.stdout.splitlines():
        line = line.strip()
        if not line:
            continue
        parts = line.split("\t")
        status_code = parts[0].strip()
        fpath = parts[-1].strip()
        staged_files.append(fpath)

        # Cho phép xóa (D) khỏi Git index đối với các tệp vừa được đưa vào .gitignore
        if status_code.startswith("D"):
            continue

        norm = fpath.replace("\\", "/")
        for pat in FORBIDDEN_STAGE_PATTERNS:
            if re.search(pat, norm, flags=re.IGNORECASE):
                violations.append(norm)
                break

    if violations:
        run_cmd(["git", "reset"], check=False)
        raise RuntimeError(
            f"[BẢO MẬT] Phát hiện file nhạy cảm/nặng trong danh sách chuẩn bị commit: {violations}. "
            "Đã tự động hủy git stage để bảo vệ dữ liệu!"
        )
    return staged_files


def get_github_username() -> str:
    res = run_cmd(["gh", "api", "user", "--jq", ".login"], check=False)
    if res.returncode == 0 and res.stdout.strip():
        return res.stdout.strip()

    print("[WARN] GitHub CLI chưa sẵn sàng phiên đăng nhập. Đang kích hoạt gh auth login --web ...")
    run_cmd(["gh", "auth", "login", "--hostname", "github.com", "--git-protocol", "https", "--web"], capture=False)
    res2 = run_cmd(["gh", "api", "user", "--jq", ".login"])
    return res2.stdout.strip()


def ensure_git_initialized(gh_user: str) -> None:
    git_dir = BASE_DIR / ".git"
    if not git_dir.exists():
        run_cmd(["git", "init", "-b", "main"])
        print("[OK] Đã khởi tạo Git repository (nhánh main).")
    else:
        branch_res = run_cmd(["git", "branch", "--show-current"], check=False)
        curr = branch_res.stdout.strip()
        if curr and curr != "main":
            run_cmd(["git", "branch", "-M", "main"])

    run_cmd(["git", "config", "core.quotepath", "false"])

    name_res = run_cmd(["git", "config", "user.name"], check=False)
    if not name_res.stdout.strip():
        run_cmd(["git", "config", "user.name", gh_user])

    email_res = run_cmd(["git", "config", "user.email"], check=False)
    if not email_res.stdout.strip():
        run_cmd(["git", "config", "user.email", f"{gh_user}@users.noreply.github.com"])


def repo_exists_on_github(owner: str, repo: str) -> bool:
    res = run_cmd(["gh", "api", f"repos/{owner}/{repo}"], check=False)
    return res.returncode == 0


def choose_clean_repo_name(owner: str, base_name: str) -> str:
    if not repo_exists_on_github(owner, base_name):
        return base_name

    date_tag = dt.datetime.now().strftime("%Y%m%d")
    dated_candidate = f"{base_name}-{date_tag}"
    if not repo_exists_on_github(owner, dated_candidate):
        return dated_candidate

    for idx in range(2, 50):
        numbered = f"{dated_candidate}-{idx}"
        if not repo_exists_on_github(owner, numbered):
            return numbered

    return f"{base_name}-{int(time.time())}"


def get_existing_origin_repo(owner: str) -> Optional[Tuple[str, str]]:
    res = run_cmd(["git", "remote", "get-url", "origin"], check=False)
    if res.returncode != 0 or not res.stdout.strip():
        return None
    url = res.stdout.strip()
    m = re.search(r"github\.com[:/]([^/]+)/([^/.]+)(?:\.git)?$", url)
    if m:
        return m.group(1), m.group(2)
    return None


def enable_github_pages(owner: str, repo: str) -> str:
    check_res = run_cmd(["gh", "api", f"repos/{owner}/{repo}/pages"], check=False)
    if check_res.returncode == 0:
        try:
            info = json.loads(check_res.stdout)
            html_url = info.get("html_url") or f"https://{owner}.github.io/{repo}/"
            print(f"[INFO] GitHub Pages đã được bật sẵn tại: {html_url}")
            return html_url
        except Exception:
            pass

    print(f"[INFO] Đang kích hoạt GitHub Pages cho {owner}/{repo} (branch: main, path: /)...")
    for attempt in range(1, 4):
        post_res = run_cmd(
            [
                "gh",
                "api",
                "-X",
                "POST",
                f"repos/{owner}/{repo}/pages",
                "-f",
                "build_type=legacy",
                "-f",
                "source[branch]=main",
                "-f",
                "source[path]=/",
            ],
            check=False,
        )
        if post_res.returncode == 0 or "already exists" in (post_res.stderr or "").lower():
            break
        print(f"  [RETRY {attempt}/3] Chờ kích hoạt Pages ({post_res.stderr.strip()})...")
        time.sleep(3 * attempt)

    info_res = run_cmd(["gh", "api", f"repos/{owner}/{repo}/pages"], check=False)
    if info_res.returncode == 0:
        try:
            data = json.loads(info_res.stdout)
            if data.get("html_url"):
                return data["html_url"]
        except Exception:
            pass
    return f"https://{owner}.github.io/{repo}/"


def wait_for_pages_live(pages_url: str, timeout_sec: int = 180) -> bool:
    print(f"[INFO] Đang chờ GitHub Pages triển khai trực tuyến tại: {pages_url}")
    deadline = time.time() + timeout_sec
    attempt = 0
    while time.time() < deadline:
        attempt += 1
        try:
            resp = requests.get(
                pages_url,
                timeout=10,
                headers={"Cache-Control": "no-cache", "Pragma": "no-cache"},
            )
            if resp.status_code == 200 and "Tủ Sách Tinh Hoa" in resp.text:
                print(f"[OK] GitHub Pages đã hoạt động hoàn hảo (HTTP 200 OK sau lần kiểm tra #{attempt})!")
                return True
            print(f"  [WAIT #{attempt}] Trạng thái hiện tại: HTTP {resp.status_code} (đang build CDN)...")
        except Exception as exc:
            print(f"  [WAIT #{attempt}] Đang chờ kết nối ({exc})...")
        time.sleep(6)

    print("[WARN] Hết thời gian chờ kiểm tra tức thời; GitHub Pages có thể cần thêm 1-2 phút để đồng bộ CDN.")
    return False


def deploy_to_github(commit_message: Optional[str] = None, wait_live: bool = True) -> Dict[str, str]:
    cfg: Dict[str, Any] = {}
    if CONFIG_PATH.exists():
        cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))

    verify_gitignore_and_nojekyll()
    gh_user = get_github_username()
    print(f"[INFO] Tài khoản GitHub đang đăng nhập: {gh_user}")

    ensure_git_initialized(gh_user)

    # Git add và kiểm tra an toàn bắt buộc trước khi commit
    run_cmd(["git", "add", "-A"])
    staged = assert_no_sensitive_files_staged()

    if staged:
        msg = commit_message or f"Cập nhật Tủ Sách Tinh Hoa - Phạm Hoàng ({dt.datetime.now().strftime('%Y-%m-%d %H:%M')})"
        run_cmd(["git", "commit", "-m", msg])
        print(f"[OK] Đã tạo commit UTF-8 ({len(staged)} tệp thay đổi).")
    else:
        print("[INFO] Không có thay đổi tệp mới cần commit.")

    origin_info = get_existing_origin_repo(gh_user)
    base_repo_name = cfg.get("github_repo_name", "tu-sach-tinh-hoa")

    if origin_info and repo_exists_on_github(origin_info[0], origin_info[1]):
        owner, repo_name = origin_info
        print(f"[INFO] Đang đẩy bản cập nhật lên kho hiện có: {owner}/{repo_name} ...")
        run_cmd(["git", "push", "-u", "origin", "main"])
    else:
        if origin_info:
            run_cmd(["git", "remote", "remove", "origin"], check=False)
        owner = gh_user
        repo_name = choose_clean_repo_name(owner, base_repo_name)
        print(f"[INFO] Đang khởi tạo kho GitHub Public mới: {owner}/{repo_name} ...")
        last_err = ""
        for attempt in range(1, 4):
            create_res = run_cmd(
                [
                    "gh",
                    "repo",
                    "create",
                    repo_name,
                    "--public",
                    "--description",
                    "Tủ Sách Tinh Hoa - Phạm Hoàng | Thẻ tri thức 5 phút & Audio tóm tắt sách tiếng Việt",
                    "--source=.",
                    "--remote=origin",
                    "--push",
                ],
                check=False,
            )
            if create_res.returncode == 0:
                break
            last_err = create_res.stderr
            print(f"  [RETRY {attempt}/3] Lỗi tạo/push repo: {last_err.strip()}")
            time.sleep(3)
        else:
            raise RuntimeError(f"Không thể khởi tạo kho GitHub sau 3 lần thử: {last_err}")

    repo_url = f"https://github.com/{owner}/{repo_name}"
    pages_url = enable_github_pages(owner, repo_name)

    if cfg.get("github_repo_name") != repo_name or cfg.get("github_pages_url") != pages_url:
        backup_file_if_exists(CONFIG_PATH)
        cfg["github_repo_name"] = repo_name
        cfg["github_repo_url"] = repo_url
        cfg["github_pages_url"] = pages_url
        CONFIG_PATH.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    if wait_live:
        wait_for_pages_live(pages_url)

    print("====================================================")
    print(f"KHO GITHUB PUBLIC : {repo_url}")
    print(f"TRANG GITHUB PAGES: {pages_url}")
    print("====================================================")
    return {"owner": owner, "repo": repo_name, "repo_url": repo_url, "pages_url": pages_url}


def main() -> None:
    parser = argparse.ArgumentParser(description="Xuất bản Tủ Sách Tinh Hoa lên GitHub Pages")
    parser.add_argument("--message", "-m", default=None, help="Nội dung git commit tùy chọn")
    parser.add_argument("--no-wait", action="store_true", help="Không chờ kiểm tra vòng lặp HTTP 200")
    args = parser.parse_args()
    deploy_to_github(commit_message=args.message, wait_live=not args.no_wait)


if __name__ == "__main__":
    main()
