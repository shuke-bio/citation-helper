"""自更新模块测试：SHA256、路径安全、ZIP 结构、真实目录替换。"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core import updater


def test_sha_and_safe_extract(tmp: Path):
    f = tmp / "a.txt"
    f.write_bytes(b"hello")
    assert updater.sha256_file(f) == "2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824"
    bad = tmp / "bad.zip"
    with zipfile.ZipFile(bad, "w") as z:
        z.writestr("../evil.txt", "x")
    try:
        updater.safe_extract_zip(bad, tmp / "out")
        raise AssertionError("path traversal not blocked")
    except ValueError:
        pass
    print("PASS sha256 + path traversal")


def test_install_replace(tmp: Path):
    # 用 Windows 自带的 where.exe 冒充程序 exe（启动后立即退出）
    where_exe = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "where.exe"
    if not where_exe.is_file():
        print("SKIP install replacement（找不到 where.exe）")
        return
    parent = tmp / "desktop"
    app_root = parent / "文献引用助手"
    (app_root / "_internal").mkdir(parents=True)
    shutil.copy2(where_exe, app_root / "文献引用助手.exe")
    (app_root / "old_version.txt").write_text("old", encoding="utf-8")

    pkg_root = tmp / "pkg" / "文献引用助手"
    (pkg_root / "_internal").mkdir(parents=True)
    shutil.copy2(where_exe, pkg_root / "文献引用助手.exe")
    (pkg_root / "new_version.txt").write_text("new", encoding="utf-8")
    zip_path = tmp / "update.zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
        for p in pkg_root.rglob("*"):
            if p.is_file():
                z.write(p, Path("文献引用助手") / p.relative_to(pkg_root))

    # 模拟旧程序仍在运行
    sleeper = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(1.2)"])
    updater.install_update(zip_path, app_root / "文献引用助手.exe", pid=sleeper.pid)
    deadline = time.time() + 20
    ok = False
    while time.time() < deadline:
        if (app_root / "new_version.txt").is_file() and not (app_root / "old_version.txt").exists():
            ok = True
            break
        time.sleep(0.25)
    if not ok:
        log = Path(tempfile.gettempdir()) / "citation_helper_update_error.log"
        if log.is_file():
            print("UPDATE LOG:", log.read_text(encoding="utf-8", errors="replace"))
        raise AssertionError("updater script did not replace app dir")
    if not zip_path.exists():
        pass
    print("PASS real directory replacement")
    time.sleep(1.0)


def main():
    tmp = Path(tempfile.mkdtemp(prefix="ch_updater_test_"))
    try:
        test_sha_and_safe_extract(tmp)
        test_install_replace(tmp)
        print("ALL PASS")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()