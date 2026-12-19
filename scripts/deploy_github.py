#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Module 5: Kiểm tra bảo mật, đồng bộ kho Audio lớn (>450 MB) lên Google Drive & Xuất bản GitHub Pages.
- Rào chắn bảo mật bắt buộc: kiểm tra .gitignore, .nojekyll và git staged files để tuyệt đối
  không đẩy .env, VBEE_TOKEN, GEMINI_API_KEY, credentials.json, token.json, .venv/, backup/, temp_pdfs/.
- Quản lý dung lượng audio_chapters/:
  + <= 450 MB: đẩy kèm MP3 lên GitHub Pages bình thường.
  + > 450 MB: tự động đồng bộ các file MP3 lên Google Drive (qua ổ G: hoặc Drive API nếu sẵn sàng),
    lưu link stream trực tiếp audio_cloud_url vào data/audio_cloud_map.json -> build_web.py -> books_data.js
    và đưa audio_chapters/ vào .gitignore để không làm phình dung lượng kho GitHub.
- Khởi tạo/đẩy lên nhánh main kho GitHub Public, kích hoạt GitHub Pages và kiểm tra HTTP 200 OK.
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

SCRIPT_DIR = Path(__file__).resolve().parent
BASE_DIR = SCRIPT_DIR.parent
CONFIG_PATH = BASE_DIR / "config.json"
BACKUP_DIR = BASE_DIR / "backup"
GITIGNORE_PATH = BASE_DIR / ".gitignore"
NOJEKYLL_PATH = BASE_DIR / ".nojekyll"
AUDIO_CHAPTERS_DIR = BASE_DIR / "audio_chapters"
AUDIO_PARTS_DIR = BASE_DIR / "audio_parts"
SYNC_PARTS_JSON_DIR = BASE_DIR / "data" / "sync_parts"
SYNC_PARTS_JS_DIR = BASE_DIR / "sync_parts"
AUDIO_CLOUD_MAP_PATH = BASE_DIR / "data" / "audio_cloud_map.json"
STUDIO_CLOUD_MAP_PATH = BASE_DIR / "data" / "studio_audio_cloud_map.json"
AUDIO_SIZE_LIMIT_MB = 750.0
STUDIO_CDN_RELEASE_TAG = "studio-audiobooks-cdn"
DRIVE_AUDIO_FOLDER_NAME = "TuSach_TinhHoa_Audio_Vbee"

REQUIRED_IGNORE_ENTRIES = [
    ".venv/",
    ".env",
    ".env.*",
    "*api_key*",
    "*secret*",
    "credentials.json",
    "*credentials*.json",
    "client_secret*.json",
    "token.json",
    "*token*.json",
    "backup/",
    "temp_pdfs/",
    "work_audio/",
    "data/studio_worker.lock",
    "data/studio_worker.log",
    "models/",
    "pdfs/",
    "vendor/tessdata/",
    "frontend/dist/",
    "*.db",
    "*.db-*",
    "*.sqlite*",
    "*.pdf",
    "*.onnx",
]

FORBIDDEN_STAGE_PATTERNS = [
    r"(^|/)\.env($|\.)",
    r"(^|/).*credentials.*\.json$",
    r"(^|/)client_secret.*\.json$",
    r"(^|/)token\.(json|pickle)$",
    r"^\.venv/",
    r"^backup/",
    r"^temp_pdfs/",
    r"^work_audio/",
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


def get_audio_chapters_size_mb() -> float:
    if not AUDIO_CHAPTERS_DIR.exists():
        return 0.0
    total_bytes = sum(p.stat().st_size for p in AUDIO_CHAPTERS_DIR.rglob("*.mp3") if p.is_file())
    return round(total_bytes / (1024 * 1024), 2)


def get_audio_parts_size_mb() -> float:
    if not AUDIO_PARTS_DIR.exists():
        return 0.0
    total_bytes = sum(p.stat().st_size for p in AUDIO_PARTS_DIR.rglob("*.mp3") if p.is_file())
    return round(total_bytes / (1024 * 1024), 2)


def get_studio_github_pages_max_mb() -> float:
    if CONFIG_PATH.exists():
        try:
            cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8-sig"))
            val = float((cfg.get("studio_audiobook") or {}).get("github_pages_max_mb") or 500.0)
            if val > 0:
                return val
        except Exception:
            pass
    return 500.0


def _load_studio_cloud_map() -> Dict[str, str]:
    if STUDIO_CLOUD_MAP_PATH.exists():
        try:
            data = json.loads(STUDIO_CLOUD_MAP_PATH.read_text(encoding="utf-8-sig"))
            if isinstance(data, dict):
                return {str(k): str(v) for k, v in data.items()}
        except Exception:
            pass
    return {}


def _save_studio_cloud_map(cloud_map: Dict[str, str]) -> None:
    STUDIO_CLOUD_MAP_PATH.parent.mkdir(parents=True, exist_ok=True)
    STUDIO_CLOUD_MAP_PATH.write_text(
        json.dumps(cloud_map, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def _patch_sync_parts_with_cloud_urls(cloud_map: Dict[str, str]) -> None:
    """Đồng bộ `audio_cloud_url` từ GitHub Releases CDN vào `data/sync_parts/*.json` và `sync_parts/*.js`."""
    if not SYNC_PARTS_JSON_DIR.exists():
        return
    SYNC_PARTS_JS_DIR.mkdir(parents=True, exist_ok=True)
    for jpath in sorted(SYNC_PARTS_JSON_DIR.glob("*.json")):
        try:
            doc = json.loads(jpath.read_text(encoding="utf-8-sig"))
        except Exception:
            continue
        bid = str(doc.get("book_id") or jpath.stem)
        changed = False
        for part in doc.get("parts") or []:
            pid = str(part.get("part_id") or "")
            voices = part.get("voices") or {}
            for v_key, v_data in voices.items():
                if not isinstance(v_data, dict):
                    continue
                rel_key = f"audio_parts/{bid}/{v_key}/{pid}.mp3"
                cdn_url = cloud_map.get(rel_key) or cloud_map.get(f"./{rel_key}") or ""
                if cdn_url and v_data.get("audio_cloud_url") != cdn_url:
                    v_data["audio_cloud_url"] = cdn_url
                    changed = True
        if changed:
            jpath.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            compact = json.dumps(doc, ensure_ascii=False, separators=(",", ":"))
            js_path = SYNC_PARTS_JS_DIR / f"{bid}.js"
            js_body = (
                "window.TUSACH_SYNC_PARTS = window.TUSACH_SYNC_PARTS || {};\n"
                f"window.TUSACH_SYNC_PARTS[{json.dumps(bid)}] = {compact};\n"
            )
            js_path.write_text(js_body, encoding="utf-8")


def _ensure_release_tag(owner: str, repo: str, tag: str, shard_idx: int) -> int:
    """Đảm bảo Release shard tồn tại và trả về số lượng asset hiện có trên Release đó."""
    chk = run_cmd(
        ["gh", "release", "view", tag, "--repo", f"{owner}/{repo}", "--json", "assets", "--jq", ".assets | length"],
        check=False,
    )
    if chk.returncode == 0 and chk.stdout.strip().isdigit():
        return int(chk.stdout.strip())
    title_suffix = f" (Shard {shard_idx})" if shard_idx > 1 else ""
    run_cmd(
        [
            "gh",
            "release",
            "create",
            tag,
            "--repo",
            f"{owner}/{repo}",
            "--title",
            f"Kho Audio Studio Sách Nói Karaoke (2 Giọng){title_suffix}",
            "--notes",
            "CDN lưu trữ MP3 Sách Nói Karaoke Sync 2 giọng (Hoài My & Nam Minh) cho Tủ Sách Tinh Hoa.",
        ],
        check=False,
    )
    return 0


def sync_studio_audio_to_github_releases() -> Dict[str, str]:
    """
    Tự động tải các file MP3 trong `audio_parts/` lên GitHub Release CDN (`studio-audiobooks-cdn`,
    tự động chia shard `-2`, `-3`... tối đa 850 assets/release) qua `gh` CLI theo lô 25 file/lần
    khi tổng dung lượng `audio_parts/` vượt `github_pages_max_mb` (500 MB).
    """
    cloud_map = _load_studio_cloud_map()
    if not AUDIO_PARTS_DIR.exists():
        return cloud_map
    mp3_files = sorted(p for p in AUDIO_PARTS_DIR.rglob("*.mp3") if p.is_file() and not p.name.startswith("._"))
    if not mp3_files:
        return cloud_map

    gh_user = get_github_username()
    origin_info = get_existing_origin_repo(gh_user)
    if not origin_info:
        return cloud_map
    owner, repo = origin_info

    pending_items: List[Tuple[Path, str, str]] = []
    for mp3 in mp3_files:
        rel_key = mp3.relative_to(BASE_DIR).as_posix()
        if cloud_map.get(rel_key):
            continue
        parts = mp3.relative_to(AUDIO_PARTS_DIR).parts
        if len(parts) < 3:
            continue
        book_id, voice_key, fname = parts[0], parts[1], parts[2]
        safe_asset = re.sub(r"[^A-Za-z0-9._-]", "_", f"st__{book_id}__{voice_key}__{fname}")
        pending_items.append((mp3, rel_key, safe_asset))

    if not pending_items:
        _patch_sync_parts_with_cloud_urls(cloud_map)
        return cloud_map

    MAX_ASSETS_PER_RELEASE = 850
    BATCH_SIZE = 25
    shard_idx = 1
    current_tag = STUDIO_CDN_RELEASE_TAG
    current_count = _ensure_release_tag(owner, repo, current_tag, shard_idx)
    while current_count >= MAX_ASSETS_PER_RELEASE:
        shard_idx += 1
        current_tag = f"{STUDIO_CDN_RELEASE_TAG}-{shard_idx}"
        current_count = _ensure_release_tag(owner, repo, current_tag, shard_idx)

    stage_dir = BASE_DIR / "work_audio" / "_cdn_stage"
    stage_dir.mkdir(parents=True, exist_ok=True)
    uploaded = 0
    try:
        idx = 0
        while idx < len(pending_items):
            room = max(1, MAX_ASSETS_PER_RELEASE - current_count)
            take = min(BATCH_SIZE, room, len(pending_items) - idx)
            batch = pending_items[idx : idx + take]
            idx += take

            staged_pairs: List[Tuple[Path, str, str]] = []
            for mp3, rel_key, safe_asset in batch:
                staged_asset = stage_dir / safe_asset
                shutil.copy2(mp3, staged_asset)
                staged_pairs.append((staged_asset, rel_key, safe_asset))

            cmd = [
                "gh",
                "release",
                "upload",
                current_tag,
                *[str(sp[0]) for sp in staged_pairs],
                "--repo",
                f"{owner}/{repo}",
                "--clobber",
            ]
            up_res = run_cmd(cmd, check=False)
            if up_res.returncode == 0:
                for staged_asset, rel_key, safe_asset in staged_pairs:
                    cloud_map[rel_key] = f"https://github.com/{owner}/{repo}/releases/download/{current_tag}/{safe_asset}"
                    staged_asset.unlink(missing_ok=True)
                    uploaded += 1
                current_count += len(staged_pairs)
                _save_studio_cloud_map(cloud_map)
            else:
                # Fallback tải từng file nếu batch gặp lỗi tạm thời
                for staged_asset, rel_key, safe_asset in staged_pairs:
                    one_res = run_cmd(
                        ["gh", "release", "upload", current_tag, str(staged_asset), "--repo", f"{owner}/{repo}", "--clobber"],
                        check=False,
                    )
                    staged_asset.unlink(missing_ok=True)
                    if one_res.returncode == 0:
                        cloud_map[rel_key] = f"https://github.com/{owner}/{repo}/releases/download/{current_tag}/{safe_asset}"
                        uploaded += 1
                        current_count += 1
                _save_studio_cloud_map(cloud_map)

            if current_count >= MAX_ASSETS_PER_RELEASE and idx < len(pending_items):
                shard_idx += 1
                current_tag = f"{STUDIO_CDN_RELEASE_TAG}-{shard_idx}"
                current_count = _ensure_release_tag(owner, repo, current_tag, shard_idx)
    finally:
        shutil.rmtree(stage_dir, ignore_errors=True)

    if uploaded > 0:
        _save_studio_cloud_map(cloud_map)
        print(f"[STUDIO CDN] Đã tải {uploaded} file MP3 lên GitHub Release CDN (shard cuối: `{current_tag}`).", flush=True)
    _patch_sync_parts_with_cloud_urls(cloud_map)
    return cloud_map


def _load_audio_cloud_map() -> Dict[str, str]:
    if AUDIO_CLOUD_MAP_PATH.exists():
        try:
            data = json.loads(AUDIO_CLOUD_MAP_PATH.read_text(encoding="utf-8-sig"))
            if isinstance(data, dict):
                return {str(k): str(v) for k, v in data.items()}
        except Exception:
            pass
    return {}


def _save_audio_cloud_map(cloud_map: Dict[str, str]) -> None:
    AUDIO_CLOUD_MAP_PATH.parent.mkdir(parents=True, exist_ok=True)
    AUDIO_CLOUD_MAP_PATH.write_text(
        json.dumps(cloud_map, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def sync_large_audio_to_google_drive() -> bool:
    """
    Khi audio_chapters/ vượt > 450 MB:
    1) Ưu tiên Google Drive API v3 (credentials.json + token.json) upload MP3 lên thư mục Drive công khai đọc
       và lưu link stream trực tiếp vào data/audio_cloud_map.json.
    2) Hoặc đồng bộ vào thư mục Google Drive for Desktop trên ổ G:\\ nếu được gắn.
    """
    cloud_map = _load_audio_cloud_map()
    mp3_files = sorted(AUDIO_CHAPTERS_DIR.rglob("*.mp3"))
    if not mp3_files:
        return False

    creds_path = BASE_DIR / "credentials.json"
    token_path = BASE_DIR / "token.json"

    if creds_path.exists() and token_path.exists():
        try:
            from google.oauth2.credentials import Credentials  # type: ignore
            from googleapiclient.discovery import build  # type: ignore
            from googleapiclient.http import MediaFileUpload  # type: ignore

            creds = Credentials.from_authorized_user_file(
                str(token_path),
                ["https://www.googleapis.com/auth/drive"],
            )
            service = build("drive", "v3", credentials=creds, cache_discovery=False)

            q_root = f"mimeType='application/vnd.google-apps.folder' and name='{DRIVE_AUDIO_FOLDER_NAME}' and trashed=false"
            res = service.files().list(q=q_root, spaces="drive", fields="files(id,name)").execute()
            folders = res.get("files", [])
            if folders:
                root_id = folders[0]["id"]
            else:
                meta = {"name": DRIVE_AUDIO_FOLDER_NAME, "mimeType": "application/vnd.google-apps.folder"}
                root_id = service.files().create(body=meta, fields="id").execute()["id"]

            book_folder_cache: Dict[str, str] = {}
            uploaded = 0
            for mp3 in mp3_files:
                rel_key = mp3.relative_to(BASE_DIR).as_posix()
                if cloud_map.get(rel_key):
                    continue
                book_id = mp3.parent.name
                if book_id not in book_folder_cache:
                    q_sub = (
                        f"mimeType='application/vnd.google-apps.folder' and name='{book_id}' "
                        f"and '{root_id}' in parents and trashed=false"
                    )
                    sub_res = service.files().list(q=q_sub, spaces="drive", fields="files(id)").execute()
                    if sub_res.get("files"):
                        book_folder_cache[book_id] = sub_res["files"][0]["id"]
                    else:
                        sub_meta = {
                            "name": book_id,
                            "mimeType": "application/vnd.google-apps.folder",
                            "parents": [root_id],
                        }
                        book_folder_cache[book_id] = service.files().create(body=sub_meta, fields="id").execute()["id"]

                parent_id = book_folder_cache[book_id]
                media = MediaFileUpload(str(mp3), mimetype="audio/mpeg", resumable=True)
                created = service.files().create(
                    body={"name": mp3.name, "parents": [parent_id]},
                    media_body=media,
                    fields="id",
                ).execute()
                fid = created["id"]
                service.permissions().create(
                    fileId=fid,
                    body={"type": "anyone", "role": "reader"},
                ).execute()
                cloud_map[rel_key] = f"https://drive.google.com/uc?export=download&id={fid}"
                uploaded += 1
                _save_audio_cloud_map(cloud_map)

            print(f"[DRIVE SYNC] Đã đồng bộ {uploaded} file MP3 lên Drive API ({len(cloud_map)} link stream).", flush=True)
            return True
        except Exception as exc:
            print(f"[WARN] Không thể upload audio lên Drive API: {exc}", flush=True)

    # Thử ổ G: (Google Drive for Desktop)
    for base_g in [Path(r"G:\My Drive"), Path(r"G:\Drive của tôi")]:
        if base_g.exists():
            dest_root = base_g / DRIVE_AUDIO_FOLDER_NAME
            dest_root.mkdir(parents=True, exist_ok=True)
            copied = 0
            for mp3 in mp3_files:
                target = dest_root / mp3.parent.name / mp3.name
                target.parent.mkdir(parents=True, exist_ok=True)
                if not target.exists() or target.stat().st_size != mp3.stat().st_size:
                    shutil.copy2(mp3, target)
                    copied += 1
            print(f"[DRIVE DESKTOP] Đã đồng bộ {copied} MP3 vào {dest_root}.", flush=True)
            return True

    print(
        "[WARN] audio_chapters/ > 450 MB nhưng máy chưa gắn ổ G: hoặc credentials.json/token.json Drive API; "
        "tạm ẩn audio_chapters/ khỏi GitHub và giữ phát cục bộ + Web Speech trên GitHub Pages.",
        flush=True,
    )
    return False


def verify_gitignore_and_nojekyll() -> None:
    if not NOJEKYLL_PATH.exists():
        NOJEKYLL_PATH.write_text("", encoding="utf-8")
        print("[OK] Đã tạo file .nojekyll")

    existing_lines: List[str] = []
    if GITIGNORE_PATH.exists():
        existing_lines = [line.strip() for line in GITIGNORE_PATH.read_text(encoding="utf-8").splitlines()]

    required = list(REQUIRED_IGNORE_ENTRIES)

    # 1) Quản lý dung lượng Studio Karaoke `audio_parts/` (ngưỡng 500 MB từ config.json)
    studio_mb = get_audio_parts_size_mb()
    studio_max_mb = get_studio_github_pages_max_mb()
    removed_audio_parts_ignore = False
    if studio_mb > studio_max_mb:
        print(
            f"[INFO] audio_parts/ đạt {studio_mb:.1f} MB (> {studio_max_mb:.0f} MB) -> "
            f"Đồng bộ lên GitHub Release CDN (`{STUDIO_CDN_RELEASE_TAG}`) & ẩn audio_parts/ khỏi nhánh main.",
            flush=True,
        )
        try:
            sync_studio_audio_to_github_releases()
        except Exception as exc:
            print(f"[WARN] Lỗi đồng bộ Studio GitHub Releases CDN: {exc}", flush=True)
        if "audio_parts/" not in required:
            required.append("audio_parts/")
        run_cmd(["git", "rm", "--cached", "-r", "--ignore-unmatch", "audio_parts"], check=False)
        try:
            if str(SCRIPT_DIR) not in sys.path:
                sys.path.insert(0, str(SCRIPT_DIR))
            from build_web import build_web

            build_web()
        except Exception as exc:
            print(f"[WARN] Không rebuild lại books_data.js sau khi đồng bộ Studio CDN: {exc}", flush=True)
    else:
        filtered_lines = [
            ln for ln in existing_lines if ln not in ("audio_parts", "audio_parts/", "/audio_parts/", "sync_parts", "sync_parts/")
        ]
        if len(filtered_lines) != len(existing_lines):
            existing_lines = filtered_lines
            removed_audio_parts_ignore = True

    # 2) Quản lý thư mục cũ `audio_chapters/` nếu có
    total_mb = get_audio_chapters_size_mb()
    if total_mb > AUDIO_SIZE_LIMIT_MB:
        print(
            f"[INFO] audio_chapters/ đạt {total_mb:.1f} MB (> {AUDIO_SIZE_LIMIT_MB:.0f} MB) -> "
            "Đồng bộ lên GitHub Release CDN (audiobooks-cdn) & ẩn audio_chapters/ khỏi GitHub.",
            flush=True,
        )
        try:
            if str(SCRIPT_DIR) not in sys.path:
                sys.path.insert(0, str(SCRIPT_DIR))
            from mobile_audio_publisher import sync_audio_cdn_and_gitignore

            sync_audio_cdn_and_gitignore()
        except Exception as exc:
            print(f"[WARN] Lỗi đồng bộ GitHub Releases CDN: {exc}", flush=True)
        if "audio_chapters/" not in required:
            required.append("audio_chapters/")

    missing = [entry for entry in required if entry not in existing_lines]
    if missing or removed_audio_parts_ignore:
        backup_file_if_exists(GITIGNORE_PATH)
        updated = existing_lines + missing
        GITIGNORE_PATH.write_text("\n".join(updated).strip() + "\n", encoding="utf-8")
        print(f"[OK] Đã cập nhật .gitignore an toàn (audio_parts={studio_mb:.2f}MB/{studio_max_mb:.0f}MB).")
    else:
        print(f"[OK] Kiểm tra .gitignore và .nojekyll đạt chuẩn an toàn (audio_parts={studio_mb:.2f}MB/{studio_max_mb:.0f}MB).")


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


def wait_for_pages_live(pages_url: str, timeout_sec: int = 180, marker_text: str = "Tủ Sách Tinh Hoa") -> bool:
    print(f"[INFO] Đang chờ GitHub Pages triển khai trực tuyến tại: {pages_url}")
    deadline = time.time() + timeout_sec
    attempt = 0
    while time.time() < deadline:
        attempt += 1
        try:
            resp = requests.get(
                f"{pages_url}?nocache={int(time.time())}",
                timeout=10,
                headers={"Cache-Control": "no-cache", "Pragma": "no-cache"},
            )
            if resp.status_code == 200 and "Tủ Sách Tinh Hoa" in resp.text and (not marker_text or marker_text in resp.text):
                print(f"[OK] GitHub Pages đã hoạt động hoàn hảo với bản dựng mới (HTTP 200 OK sau lần kiểm tra #{attempt})!")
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
        cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8-sig"))

    verify_gitignore_and_nojekyll()
    gh_user = get_github_username()
    print(f"[INFO] Tài khoản GitHub đang đăng nhập: {gh_user}")

    ensure_git_initialized(gh_user)

    run_cmd(["git", "add", "-A"])
    staged = assert_no_sensitive_files_staged()

    if staged:
        msg = commit_message or f"Cập nhật Tủ Sách Tinh Hoa Studio Karaoke Sync ({dt.datetime.now().strftime('%Y-%m-%d %H:%M')})"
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
                    "Tủ Sách Tinh Hoa - Phạm Hoàng | Sách Nói Vbee & Sách Lật 3D",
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
