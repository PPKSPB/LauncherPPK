[Русский](README.md) | **English**

# LauncherPPK

Lightweight desktop application and Windows system utility launcher for Windows 10/11, built with Python 3.8+ and Tkinter (tk + ttk). 100% standard library — zero third-party pip dependencies.

Current release: **v1.0.0-beta.5 (2026-12-25, v18 branch)**.

## Key Features

- Grid from **2×2 to 5×5** with Drag-and-Drop rearrangement of buttons between cells.
- **25 built-in Windows system utilities** with an "About this service" help dialog and a live hint in the assignment list:
  - Device Manager (`devmgmt.msc`)
  - Control Panel (`control.exe`)
  - Network Connections (`ncpa.cpl`)
  - Command Prompt (`cmd.exe`)
  - Registry Editor (`regedit.exe`)
  - Windows Search (`explorer.exe search-ms:`)
  - Startup Folder (`explorer.exe shell:startup`)
  - System Information (`msinfo32.exe`)
  - Task Manager (`taskmgr.exe`)
  - Services (`services.msc`)
  - Disk Management (`diskmgmt.msc`)
  - Event Viewer (`eventvwr.msc`)
  - About Windows (`winver.exe`)
  - Programs and Features (`appwiz.cpl`)
  - System Configuration (`msconfig.exe`)
  - Task Scheduler (`taskschd.msc`)
  - Resource Monitor (`resmon.exe`)
  - Disk Cleanup (`cleanmgr.exe`)
  - Power Options (`powercfg.cpl`)
  - Sound (`mmsys.cpl`)
  - System Restore (`rstrui.exe`)
  - Windows Defender Firewall (`wf.msc`)
  - User Accounts (`netplwiz.exe`)
  - System Properties (`sysdm.cpl`)
  - Display Settings (`ms-settings:display`)
- Launching programs, files and URLs with **UAC** (elevation) support.
- **3 themes** based on Forest-ttk-theme: "Default Windows" (`forest-light`), "Day" (custom `forest-day` theme), "Night" (`forest-dark`); modern controls `ttk.Button`, `Accent.TButton`, `ttk.Entry`, `ttk.Checkbutton`; separate accent colors for the UI and for icons/links (`icon_accent`).
- Multilingual UI: RU/EN plus up to **16 custom languages** via `localization.json`.
- Minimize to system **tray** and start with Windows (autostart).

## Installation & Run

### Option 1 — portable EXE (no Python required)

Download **LauncherPPK.exe** from the [Releases](../../releases) page and run it. No Python installation needed. On first launch, `config.json` and `localization.json` are created automatically next to the EXE.

### Option 2 — run from source

```
python main_v18.py
```

Requirements: Windows 10/11, Python 3.8+, standard library and tkinter only (no third-party pip packages).

## Project Structure

- `main_v18.py` — entry point, main application window (current v18 module branch)
- `core_v18.py` — business logic (no Tkinter)
- `dialogs_v18.py` — dialog windows
- `assets/launcher.ico` — application icon (window and system tray)
- `assets/themes/` — Forest-ttk-theme theme files (`forest-light.tcl`, `forest-day.tcl`, `forest-dark.tcl`) and the license text `LICENSE_Forest.txt`
- `LauncherPPK.spec` — PyInstaller build specification (single-file portable EXE)
- `config.json` — personal user settings file (not stored in the repository)

## What's New in v1.0.0-beta.5 (2026-12-25, v18 branch)

- **New interface based on Forest-ttk-theme**: three themes — "Default Windows" (`forest-light`), "Day" (custom `forest-day` theme, derived from forest-light and adapted for the project) and "Night" (`forest-dark`).
- **Modern ttk controls**: `ttk.Button` and accent `Accent.TButton` buttons, `ttk.Entry` input fields, `ttk.Checkbutton` checkboxes — a consistent look across all themes.
- **Separated accent colors**: a dedicated `icon_accent` color for icons and links, independent of the UI accent color — icons are no longer "repainted" to match the button accent.
- **Adaptive assignment dialog**: when the "URL" type is selected, the launch arguments and "Run as administrator" fields are hidden automatically (not applicable to URLs) and reappear when a file/program type is selected.
- Transition to modules `main_v18.py` / `core_v18.py` / `dialogs_v18.py`; the standalone EXE build now bundles the theme folder `assets/themes` (datas in `LauncherPPK.spec`).

## What's New in v1.0.0-beta.4 (2026-12-24)

- **PE-header-based launch split** (`_is_console_exe()` in `core_v17.py`): console applications (e.g. Far Manager) are launched with `CREATE_NEW_CONSOLE` — each gets its own console window; windowed GUI applications (Lesta Game Center / Chromium/CEF and others) are launched natively via `ShellExecuteW` without a stray console, exactly like launching from Windows Explorer.
- **Clean PyInstaller environment** (`_build_clean_env()`): child processes no longer inherit `_MEIPASS2`, `TCL_LIBRARY`, `TK_LIBRARY` or the `sys._MEIPASS` unpacking directories from `PATH` — GUI applications run without the launcher's polluted environment.
- **Persistent application icon cache** (`_persist_app_icon_path()`): in the compiled (frozen) mode the icon is copied from the PyInstaller temp folder to `%LOCALAPPDATA%\LauncherPPK\launcher.ico` and used from there — the system tray and windows no longer hold file handles inside the `_MEI*` temp folder on exit.

## What's New in v17 (v1.0.0-beta.3)

- Built-in Windows system services are launched through the trusted system Explorer — `explorer.exe` with the full path to the target file: this eliminates false positives from antivirus behavior screens when launching system utilities directly from the app.
- Automatic focus switch to an already-open service window instead of creating duplicates: window lookup by process and title (`_focus_existing_service_window()`), bringing windows to the front with restoring minimized ones, including elevated Taskmgr.exe and MMC windows, via `WM_SYSCOMMAND` / `SC_RESTORE`.
- UPX packing disabled in `LauncherPPK.spec` (`upx=False`) — fixes antivirus blocking of temporary DLLs; background cleanup of stale `_MEI*` temp folders from previous runs (`_cleanup_stale_mei_dirs()` in `main_v17.py`).
- Console applications (e.g. Far Manager) are launched with `CREATE_NEW_CONSOLE` — each gets its own console window; `.lnk` shortcuts are launched directly via `ShellExecuteW` — Windows preserves the window size, font and working directory ("Start in") set in the shortcut.
- Native Windows icons for `.exe`, `.lnk`, `.ico` files and folders are extracted via WinAPI (`ctypes` + `struct` + `zlib`, COM initialized without third-party libraries).
- Buttons flagged "Run as administrator" get a compact graphical 4-color UAC shield icon instead of text suffixes "[Admin]" / "[Адм.]".
- Standalone `LauncherPPK.exe` built via `LauncherPPK.spec` (PyInstaller, one file).

## Third-Party Components & Licenses

- **Forest-ttk-theme** (author: [rdbende](https://github.com/rdbende), **MIT** license) — theme files `forest-light.tcl` and `forest-dark.tcl`, plus the custom `forest-day.tcl` theme derived from forest-light. Used as data (`.tcl` files); no third-party pip packages are installed. The full license text is preserved in `assets/themes/LICENSE_Forest.txt`.