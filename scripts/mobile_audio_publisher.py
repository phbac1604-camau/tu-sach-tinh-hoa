#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Module chuẩn hóa Audio MP3 cho trình duyệt điện thoại (iOS Safari, Android Chrome, Zalo Browser)
và xuất bản CDN lên GitHub Releases ('audiobooks-cdn') khi audio_chapters/ > 750 MB:
- Kiểm tra toàn bộ file MP3 bằng ffprobe + header Xing/Info + ID3v2.3.
- Chuẩn hóa các file chưa đạt chuẩn bằng FFmpeg:
  -c:a libmp3lame -ar 44100 -b:a 64k -ac 1 -write_xing 1 -id3v2_version 3
- Chuyển đổi nhanh ID3v2.4 -> ID3v2.3 (-c:a copy -id3v2_version 3) giữ nguyên Xing frame khi codec đã đạt.
- Nếu tổng dung lượng audio_chapters/ <= 750 MB: gỡ audio_chapters/ khỏi .gitignore để đẩy trực tiếp lên main.
- Nếu tổng dung lượng > 750 MB: tạo GitHub Release 'audiobooks-cdn', upload toàn bộ MP3 lên Release Assets
  và cập nhật trường audio_cloud_url cho từng tập trong data/audio_cloud_map.json & data/books_library.json.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import shutil
import subprocess
import sys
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
GITIGNORE_PATH = BASE_DIR / ".gitignore"
AUDIO_CHAPTERS_DIR = BASE_DIR / "audio_chapters"
AUDIO_CLOUD_MAP_PATH = BASE_DIR / "data" / "audio_cloud_map.json"
LIBRARY_JSON_PATH = BASE_DIR / "data" / "books_library.json"

GITHUB_PAGES_SIZE_LIMIT_MB = 750.0
RELEASE_TAG = "audiobooks-cdn"
RELEASE_TITLE = "Kho Audio Sách Nói"
RELEASE_NOTES = "Audio CDN"


def inspect_mp3_compliance(mp3_path: Path) -> Dict[str, Any]:
    """Kiểm tra codec, sample_rate, bitrate, channels qua ffprobe và kiểm tra Xing/ID3v2.3."""
    res = subprocess.run(
        ["ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", str(mp3_path)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
    )
    if res.returncode != 0:
        return {"valid": False, "needs_reencode": True, "needs_id3v23": True}

    data = json.loads(res.stdout or "{}")
    streams = [s for s in data.get("streams", []) if s.get("codec_type") == "audio"]
    if not streams:
        return {"valid": False, "needs_reencode": True, "needs_id3v23": True}

    st = streams[0]
    codec = st.get("codec_name", "")
    sr = int(st.get("sample_rate") or 0)
    ch = int(st.get("channels") or 0)
    br = int((data.get("format", {}).get("bit_rate") or st.get("bit_rate") or 0))
    head = mp3_path.open("rb").read(4096)
    has_xing = b"Xing" in head or b"Info" in head
    is_id3v23 = head.startswith(b"ID3\x03")

    codec_ok = codec == "mp3" and sr in (24000, 44100) and ch == 1 and 32000 <= br <= 160000 and has_xing
    return {
        "valid": True,
        "codec": codec,
        "sample_rate": sr,
        "channels": ch,
        "bit_rate": br,
        "has_xing": has_xing,
        "is_id3v23": is_id3v23,
        "needs_reencode": not codec_ok,
        "needs_id3v23": not is_id3v23,
    }


def normalize_single_mp3(mp3_path: Path, *, force_reencode: bool = False) -> str:
    """Chuẩn hóa 1 file MP3 cho iOS Safari / Android Chrome / Zalo Browser."""
    info = inspect_mp3_compliance(mp3_path)
    if not force_reencode and info.get("valid") and not info.get("needs_reencode") and not info.get("needs_id3v23"):
        return "already_compliant"

    tmp_out = mp3_path.with_name(f"._norm_{mp3_path.name}")
    try:
        if force_reencode or info.get("needs_reencode"):
            cmd = [
                "ffmpeg",
                "-y",
                "-i",
                str(mp3_path),
                "-c:a",
                "libmp3lame",
                "-ar",
                "44100",
                "-b:a",
                "128k",
                "-ac",
                "1",
                "-write_xing",
                "1",
                "-id3v2_version",
                "3",
                str(tmp_out),
            ]
            mode = "reencoded_128k_44k_xing_id3v23"
        else:
            # Codec 44100Hz mono 64k + Xing đã đạt chuẩn: remux nhanh ID3v2.3 không làm giảm chất lượng
            cmd = [
                "ffmpeg",
                "-y",
                "-i",
                str(mp3_path),
                "-c:a",
                "copy",
                "-id3v2_version",
                "3",
                str(tmp_out),
            ]
            mode = "remuxed_id3v23_xing"

        res = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
        if res.returncode != 0 or not tmp_out.exists() or tmp_out.stat().st_size < 1024:
            raise RuntimeError(f"FFmpeg chuẩn hóa thất bại ({mp3_path.name}): {res.stderr[-300:]}")

        after = inspect_mp3_compliance(tmp_out)
        if not after.get("valid") or after.get("needs_reencode"):
            raise RuntimeError(f"FFprobe xác minh sau chuẩn hóa không đạt: {mp3_path.name}")

        shutil.move(str(tmp_out), str(mp3_path))
        return mode
    finally:
        tmp_out.unlink(missing_ok=True)


def normalize_all_mp3s(*, force_reencode: bool = False, workers: int = 4) -> Dict[str, int]:
    mp3s = sorted(p for p in AUDIO_CHAPTERS_DIR.rglob("*.mp3") if p.is_file() and not p.name.startswith("._"))
    stats = {"total": len(mp3s), "already_compliant": 0, "remuxed_id3v23_xing": 0, "reencoded_128k_44k_xing_id3v23": 0}
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as ex:
        futs = {ex.submit(normalize_single_mp3, p, force_reencode=force_reencode): p for p in mp3s}
        for fut in concurrent.futures.as_completed(futs):
            res_kind = fut.result()
            stats[res_kind] = stats.get(res_kind, 0) + 1
    print("[MP3 NORMALIZE]", json.dumps(stats, ensure_ascii=False), flush=True)
    return stats


def _get_repo_slug() -> str:
    if CONFIG_PATH.exists():
        try:
            cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8-sig"))
            url = (cfg.get("github_repo_url") or "").strip().rstrip("/")
            if "github.com/" in url:
                return url.split("github.com/", 1)[1].removesuffix(".git")
        except Exception:
            pass
    owner = subprocess.check_output(["gh", "api", "user", "--jq", ".login"], text=True).strip()
    return f"{owner}/tu-sach-tinh-hoa"


def _ensure_release_and_fetch_assets(repo: str, token: str) -> Tuple[str, Dict[str, Dict[str, Any]]]:
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"}
    rel_url = f"https://api.github.com/repos/{repo}/releases/tags/{RELEASE_TAG}"
    r = requests.get(rel_url, headers=headers, timeout=20)
    if r.status_code == 404:
        subprocess.run(
            ["gh", "release", "create", RELEASE_TAG, "--title", RELEASE_TITLE, "--notes", RELEASE_NOTES, "-R", repo],
            check=True,
        )
        r = requests.get(rel_url, headers=headers, timeout=20)
    r.raise_for_status()
    rel = r.json()
    rel_id = rel["id"]
    upload_base = rel["upload_url"].split("{")[0]

    assets: Dict[str, Dict[str, Any]] = {}
    page = 1
    while True:
        ar = requests.get(
            f"https://api.github.com/repos/{repo}/releases/{rel_id}/assets",
            params={"per_page": 100, "page": page},
            headers=headers,
            timeout=20,
        )
        ar.raise_for_status()
        batch = ar.json()
        if not batch:
            break
        for a in batch:
            assets[a["name"]] = {"id": a["id"], "url": a["url"], "size": int(a["size"]), "state": a.get("state", "uploaded")}
        if len(batch) < 100:
            break
        page += 1
    return upload_base, assets, f"https://api.github.com/repos/{repo}/releases/{rel_id}/assets"


def _delete_broken_asset_by_name(assets_api_url: str, asset_name: str, expected_size: int, headers: Dict[str, str]) -> bool:
    """Tìm asset trùng tên trên Release: trả True nếu đã hoàn hảo, False sau khi xóa bản lỗi/cũ."""
    page = 1
    while True:
        ar = requests.get(assets_api_url, params={"per_page": 100, "page": page}, headers=headers, timeout=20)
        if ar.status_code != 200:
            return False
        batch = ar.json()
        if not batch:
            return False
        for a in batch:
            if a.get("name") == asset_name:
                if a.get("state") == "uploaded" and int(a.get("size", 0)) == expected_size:
                    return True
                requests.delete(a["url"], headers=headers, timeout=20)
                return False
        if len(batch) < 100:
            return False
        page += 1


def _upload_asset_with_retry(
    mp3_path: Path,
    asset_name: str,
    upload_base: str,
    existing: Optional[Dict[str, Any]],
    token: str,
    assets_api_url: str = "",
) -> str:
    expected_size = mp3_path.stat().st_size
    if existing and existing.get("state", "uploaded") == "uploaded" and existing.get("size") == expected_size:
        return "skipped"

    headers = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"}
    if existing:
        requests.delete(existing["url"], headers=headers, timeout=20)

    last_err = ""
    for attempt in range(1, 6):
        try:
            with open(mp3_path, "rb") as fh:
                up = requests.post(
                    upload_base,
                    params={"name": asset_name},
                    headers={
                        **headers,
                        "Content-Type": "audio/mpeg",
                        "Content-Length": str(expected_size),
                    },
                    data=fh,
                    timeout=360,
                )
            if up.status_code in (200, 201):
                up_data = up.json()
                if up_data.get("state") == "uploaded" and int(up_data.get("size", 0)) == expected_size:
                    return "uploaded"
                last_err = f"Asset state/size mismatch: {up_data.get('state')} {up_data.get('size')}"
            elif up.status_code == 422 and "already_exists" in up.text:
                if assets_api_url and _delete_broken_asset_by_name(assets_api_url, asset_name, expected_size, headers):
                    return "skipped"
                last_err = f"HTTP 422 already_exists (cleaned up for retry)"
            else:
                last_err = f"HTTP {up.status_code}: {up.text[:200]}"
        except Exception as exc:
            last_err = str(exc)
        import time as _t
        _t.sleep(min(15, 2 * attempt))
    raise RuntimeError(f"Upload thất bại {asset_name} sau 5 lần thử: {last_err}")


def sync_audio_cdn_and_gitignore(upload_workers: int = 4) -> Dict[str, Any]:
    mp3s = sorted(p for p in AUDIO_CHAPTERS_DIR.rglob("*.mp3") if p.is_file() and not p.name.startswith("._"))
    total_mb = round(sum(p.stat().st_size for p in mp3s) / (1024 * 1024), 2)

    gitignore_lines = (
        GITIGNORE_PATH.read_text(encoding="utf-8").splitlines() if GITIGNORE_PATH.exists() else []
    )
    clean_gi = [ln.rstrip() for ln in gitignore_lines]

    if total_mb <= GITHUB_PAGES_SIZE_LIMIT_MB:
        # Đẩy trực tiếp audio_chapters/ lên nhánh main
        new_gi = [ln for ln in clean_gi if ln.strip() != "audio_chapters/"]
        if new_gi != clean_gi:
            GITIGNORE_PATH.write_text("\n".join(new_gi).strip() + "\n", encoding="utf-8")
        print(f"[CDN] Tổng audio_chapters/ = {total_mb:.2f} MB (<= {GITHUB_PAGES_SIZE_LIMIT_MB} MB) -> Đẩy trực tiếp lên nhánh main.")
        return {"strategy": "git_pages_direct", "total_mb": total_mb, "mp3_count": len(mp3s)}

    # > 750 MB -> Đưa audio_chapters/ vào .gitignore và upload lên GitHub Release audiobooks-cdn
    if "audio_chapters/" not in [ln.strip() for ln in clean_gi]:
        clean_gi.append("audio_chapters/")
        GITIGNORE_PATH.write_text("\n".join(clean_gi).strip() + "\n", encoding="utf-8")

    repo = _get_repo_slug()
    token = subprocess.check_output(["gh", "auth", "token"], text=True).strip()
    upload_base, existing_assets, assets_api_url = _ensure_release_and_fetch_assets(repo, token)

    cloud_map: Dict[str, str] = {}
    if AUDIO_CLOUD_MAP_PATH.exists():
        try:
            cloud_map = json.loads(AUDIO_CLOUD_MAP_PATH.read_text(encoding="utf-8-sig"))
        except Exception:
            cloud_map = {}

    tasks = []
    for mp3 in mp3s:
        rel_sub = mp3.relative_to(AUDIO_CHAPTERS_DIR).as_posix()
        rel_key = f"audio_chapters/{rel_sub}"
        if mp3.parent == AUDIO_CHAPTERS_DIR:
            asset_name = mp3.name
        else:
            asset_name = f"{mp3.parent.name}__{mp3.name}"
        cdn_url = f"https://github.com/{repo}/releases/download/{RELEASE_TAG}/{asset_name}"
        cloud_map[rel_key] = cdn_url
        tasks.append((mp3, asset_name, rel_key, existing_assets.get(asset_name)))

    uploaded = 0
    skipped = 0
    done = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=upload_workers) as ex:
        fut_map = {
            ex.submit(_upload_asset_with_retry, mp3, asset_name, upload_base, ex_info, token, assets_api_url): asset_name
            for mp3, asset_name, _, ex_info in tasks
        }
        for fut in concurrent.futures.as_completed(fut_map):
            res = fut.result()
            done += 1
            if res == "uploaded":
                uploaded += 1
            else:
                skipped += 1
            if done % 15 == 0 or done == len(tasks):
                print(f"[CDN UPLOAD] {done}/{len(tasks)} | mới upload: {uploaded} | giữ nguyên: {skipped}", flush=True)

    AUDIO_CLOUD_MAP_PATH.parent.mkdir(parents=True, exist_ok=True)
    AUDIO_CLOUD_MAP_PATH.write_text(json.dumps(cloud_map, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    return {
        "strategy": "github_releases_cdn",
        "repo": repo,
        "release_tag": RELEASE_TAG,
        "total_mb": total_mb,
        "mp3_count": len(mp3s),
        "uploaded": uploaded,
        "skipped": skipped,
        "cloud_map_count": len(cloud_map),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Chuẩn hóa MP3 cho điện thoại & xuất bản CDN GitHub Releases")
    parser.add_argument("--force-reencode", action="store_true", help="Ép re-encode lại toàn bộ file qua libmp3lame 64k")
    parser.add_argument("--skip-upload", action="store_true", help="Chỉ chuẩn hóa cục bộ, không upload Release")
    parser.add_argument("--workers", type=int, default=4, help="Số luồng xử lý song song")
    args = parser.parse_args()

    norm_stats = normalize_all_mp3s(force_reencode=args.force_reencode, workers=args.workers)
    cdn_stats: Dict[str, Any] = {}
    if not args.skip_upload:
        cdn_stats = sync_audio_cdn_and_gitignore(upload_workers=args.workers)

    # Luôn chạy lại fix_audio_links sau cùng để đồng bộ cloud URL + duration mới
    sys.path.insert(0, str(SCRIPT_DIR))
    from fix_audio_links import sync_and_fix_audio_links

    link_stats = sync_and_fix_audio_links()
    print("[MOBILE_AUDIO_PUBLISHER OK]", json.dumps({"normalize": norm_stats, "cdn": cdn_stats, "links": link_stats}, ensure_ascii=False))


if __name__ == "__main__":
    main()
