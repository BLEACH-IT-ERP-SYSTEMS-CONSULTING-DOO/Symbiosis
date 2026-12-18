# Building Symbiosis Migration Studio

Use a clean checkout and synthetic examples. The desktop and portable builds include the same Studio interface. Android connects to a running copy of Studio. The Git repository contains the build sources. Build outputs, the old Windows distribution, optional third-party drivers, workspace data and signing keys stay outside Git.

## Windows x64

The full Windows build needs the original Symbiosis 6.0.0 distribution beside the repository sources. Check that `Symbiosis.exe`, `runtime/python/python.exe`, `_internal/webview/lib`, `_internal/symbiosis.ico` and the required driver packages are present. Use only trusted runtime directories without personal files. The build checks the executable digest. It does not verify the origin of every library. Review your rights to redistribute runtimes and proprietary ERP libraries before sharing a build.

Install NSIS 3 in its standard x86 Program Files location. Use Windows with the .NET Framework 4.x x64 compiler and the Microsoft Edge WebView2 Runtime. Run the following from the repository root.

```powershell
.\runtime\python\python.exe -B packaging\windows\build.py all
```

The three steps can also be run individually.

1. `prepare` creates a new `.build/windows` with the runtime and bridge. It requires a clean staging directory.
2. `build` copies the interface, Python source, examples and documentation and compiles the native WinForms launcher.
3. `package` compiles [Installer.nsi](windows/Installer.nsi) and builds a separate portable directory and ZIP. Move any existing portable release to a safe location before rebuilding. Never package a directory that has been used with real data.

Use `Releases/01 Desktop/Windows/Symbiosis Migration Studio Setup x64.exe` for a per-user installation. The uninstaller removes the listed program files and shortcuts. The workspace stays in `%LOCALAPPDATA%\Symbiosis Migration Studio\data`.

For portable use, extract `Releases/03 Portable/Symbiosis Migration Studio portable.zip` to a writable folder. Keep `portable.mode`, the runtime and libraries alongside `Symbiosis Migration Studio.exe`. Run that launcher to see Studio and access both restyled 6.0 consoles. The original `Symbiosis.exe` starts the old interface directly. Portable data and browser state stay under `data` beside the new launcher. The command files start the browser version.

Pass `--no-scheduler` when checking a build against a workspace. Script execution requires explicit `--allow-scripts`. Closing the main window also stops the local service. Use a trusted workstation and keep port 8765 available. Sign production installers and executables with your organization's certificate before external distribution.

## Linux

On Linux, install Python 3.11+ and dpkg. Run the following from the repository root.

```sh
python3 -B packaging/linux/build.py
cd "Releases/01 Desktop/Linux"
sudo apt install ./symbiosis-migration-studio_all.deb
symbiosis-migration-studio --no-scheduler
```

Alternatively, extract `symbiosis-migration-studio.tar.gz` and run `./symbiosis-migration-studio/start.sh`. The GTK host needs Python GI, GTK 3 and WebKit2GTK 4.1 introspection bindings. Debian package names are `python3-gi`, `gir1.2-gtk-3.0` and `gir1.2-webkit2-4.1`. For a browser-only session without GTK, open the extracted folder and run `python3 -m symbiosis --data "$HOME/.local/share/symbiosis-migration-studio"`. Install optional readers and database drivers into the Python environment used by the application.

Linux runs standalone Studio. The two compiled 6.0 Windows consoles and .NET Framework worker integrations require the original Windows environment. Linux uses `$XDG_DATA_HOME/symbiosis-migration-studio` or the default `~/.local/share/symbiosis-migration-studio`.

## Android companion

Open [android](android) as a project in Android Studio with JDK 17, Gradle 8.9 and Android SDK 35. The project uses Android Gradle Plugin 8.7.3. It copies the Studio icon from the repository during the build. With a compatible Gradle installation, run the following in the project directory.

```sh
gradle :app:assembleDebug
```

The APK appears under `app/build/outputs/apk/debug/`. Android 8.0 or later and a current Android System WebView are required. For a release, use Android Studio's signed bundle wizard with a private signing key stored outside the repository. A build signed with a different test key requires removing the previous test application first. This clears its local settings.

Use the [pairing instructions](../README.md#android-pairing) on a trusted computer. Only one phone session is active at a time. The desktop performs the ERP reads, validation, model requests and scheduling. The companion depends on the desktop and USB tunnel. Revoke mobile access and remove the tunnel after use.

## Release review

After preparing all three versions, place the test APK in `Releases/02 Android/Symbiosis Migration Studio - USB Test.apk`. Run `python packaging/organize.py` from the checkout to create the bilingual local guide, an Android project ZIP and SHA-256 checksums. Extract the full project ZIP before opening `packaging/android` in Android Studio.

Test new builds with sample data in an isolated directory. Verify hashes after copying archives. Test the installer and uninstaller on a clean Windows profile, the GTK window on the target distribution and the signed Android app on a physical device before rolling out to users.
