"""Sync Android shell assets, build ZIP_STORED resource bundle, and optionally assemble APK."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WEBGAL_DIR = ROOT / "port/webgal"
GAME_DIR = WEBGAL_DIR / "game"
ANDROID_DIR = ROOT / "port/android"
ASSETS_WEBGAL_DIR = ANDROID_DIR / "app/src/main/assets/webgal"
LOCAL_OUT_DIR = ROOT / "local/android"


def iter_shell_files() -> list[Path]:
    """Return every runtime shell file under port/webgal excluding game/ assets."""
    files: list[Path] = []
    for path in sorted(WEBGAL_DIR.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(WEBGAL_DIR)
        if rel.parts and rel.parts[0] == "game":
            continue
        files.append(path)
    return files


def sync_shell_assets() -> dict[str, int]:
    """Mirror frontend engine shell files into Android assets/webgal."""
    ASSETS_WEBGAL_DIR.mkdir(parents=True, exist_ok=True)
    source_files = iter_shell_files()
    wanted: set[Path] = set()
    copied = 0
    total_bytes = 0

    for src in source_files:
        rel = src.relative_to(WEBGAL_DIR)
        dst = ASSETS_WEBGAL_DIR / rel
        wanted.add(rel)
        dst.parent.mkdir(parents=True, exist_ok=True)
        src_stat = src.stat()
        total_bytes += src_stat.st_size
        if not dst.is_file() or dst.stat().st_size != src_stat.st_size or int(dst.stat().st_mtime) != int(src_stat.st_mtime):
            shutil.copy2(src, dst)
            copied += 1

    removed = 0
    for existing in list(ASSETS_WEBGAL_DIR.rglob("*")):
        if existing.is_file() and existing.relative_to(ASSETS_WEBGAL_DIR) not in wanted:
            existing.unlink()
            removed += 1
    for dir_path in sorted(ASSETS_WEBGAL_DIR.rglob("*"), reverse=True):
        if dir_path.is_dir() and not any(dir_path.iterdir()):
            dir_path.rmdir()

    return {
        "shell_files": len(source_files),
        "shell_bytes": total_bytes,
        "copied": copied,
        "removed": removed,
    }


def build_game_zip(out_zip: Path) -> dict[str, int | str]:
    """Pack port/webgal/game/ as an uncompressed ZIP_STORED archive for fast extraction."""
    out_zip.parent.mkdir(parents=True, exist_ok=True)
    tmp_zip = out_zip.with_suffix(".zip.part")
    game_files = [
        p for p in sorted(GAME_DIR.rglob("*"))
        if p.is_file() and p.name != ".gitkeep"
    ]
    total_bytes = 0
    t0 = time.time()
    with zipfile.ZipFile(tmp_zip, "w", compression=zipfile.ZIP_STORED) as zf:
        for path in game_files:
            rel = path.relative_to(WEBGAL_DIR).as_posix()
            zf.write(path, rel)
            total_bytes += path.stat().st_size
    tmp_zip.replace(out_zip)

    manifest = {
        "game_files": len(game_files),
        "game_bytes": total_bytes,
        "zip_bytes": out_zip.stat().st_size,
        "elapsed_sec": round(time.time() - t0, 2),
        "zip_path": str(out_zip),
    }
    (out_zip.parent / "chobits_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return manifest


def find_java_home() -> str | None:
    """Locate a JDK installation suitable for AGP 8.9 (JDK 17+)."""
    candidates = [
        os.environ.get("JAVA_HOME", ""),
        r"D:\SoftWares\JDK",
        r"D:\SoftWares\Android Studio\jbr",
        r"D:\SoftWares\JDK17-backup",
    ]
    for raw in candidates:
        if raw and (Path(raw) / "bin/java.exe").is_file():
            return raw
    return None


def find_gradle_cmd() -> list[str]:
    """Use cached Gradle 8.14.3 if available to avoid corrupt global 8.11 transforms."""
    cached_814 = sorted(
        (Path.home() / ".gradle/wrapper/dists/gradle-8.14.3-all").glob("*/gradle-8.14.3/bin/gradle.bat")
    )
    if cached_814:
        return [str(cached_814[0])]
    gradlew = ANDROID_DIR / "gradlew.bat"
    if not gradlew.is_file():
        raise FileNotFoundError(f"Missing Gradle wrapper: {gradlew}")
    return [str(gradlew)]


def assemble_apk(build_kind: str, offline: bool) -> Path:
    """Invoke Gradle in port/android and copy resulting APK to local/android."""
    task = "assembleDebug" if build_kind == "debug" else "assembleRelease"
    env = os.environ.copy()
    java_home = find_java_home()
    if java_home:
        env["JAVA_HOME"] = java_home
        env["PATH"] = str(Path(java_home) / "bin") + os.pathsep + env.get("PATH", "")

    env.setdefault("GRADLE_USER_HOME", str(ROOT / "local/gradle-home"))
    global_caches = Path.home() / ".gradle/caches"
    if global_caches.is_dir():
        env.setdefault("GRADLE_RO_DEP_CACHE", str(global_caches))

    cmd = find_gradle_cmd() + [task, "--console=plain"]
    if offline:
        cmd.append("--offline")
    subprocess.run(cmd, cwd=ANDROID_DIR, env=env, check=True)

    apk_glob = "app-debug.apk" if build_kind == "debug" else "app-release*.apk"
    apk_dir = ANDROID_DIR / f"app/build/outputs/apk/{build_kind}"
    apks = sorted(apk_dir.glob(apk_glob))
    if not apks:
        raise FileNotFoundError(f"No built APK matched {apk_dir / apk_glob}")

    LOCAL_OUT_DIR.mkdir(parents=True, exist_ok=True)
    out_apk = LOCAL_OUT_DIR / f"Chobits_WebGAL_{build_kind}.apk"
    shutil.copy2(apks[0], out_apk)
    return out_apk


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--shell-only", action="store_true", help="Only mirror shell assets; skip chobits_game.zip")
    parser.add_argument("--skip-zip", action="store_true", help="Alias for --shell-only regarding zip creation")
    parser.add_argument("--apk", choices=("none", "debug", "release"), default="debug", help="Gradle build type")
    parser.add_argument("--online", action="store_true", help="Allow Gradle network access instead of --offline")
    args = parser.parse_args()

    result: dict[str, object] = {}
    result["shell"] = sync_shell_assets()

    if not args.shell_only and not args.skip_zip:
        result["zip"] = build_game_zip(LOCAL_OUT_DIR / "chobits_game.zip")

    if args.apk != "none":
        apk_path = assemble_apk(args.apk, offline=not args.online)
        result["apk"] = {
            "path": str(apk_path),
            "bytes": apk_path.stat().st_size,
        }

    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
