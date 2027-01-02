[![❤ Support the author (Boosty)](docs/donate_en.svg)](https://boosty.to/p_p_k)

# LauncherPPK

[Русский](README.md) · **English**

[![Version](https://img.shields.io/badge/version-1.0.0-2f6fed)](https://github.com/PPKSPB/LauncherPPK/releases)
[![Downloads](https://img.shields.io/github/downloads/PPKSPB/LauncherPPK/total?label=downloads&color=2ea44f)](https://github.com/PPKSPB/LauncherPPK/releases)
![Windows 10 & 11](https://img.shields.io/badge/Windows-10%20%7C%2011-0078d6)
![Python stdlib](https://img.shields.io/badge/Python-stdlib%20%C2%B7%20zero%20dependencies-3776ab)
![Languages](https://img.shields.io/badge/language-Russian%20%7C%20English-6f42c1)
![Last commit](https://img.shields.io/github/last-commit/PPKSPB/LauncherPPK?label=updated)
[![GitHub stars](https://img.shields.io/github/stars/PPKSPB/LauncherPPK?label=stars&style=social)](https://github.com/PPKSPB/LauncherPPK)

A compact and fast desktop launcher for Windows 10 and 11. Open 25 built-in Windows system utilities, your favorite programs, folders, files, and websites with a single click — without cluttering your desktop or taskbar. It runs fully offline on your computer: no installation, no ads, and no extra dependencies.

![LauncherPPK main window](docs/screenshots/main_en.png)

**⬇ [Download LauncherPPK.exe (latest version)](https://github.com/PPKSPB/LauncherPPK/releases/latest)** · [releases page with changelog](https://github.com/PPKSPB/LauncherPPK/releases)

## Features

- **Customizable tile grid** from `2×2` (4 buttons) to `5×5` (25 buttons) — the window size adjusts automatically.
- **25 built-in Windows utilities** — Device Manager, Control Panel, Registry, Task Scheduler, Event Viewer, Resource Monitor, Services, Network Connections, Display Settings, and more. No need to search for anything — everything is already inside.
- **Any programs, files, folders, and links** — pick an `.exe` or a file through Explorer, or paste a website URL.
- **Run as administrator** — programs and files can be launched with administrator privileges (a UAC shield appears on the tile), and command-line arguments can be passed to them.
- **Drag-and-Drop** — rearrange tiles right with the mouse: hold the left button and drag a tile to another cell.
- **Hover tooltips** — the status bar at the bottom instantly shows a description of a Windows utility or the full path to a program/link.
- **Three color themes** — standard light, a soft warm day (yellow) theme, and a dark night theme.
- **System tray icon and autostart** — minimize to the clock (when you click the close button or minimize the window), start with Windows, and single-instance protection.
- **Russian and English interface** — the language is detected automatically from your Windows settings; you can also switch it manually or add your own translation via `localization.json`.
- **Global hotkey** (default `Ctrl+Alt+Z`) — bring the launcher to the foreground from any window or minimize it with a single shortcut; the binding is keyboard-layout independent, and conflicts with already-occupied combinations are checked automatically when assigning.
- **Running program & service indicators** — round green dots on tiles show that a program or Windows utility is already running; clicking such a tile brings its open window to the front or minimizes it if the window is maximized.
- **Careful localization auto-update** — new built-in UI keys are seamlessly added to your `localization.json` when the launcher updates, while all of your custom translations are preserved untouched.
- **Settings backup** — export and import your entire configuration in a single file.

## Screenshots

![Assigning a button: pick a Windows utility, program, or link](docs/screenshots/assign_en.png)

![Dark theme and a 3×3 grid](docs/screenshots/dark_en.png)

![Settings menu and system tray mode](docs/screenshots/menu_en.png)

## Installation & Launch

LauncherPPK is a portable program — there is nothing to "install":

1. **Download** `LauncherPPK.exe` [from the latest release page](https://github.com/PPKSPB/LauncherPPK/releases/latest).
2. **Put the file in any folder you like** (for example, `C:\Programs` or on the Desktop) and launch it with a double click.
3. All set! On first launch, the `config.json` settings file is created automatically next to the program — all your buttons and settings are stored **next to the EXE**, so you can move the program together with its folder or carry it on a USB stick.

> **If Windows SmartScreen asks for confirmation:** the file was downloaded from the internet, so Windows protection may show the blue "Windows protected your PC" window. Click **"More info" → "Run anyway"** — this is normal for any fresh EXE downloaded from the web. The source code and change history are fully open in the repository.

## How to Use

- **Left mouse button (LMB)** — launch the assigned program, utility, file, or website.
- **Right mouse button (RMB)** — assign a target to a tile (Windows utility, program, file, or link) or reset it.
- **Hold LMB and drag** — swap tiles (drag-and-drop).
- **"Settings" menu** at the top of the window — grid size, color theme, language, tray mode, and autostart with Windows.

## 25 Built-in Windows Utilities

<details>
<summary>Show full list of built-in utilities</summary>

| Utility | Launch command |
|---|---|
| Device Manager | `devmgmt.msc` |
| Control Panel | `control.exe` |
| Network Connections | `ncpa.cpl` |
| Command Prompt | `cmd.exe` |
| Registry Editor | `regedit.exe` |
| Windows Search | `explorer.exe search-ms:` |
| Startup folder | `explorer.exe shell:startup` |
| System Information | `msinfo32.exe` |
| Task Manager | `taskmgr.exe` |
| Services | `services.msc` |
| Disk Management | `diskmgmt.msc` |
| Event Viewer | `eventvwr.msc` |
| About Windows | `winver.exe` |
| Programs and Features | `appwiz.cpl` |
| System Configuration | `msconfig.exe` |
| Task Scheduler | `taskschd.msc` |
| Resource Monitor | `resmon.exe` |
| Disk Cleanup | `cleanmgr.exe` |
| Power Options | `powercfg.cpl` |
| Sound | `mmsys.cpl` |
| System Restore | `rstrui.exe` |
| Windows Defender Firewall | `wf.msc` |
| User Accounts | `netplwiz.exe` |
| System Properties | `sysdm.cpl` |
| Display Settings | `ms-settings:display` |

Every utility has an "About this utility" help window (RMB on the tile → "About this utility") describing its capabilities.

</details>

## For Developers & Project Structure

Running from source (requires Python 3.8+, standard library and `tkinter` only — no third-party pip packages are used):

```
python main_v19.py
```

- `main_v19.py` — entry point, main application window (current v19 module branch)
- `core_v19.py` — business logic (the module does not use Tkinter)
- `dialogs_v19.py` — dialog windows
- `assets/launcher.ico` — external application icon (window and system tray)
- `assets/themes/` — Forest-ttk-theme files (`forest-light.tcl`, `forest-day.tcl`, `forest-dark.tcl`); the full license text of the third-party theme is preserved in `assets/themes/LICENSE_Forest.txt` (Forest-ttk-theme, author [rdbende](https://github.com/rdbende), MIT license)
- `docs/CHANGELOG.md` — full build-by-build change history
- `config.json` — personal user settings file (not stored in the repository)

Learn more about how the project is built: [PROJECT.md](PROJECT.md) · [SPEC.md](SPEC.md) · [docs/CHANGELOG.md](docs/CHANGELOG.md)

## Support the Project

LauncherPPK is a free, open-source project. If the launcher has been useful to you, you can support its author: donations go toward developing the project, testing on new Windows versions, and paying for the repository's hosting. Thank you in advance! ❤

**[https://boosty.to/p_p_k](https://boosty.to/p_p_k)**

[![❤ Support the author (Boosty)](docs/donate_en.svg)](https://boosty.to/p_p_k)