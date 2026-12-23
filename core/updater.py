"""应用自更新：安全解压安装包、校验 SHA256、启动独立更新脚本并替换程序目录。"""
from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path

TMP_DIR_NAME = "CitationHelperUpdate"

_PS_SCRIPT = r"""param(
    [int]$AppPid,
    [string]$NewRoot,
    [string]$AppRoot,
    [string]$ExePath
)
$ErrorActionPreference = 'Stop'
$log = Join-Path $env:TEMP 'citation_helper_update_error.log'

function Write-UpdateLog([string]$msg) {
    try { Add-Content -LiteralPath $log -Value ("{0} {1}" -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $msg) -Encoding UTF8 } catch {}
}

# 等旧程序完全退出，避免 exe / DLL 仍被占用
$deadline = (Get-Date).AddSeconds(60)
while ($true) {
    $p = Get-Process -Id $AppPid -ErrorAction SilentlyContinue
    if (-not $p) { break }
    if ((Get-Date) -gt $deadline) {
        try { Stop-Process -Id $AppPid -Force -ErrorAction SilentlyContinue } catch {}
        break
    }
    Start-Sleep -Milliseconds 250
}
Start-Sleep -Milliseconds 800

$stamp = Get-Date -Format 'yyyyMMddHHmmss'
$Backup = $AppRoot + '.backup_' + $stamp

try {
    if (Test-Path -LiteralPath $AppRoot) {
        Move-Item -LiteralPath $AppRoot -Destination $Backup -Force
    }
    try {
        Move-Item -LiteralPath $NewRoot -Destination $AppRoot -Force
        Start-Process -FilePath $ExePath -WorkingDirectory $AppRoot | Out-Null
        Start-Sleep -Seconds 2
        if (Test-Path -LiteralPath $Backup) {
            try { Remove-Item -LiteralPath $Backup -Recurse -Force -ErrorAction SilentlyContinue } catch {}
        }
    } catch {
        if ((Test-Path -LiteralPath $Backup) -and -not (Test-Path -LiteralPath $AppRoot)) {
            try { Move-Item -LiteralPath $Backup -Destination $AppRoot -Force } catch {}
        }
        throw
    }
} catch {
    Write-UpdateLog $_.Exception.Message
}
"""


def work_dir() -> Path:
    """更新缓存目录（位于系统临时目录，不放程序目录内）。"""
    p = Path(tempfile.gettempdir()) / TMP_DIR_NAME
    p.mkdir(parents=True, exist_ok=True)
    return p


def sha256_file(path: str | os.PathLike[str]) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            chunk = f.read(1024 * 1024)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest().lower()


def can_write_update(app_dir: str | os.PathLike[str]) -> bool:
    """替换目录需要能在其父目录里创建/重命名文件夹。"""
    parent = Path(app_dir).resolve().parent
    probe = parent / f".citation_helper_write_test_{os.getpid()}.tmp"
    try:
        with open(probe, "w", encoding="utf-8") as f:
            f.write("ok")
        probe.unlink(missing_ok=True)
        return True
    except OSError:
        return False


def safe_extract_zip(zip_path: str | os.PathLike[str], dest_dir: str | os.PathLike[str]) -> Path:
    """解压并阻止 ../ 或绝对路径造成的目录穿越。"""
    dest = Path(dest_dir).resolve()
    if dest.exists():
        shutil.rmtree(dest, ignore_errors=True)
    dest.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path) as z:
        for info in z.infolist():
            name = info.filename.replace("\\", "/")
            if name.startswith("/") or ".." in Path(name).parts:
                raise ValueError(f"安装包包含不安全路径：{info.filename}")
            target = (dest / name).resolve()
            if os.path.commonpath([str(dest), str(target)]) != str(dest):
                raise ValueError(f"安装包包含不安全路径：{info.filename}")
        z.extractall(dest)
    return dest


def find_app_dir(extract_dir: str | os.PathLike[str], exe_name: str) -> Path:
    """在解压目录里找到包含目标 exe 的程序根目录（取层级最浅的一个）。"""
    root = Path(extract_dir).resolve()
    matches = [p.parent for p in root.rglob(exe_name) if p.is_file()]
    if not matches:
        raise FileNotFoundError(f"安装包中未找到 {exe_name}")
    return sorted(matches, key=lambda p: len(p.parts))[0]


def write_updater_script(target_dir: str | os.PathLike[str]) -> Path:
    target = Path(target_dir).resolve()
    target.mkdir(parents=True, exist_ok=True)
    script = target / "apply_update.ps1"
    # UTF-8 BOM，兼容 Windows PowerShell 5.1
    script.write_text(_PS_SCRIPT, encoding="utf-8-sig")
    return script


def launch_updater(script: Path, new_app_dir: Path, app_dir: Path,
                   exe_path: Path, pid: int | None = None) -> int:
    """启动独立 PowerShell 更新进程，返回子进程 PID。"""
    exe = shutil.which("powershell.exe") or shutil.which("powershell") or "powershell.exe"
    args = [
        exe, "-NoProfile", "-ExecutionPolicy", "Bypass", "-WindowStyle", "Hidden",
        "-File", str(script),
        "-AppPid", str(os.getpid() if pid is None else pid),
        "-NewRoot", str(new_app_dir),
        "-AppRoot", str(app_dir),
        "-ExePath", str(exe_path),
    ]
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    proc = subprocess.Popen(args, creationflags=flags, close_fds=True)
    return proc.pid


def install_update(zip_path: str | os.PathLike[str], exe_path: str | os.PathLike[str],
                   pid: int | None = None) -> Path:
    """解压已下载的安装包并启动更新脚本；调用方随后应立即退出程序。"""
    wd = work_dir()
    extract_dir = safe_extract_zip(zip_path, wd / "extracted")
    exe = Path(exe_path).resolve()
    app_dir = exe.parent
    if not exe.is_file():
        raise FileNotFoundError(f"当前程序路径不存在：{exe}")
    new_app = find_app_dir(extract_dir, exe.name)
    script = write_updater_script(wd)
    launch_updater(script, new_app, app_dir, exe, pid=pid)
    try:
        Path(zip_path).unlink(missing_ok=True)
    except OSError:
        pass
    return script