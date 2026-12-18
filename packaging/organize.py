"""Assemble the local release guide, Android project archive and file checksums."""

import hashlib
from pathlib import Path
import shutil
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "Releases"
ANDROID = OUT / "02 Android"
PAYLOADS = [
    "01 Desktop/Windows/Symbiosis Migration Studio Setup x64.exe",
    "01 Desktop/Linux/symbiosis-migration-studio_all.deb",
    "01 Desktop/Linux/symbiosis-migration-studio.tar.gz",
    "02 Android/Symbiosis Migration Studio - USB Test.apk",
    "02 Android/Android Studio project.zip",
    "03 Portable/Symbiosis Migration Studio portable.zip",
]


def android_sources():
    # Only known source files. Never include build outputs, SDK paths or signing keys.
    files = [
        "packaging/android/settings.gradle",
        "packaging/android/app/build.gradle",
        "packaging/android/app/src/main/AndroidManifest.xml",
        "packaging/android/app/src/main/java/studio/symbiosis/mobile/MainActivity.java",
        "packaging/android/app/src/main/res/xml/network_security_config.xml",
        "symbiosis/ui/app-192.png",
    ]
    ANDROID.mkdir(parents=True, exist_ok=True)
    with ZipFile(ANDROID / "Android Studio project.zip", "w", ZIP_DEFLATED) as archive:
        for file in files:
            archive.write(ROOT / file, file)
        archive.writestr(
            "OPEN.txt",
            "Extract the entire archive and open packaging/android in Android Studio.\n"
            "Raspakuj celu arhivu i otvori packaging/android u Android Studiju.\n",
        )


def main():
    android_sources()
    lines = []
    for name in PAYLOADS:
        with (OUT / name).open("rb") as file:
            digest = hashlib.file_digest(file, "sha256").hexdigest()
        lines.append(f"{digest}  {name}\n")
    (OUT / "SHA256SUMS.txt").write_text("".join(lines), encoding="utf-8", newline="\n")
    shutil.copyfile(Path(__file__).with_name("index.html"), OUT / "START HERE.html")


if __name__ == "__main__":
    main()
