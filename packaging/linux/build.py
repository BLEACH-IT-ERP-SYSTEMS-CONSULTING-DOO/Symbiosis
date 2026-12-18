"""Run with Python 3.11+ on Linux with dpkg-deb installed."""

from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[2]
DEST = ROOT / "Releases" / "01 Desktop" / "Linux"
DEST.mkdir(exist_ok=True, parents=True)
NAME = "symbiosis-migration-studio"


def write(path, content, mode=0o644):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    path.chmod(mode)


with tempfile.TemporaryDirectory() as temp:
    pkg = Path(temp) / "package"
    app = pkg / "usr/lib" / NAME
    for folder in ["symbiosis", "examples"]:
        shutil.copytree(
            ROOT / folder, app / folder, ignore=shutil.ignore_patterns("__pycache__", "*.pyc")
        )
    for file in (
        "LICENSE",
        "README.md",
        "requirements-attachments.txt",
        "requirements-drivers.txt",
    ):
        shutil.copyfile(ROOT / file, app / file)
    shutil.copyfile(Path(__file__).with_name("desktop.py"), app / "desktop.py")
    write(
        app / "start.sh",
        '#!/bin/sh\ncd "$(dirname "$0")" || exit 1\nexec python3 -B desktop.py "$@"\n',
        0o755,
    )
    write(pkg / "usr/bin" / NAME, f'#!/bin/sh\nexec /usr/lib/{NAME}/start.sh "$@"\n', 0o755)
    write(
        pkg / "usr/share/applications" / (NAME + ".desktop"),
        f"""[Desktop Entry]
Type=Application
Name=Symbiosis Migration Studio
Comment=Prepare and validate ERP migrations
Comment[sr@latin]=Priprema i provera ERP migracija
Categories=Office;Development;
Exec={NAME}
Icon=/usr/lib/{NAME}/symbiosis/ui/app-192.png
Terminal=false
""",
    )
    write(
        pkg / "DEBIAN/control",
        f"""Package: {NAME}
Version: 6.0.0+studio.1
Architecture: all
Section: utils
Priority: optional
Maintainer: Dimitrije Vasov <Didi-Munja@users.noreply.github.com>
Depends: python3 (>= 3.11), python3-gi, gir1.2-gtk-3.0, gir1.2-webkit2-4.1
Recommends: python3-pil, python3-defusedxml, python3-pypdf
Description: Symbiosis Migration Studio
 Local ERP staging, migration schedules, scripts and Ollama assistant.
""",
    )
    for folder in pkg.rglob("*"):
        if folder.is_dir():
            folder.chmod(0o755)
    subprocess.run(
        ["dpkg-deb", "--build", "--root-owner-group", pkg, DEST / (NAME + "_all.deb")], check=True
    )
    with tarfile.open(DEST / (NAME + ".tar.gz"), "w:gz") as f:
        f.add(app, arcname=NAME)
