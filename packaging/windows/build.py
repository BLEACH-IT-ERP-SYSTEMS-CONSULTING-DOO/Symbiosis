"""Build from the verified Windows 6.0.0 distribution, never from its data folder."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import hashlib
import os
import shutil
import subprocess
import sys
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from symbiosis.portable import BUILD_SHA256  # noqa: E402

NAME = "Symbiosis Migration Studio"
RELEASE = ROOT / "Releases"
STAGE = ROOT / ".build" / "windows"
LIB = ROOT / "_internal" / "webview" / "lib"
WIN = Path(__file__).resolve().parent


def runtime_files():
    for name in ("runtime", "_internal", ".drivers"):
        for path in (ROOT / name).rglob("*"):
            parts = path.relative_to(ROOT).parts
            if any(x in parts for x in ("__pycache__", ".git", "worker", "logs")):
                continue
            if (
                path.suffix.lower()
                in (
                    ".config",
                    ".ini",
                    ".lock",
                    ".pyc",
                    ".pem",
                    ".key",
                    ".csv",
                    ".env",
                    ".db",
                    ".log",
                    ".sqlite",
                )
                and path.name != "cacert.pem"
            ):
                continue
            if name == "_internal" and len(parts) == 2 and path.suffix.lower() == ".py":
                continue
            if path.is_file() and path.resolve() == path.absolute() and not path.is_symlink():
                yield path


def copy_file(path):
    dest = STAGE / path.relative_to(ROOT)
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(path, dest)


def prepare():
    if hashlib.sha256((ROOT / "Symbiosis.exe").read_bytes()).hexdigest() != BUILD_SHA256:
        raise ValueError("Expected the verified 6.0.0 Windows package.")
    STAGE.mkdir(parents=True)
    with ThreadPoolExecutor(8) as workers:
        list(workers.map(copy_file, runtime_files()))
    copy_file(ROOT / "Symbiosis.exe")
    for file in ("Microsoft.Web.WebView2.Core.dll", "Microsoft.Web.WebView2.WinForms.dll"):
        shutil.copyfile(LIB / file, STAGE / file)
    shutil.copyfile(
        LIB / "runtimes/win-x64/native/WebView2Loader.dll", STAGE / "WebView2Loader.dll"
    )


def build():
    for file in (
        "LICENSE",
        "README.md",
        "Symbiosis Studio.cmd",
        "Symbiosis Migration Studio.cmd",
        "requirements-drivers.txt",
        "requirements-attachments.txt",
    ):
        copy_file(ROOT / file)
    for folder in ("symbiosis", "examples"):
        for path in (ROOT / folder).rglob("*"):
            if path.is_file() and path.suffix in {
                ".css",
                ".js",
                ".py",
                ".json",
                ".html",
                ".webmanifest",
                ".svg",
                ".png",
                ".csv",
            }:
                copy_file(path)
    csc = Path(os.environ["WINDIR"]) / "Microsoft.NET" / "Framework64" / "v4.0.30319" / "csc.exe"
    subprocess.run(
        [
            csc,
            "/nologo",
            "/target:winexe",
            "/platform:x64",
            "/optimize+",
            "/out:" + str(STAGE / (NAME + ".exe")),
            "/win32icon:" + str(ROOT / "_internal/symbiosis.ico"),
            "/reference:" + str(LIB / "Microsoft.Web.WebView2.Core.dll"),
            "/reference:" + str(LIB / "Microsoft.Web.WebView2.WinForms.dll"),
            WIN / "Studio.cs",
        ],
        check=True,
    )


def package():
    if (STAGE / "data").exists() or (STAGE / "portable.mode").exists():
        raise ValueError("Use a clean build directory")
    dest = RELEASE / "01 Desktop" / "Windows"
    dest.mkdir(parents=True, exist_ok=True)
    portable = RELEASE / "03 Portable" / (NAME + " portable")
    if portable.exists():
        raise FileExistsError("Keep existing portable data safe. Choose an empty release location.")
    cleanup = STAGE.parent / "remove-installed.nsh"
    commands = []
    for path in sorted(STAGE.rglob("*"), key=lambda p: len(p.parts), reverse=True):
        name = str(path.relative_to(STAGE)).replace("$", "$$")
        commands.append(("RMDir" if path.is_dir() else "Delete") + ' "$INSTDIR\\' + name + '"')
    cleanup.write_text("\n".join(commands), encoding="utf-8-sig")
    installer = Path(os.environ["ProgramFiles(x86)"]) / "NSIS" / "makensis.exe"
    target = dest / (NAME + " Setup x64.exe")
    subprocess.run(
        [
            installer,
            "/V2",
            "/DOUTPUT=" + str(target),
            "/DPAYLOAD=" + str(STAGE),
            "/DCLEANUP=" + str(cleanup),
            WIN / "Installer.nsi",
        ],
        check=True,
    )
    shutil.copytree(STAGE, portable)
    (portable / "portable.mode").write_text("Use the data directory beside the launcher.\n")
    with ZipFile(
        portable.with_suffix(".zip"), "w", compression=ZIP_DEFLATED, compresslevel=4
    ) as archive:
        for path in portable.rglob("*"):
            if path.is_file():
                archive.write(path, path.relative_to(portable.parent))
    print(target, portable, sep="\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "stage", choices=["prepare", "build", "package", "all"], default="all", nargs="?"
    )
    step = parser.parse_args().stage
    for operation in [prepare, build, package]:
        if step in ("all", operation.__name__):
            operation()
