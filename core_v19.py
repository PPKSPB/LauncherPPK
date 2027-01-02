# -*- coding: utf-8 -*-
"""
LauncherPPK v19 — модуль ядра (core_v19.py), релиз 1.0.0.
Содержит модели данных, 25 встроенных служб Windows 10/11, темы оформления,
программную отрисовку иконок 18x18, миграцию и сохранение config.json,
а также запуск служб, локальных программ/файлов и URL.
Сборка 14.001: ядро системы локализации — встроенный эталонный словарь
BUILTIN_LOCALIZATIONS (ru / en), менеджер LocalizationManager, файл
localization.json с восстановлением по умолчанию (restore_default_localization()).
Сборка 14.002: расширенный набор ключей BUILTIN_LOCALIZATIONS для главного
окна, автодополнение недостающих встроенных ключей в загруженном
localization.json (_merge_missing_builtin_keys()), настраиваемые надписи
контекстного меню системного трея (SystemTrayIcon.set_menu_labels()).
Сборка 14.003: дополненные ключи диалога «Назначение кнопки»
(dlg.assign.*), локализованные названия встроенных утилит Windows
(service.*), локализованные подсказки UI_HINTS (hint.*) и хелперы
get_ui_hint_texts() / get_service_name() с резервным русским словарём.
Сборка 15.004: финальная полировка ветки v15 — повышение APP_VERSION
(изменения интерфейса отменены в сборке 15.006).
Сборка 15.005: UX-полировка выпадающего списка в диалоге «Назначение
кнопки» — живой футер с локализованным описанием службы
(get_service_description()) при наведении на пункт списка.
Сборка 15.006: финальная чистка UX — удалены кнопка «?» и контейнер
selector_row из диалога «Назначение кнопки» (справка «Об этой службе»
доступна в контекстном меню ПКМ); фон футера выпадающего списка —
btn_empty_bg для чёткого визуального отделения от строк в теме «Ночь».
Сборка 15.007: локализованные подсказки для пунктов «URL» и «Обзор»
ключи service_desc.url / service_desc.file в BUILTIN_LOCALIZATIONS —
живой футер выпадающего списка заполняется на всех 27 пунктах.
"""

import ctypes
import datetime
import json
import locale
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import tkinter as tk
import webbrowser
import winreg
import zlib
from typing import Any, Callable, Dict, List, Optional, Set, Tuple
from urllib.parse import urlparse

# Единые константы метаданных приложения
APP_NAME = "LauncherPPK"
APP_TITLE = APP_NAME  # оставлено для совместимости с main_v09
APP_VERSION = "1.0.0"
APP_BUILD = "22"
APP_RELEASE_DATE = "02.01.2027"
APP_AUTHOR = "Peter Porai-Koshits"
APP_SITE = "https://github.com/PPKSPB/LauncherPPK"
SUPPORT_URL = "https://boosty.to/p_p_k"
APP_LICENSE = "Условия лицензии уточняются"
CONFIG_FILENAME = "config.json"

# Относительный путь к внешней иконке приложения
APP_ICON_REL_PATH = os.path.join("assets", "launcher.ico")

# Сборка 17: относительный путь постоянной копии иконки в %LOCALAPPDATA%
# (или системном temp, если LOCALAPPDATA недоступен).
ICON_CACHE_REL_PATH = os.path.join("LauncherPPK", "launcher.ico")


def _get_icon_cache_path() -> str:
    """
    Сборка 17: путь к постоянной копии иконки в %LOCALAPPDATA%\\LauncherPPK
    (или tempfile.gettempdir(), если LOCALAPPDATA не задан).
    """
    base = os.environ.get("LOCALAPPDATA") or tempfile.gettempdir()
    return os.path.join(base, ICON_CACHE_REL_PATH)


def _persist_app_icon_path(source_path: str) -> str:
    """
    Сборка 17: в режиме PyInstaller --onefile копирует иконку из временной
    папки sys._MEIPASS в постоянный кэш %LOCALAPPDATA%\\LauncherPPK\\
    launcher.ico и возвращает постоянный путь. Копирование выполняется
    через shutil.copy2, если файл в кэше отсутствует или его размер
    отличается от исходного. При любой ошибке возвращается исходный путь.

    Это нужно, чтобы системный трей Windows и iconbitmap() не удерживали
    дескриптор внутри временной папки _MEI* PyInstaller при выходе из
    программы.
    """
    cache_path = _get_icon_cache_path()
    try:
        if os.path.isfile(cache_path):
            if os.path.getsize(cache_path) == os.path.getsize(source_path):
                return cache_path
        cache_dir = os.path.dirname(cache_path)
        os.makedirs(cache_dir, exist_ok=True)
        shutil.copy2(source_path, cache_path)
        return cache_path
    except Exception:
        # Кэш недоступен — безопасный откат на исходный путь из _MEIPASS.
        return source_path


def get_app_icon_path() -> Optional[str]:
    """
    Возвращает полный путь к внешней иконке assets/launcher.ico.

    Проверяет существование файла, ненулевой размер и корректный заголовок ICO.
    При любом несоответствии возвращает None — приложение продолжит работу
    со стандартной иконкой Tkinter. Путь ищется через get_resource_dir():
    sys._MEIPASS при сборке PyInstaller --onefile, иначе каталог приложения.

    Сборка 17: в frozen-режиме иконка копируется из sys._MEIPASS в постоянный
    кэш %LOCALAPPDATA%\\LauncherPPK\\launcher.ico (при отсутствии или
    отличающемся по размеру файле), и возвращается постоянный путь — трей и
    iconbitmap() больше не держат дескриптор во временной папке _MEI*.
    """
    icon_path = os.path.join(get_resource_dir(), APP_ICON_REL_PATH)
    if not os.path.isfile(icon_path):
        return None
    if os.path.getsize(icon_path) <= 0:
        return None
    try:
        with open(icon_path, "rb") as f:
            header = f.read(4)
    except OSError:
        return None
    if header != b"\x00\x00\x01\x00":
        return None
    # Сборка 17: в скомпилированном режиме отдаём постоянную копию из кэша.
    if getattr(sys, "frozen", False):
        icon_path = _persist_app_icon_path(icon_path)
    return str(icon_path)

MIN_GRID = 2
MAX_GRID = 5
DEFAULT_ROWS = 2
DEFAULT_COLS = 2

BUTTON_WIDTH = 188
BUTTON_HEIGHT = 38
ICON_SIZE = 18
UAC_ICON_SIZE = 14

# Максимальная длина пользовательского названия кнопки (символов)
MAX_BUTTON_LABEL_LEN = 48

# Порог длины названия (символов), после которого текст на кнопке
# с большой вероятностью будет сокращён с многоточием «…»
BUTTON_LABEL_WARN_LEN = 34

# Сборка 13.003–13.004: короткие подсказки для интерфейса.
# С сборки 13.004 периодически показываются бегущей строкой
# в верхней панели главного окна (модуль main).
UI_HINTS: Tuple[str, ...] = (
    "Перетащите кнопку зажатой ЛКМ на другую ячейку сетки, чтобы поменять их местами.",
    "ПКМ по кнопке — справка о службе, изменение или сброс её назначения.",
    "Размер сетки меняется от 2×2 до 5×5 — назначения кнопок сохраняются.",
    "Темы «Стандартная Windows», «День» и «Ночь» переключаются в меню «Опции ▾».",
    "Экспорт настроек сохраняет назначения кнопок в резервный файл.",
    "Импорт настроек загружает назначения кнопок из сохранённого файла.",
    "Esc во время перетаскивания отменяет операцию.",
)

# Типы слотов
KIND_EMPTY = "empty"
KIND_SERVICE = "service"
KIND_URL = "url"
KIND_FILE = "file"

# 25 встроенных системных служб Windows 10/11
SERVICES: List[Dict[str, Any]] = [
    {
        "id": "devmgmt",
        "name": "Диспетчер устройств",
        "cmd": "devmgmt.msc",
        "args": "",
        "admin": False,
        "icon": "chip",
    },
    {
        "id": "control",
        "name": "Панель управления",
        "cmd": "control.exe",
        "args": "",
        "admin": False,
        "icon": "sliders",
    },
    {
        "id": "ncpa",
        "name": "Сетевые подключения",
        "cmd": "ncpa.cpl",
        "args": "",
        "admin": False,
        "icon": "net",
    },
    {
        "id": "cmd",
        "name": "Командная строка",
        "cmd": "cmd.exe",
        "args": "",
        "admin": False,
        "icon": "terminal",
    },
    {
        "id": "regedit",
        "name": "Редактор реестра",
        "cmd": "regedit.exe",
        "args": "",
        "admin": True,
        "icon": "registry",
    },
    {
        "id": "search",
        "name": "Поиск Windows",
        "cmd": "explorer.exe",
        "args": "search-ms:",
        "admin": False,
        "icon": "search",
    },
    {
        "id": "startup",
        "name": "Папка автозагрузки",
        "cmd": "explorer.exe",
        "args": "shell:startup",
        "admin": False,
        "icon": "folder",
    },
    {
        "id": "msinfo",
        "name": "Сведения о системе",
        "cmd": "msinfo32.exe",
        "args": "",
        "admin": False,
        "icon": "info",
    },
    {
        "id": "taskmgr",
        "name": "Диспетчер задач",
        "cmd": "taskmgr.exe",
        "args": "",
        "admin": False,
        "icon": "chart",
    },
    {
        "id": "services",
        "name": "Службы Windows",
        "cmd": "services.msc",
        "args": "",
        "admin": False,
        "icon": "gear",
    },
    {
        "id": "diskmgmt",
        "name": "Управление дисками",
        "cmd": "diskmgmt.msc",
        "args": "",
        "admin": False,
        "icon": "disk",
    },
    {
        "id": "eventvwr",
        "name": "Просмотр событий",
        "cmd": "eventvwr.msc",
        "args": "",
        "admin": False,
        "icon": "log",
    },
    {
        "id": "winver",
        "name": "О версии Windows",
        "cmd": "winver.exe",
        "args": "",
        "admin": False,
        "icon": "win",
    },
    {
        "id": "appwiz",
        "name": "Программы и компоненты",
        "cmd": "appwiz.cpl",
        "args": "",
        "admin": False,
        "icon": "apps",
    },
    {
        "id": "msconfig",
        "name": "Конфигурация системы",
        "cmd": "msconfig.exe",
        "args": "",
        "admin": True,
        "icon": "msconfig",
    },
    {
        "id": "taskschd",
        "name": "Планировщик заданий",
        "cmd": "taskschd.msc",
        "args": "",
        "admin": False,
        "icon": "taskschd",
    },
    {
        "id": "resmon",
        "name": "Монитор ресурсов",
        "cmd": "resmon.exe",
        "args": "",
        "admin": False,
        "icon": "resmon",
    },
    {
        "id": "cleanmgr",
        "name": "Очистка диска",
        "cmd": "cleanmgr.exe",
        "args": "",
        "admin": False,
        "icon": "cleanmgr",
    },
    {
        "id": "powercfg",
        "name": "Электропитание",
        "cmd": "powercfg.cpl",
        "args": "",
        "admin": False,
        "icon": "power",
    },
    {
        "id": "mmsys",
        "name": "Устройства звука",
        "cmd": "mmsys.cpl",
        "args": "",
        "admin": False,
        "icon": "sound",
    },
    {
        "id": "rstrui",
        "name": "Восстановление системы",
        "cmd": "rstrui.exe",
        "args": "",
        "admin": False,
        "icon": "restore",
    },
    {
        "id": "firewall",
        "name": "Брандмауэр Windows",
        "cmd": "wf.msc",
        "args": "",
        "admin": False,
        "icon": "shield",
    },
    {
        "id": "netplwiz",
        "name": "Учётные записи",
        "cmd": "netplwiz.exe",
        "args": "",
        "admin": False,
        "icon": "users",
    },
    {
        "id": "sysdm",
        "name": "Свойства системы",
        "cmd": "sysdm.cpl",
        "args": "",
        "admin": False,
        "icon": "sysprops",
    },
    {
        "id": "desk",
        "name": "Параметры экрана",
        "cmd": "ms-settings:display",
        "args": "",
        "admin": False,
        "icon": "display",
    },
]

SERVICES_BY_ID: Dict[str, Dict[str, Any]] = {s["id"]: s for s in SERVICES}

# Маппинг устаревших идентификаторов из v02–v08 при миграции config.json
LEGACY_ID_MAP: Dict[str, str] = {
    "devmgmt": "devmgmt",
    "devmgmt.msc": "devmgmt",
    "control": "control",
    "control.exe": "control",
    "network": "ncpa",
    "ncpa": "ncpa",
    "ncpa.cpl": "ncpa",
    "cmd": "cmd",
    "cmd.exe": "cmd",
    "regedit": "regedit",
    "regedit.exe": "regedit",
    "search": "search",
    "search-ms:": "search",
    "startup": "startup",
    "shell:startup": "startup",
    "about": "msinfo",
    "msinfo": "msinfo",
    "msinfo32.exe": "msinfo",
    "ms-settings:about": "msinfo",
}

# Темы оформления
THEMES: Dict[str, Dict[str, str]] = {
    "windows": {
        "title": "Стандартная Windows",
        "ttk_theme": "forest-light",
        "bg": "#FFFFFF",
        "panel_bg": "#F3F3F3",
        "btn_bg": "#FFFFFF",
        "btn_hover": "#EBF5EF",
        "btn_active": "#D9ECE1",
        "btn_empty_bg": "#F7F7F7",
        "border": "#D0D0D0",
        "border_focus": "#217346",
        "fg": "#313131",
        "fg_muted": "#595959",
        "fg_disabled": "#8C8C8C",
        "fg_error": "#C42B1C",
        "accent": "#217346",
        "accent_fg": "#FFFFFF",
        "icon_accent": "#0078D7",
        "entry_bg": "#FFFFFF",
        "entry_disabled_bg": "#EEEEEE",
        "popup_bg": "#FFFFFF",
        "popup_hover": "#EBF5EF",
    },
    "day": {
        "title": "День",
        "ttk_theme": "forest-day",
        "bg": "#FFFDF4",
        "panel_bg": "#F5EED8",
        "btn_bg": "#FFFDF4",
        "btn_hover": "#FBF0D9",
        "btn_active": "#F4E2BE",
        "btn_empty_bg": "#F8F2DF",
        "border": "#D8CCA8",
        "border_focus": "#C97A16",
        "fg": "#2F2A1E",
        "fg_muted": "#5E5747",
        "fg_disabled": "#7A7260",
        "fg_error": "#B82A1E",
        "accent": "#C97A16",
        "accent_fg": "#FFFFFF",
        "icon_accent": "#C97A16",
        "entry_bg": "#FFFDF4",
        "entry_disabled_bg": "#F5EED8",
        "popup_bg": "#FFFDF4",
        "popup_hover": "#F5EED8",
    },
    "night": {
        "title": "Ночь",
        "ttk_theme": "forest-dark",
        "bg": "#313131",
        "panel_bg": "#282828",
        "btn_bg": "#3A3A3A",
        "btn_hover": "#444444",
        "btn_active": "#254A36",
        "btn_empty_bg": "#2B2B2B",
        "border": "#525252",
        "border_focus": "#217346",
        "fg": "#EEEEEE",
        "fg_muted": "#B5B5B5",
        # Сборка 18: fg_disabled осветлён (#7A7A7A → #9A9A9A) — на
        # тёмно-сером фоне кнопок forest-dark (#3A3A3A) старый цвет
        # был нечитаем, например у disabled-кнопки «Обзор...».
        "fg_disabled": "#9A9A9A",
        "fg_error": "#F27066",
        "accent": "#217346",
        "accent_fg": "#FFFFFF",
        "icon_accent": "#38B770",
        "entry_bg": "#292929",
        "entry_disabled_bg": "#242424",
        "popup_bg": "#383838",
        "popup_hover": "#254A36",
    },
}


def get_base_dir() -> str:
    """
    Возвращает каталог расположения исполняемого скрипта или EXE.

    Для EXE-сборки (sys.frozen) — каталог рядом с LauncherPPK.exe
    (os.path.realpath(sys.executable)), чтобы config.json,
    localization.json и резервные копии .bak создавались строго рядом
    с исполняемым файлом, а не во временной папке _MEIPASS.
    """
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.realpath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


def get_resource_dir() -> str:
    """
    Возвращает каталог встроенных ресурсов (Сборка 16.001).

    При сборке PyInstaller --onefile ресурсы (assets/launcher.ico)
    распаковываются во временный каталог sys._MEIPASS; при запуске
    из исходников возвращается каталог приложения (get_base_dir()).
    """
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        return meipass
    return get_base_dir()


def apply_ttk_theme(root, theme_key: str) -> str:
    """
    Применяет ttk-тему оформления к переданному окну (root).

    Определяет ttk-тему по ключу из THEMES (forest-light / forest-day /
    forest-dark). Если тема отсутствует среди встроенных в Tk, пытается
    загрузить её из assets/themes/<имя>.tcl рядом с приложением.
    Возвращает имя фактически применённой темы.
    """
    from tkinter import ttk

    theme_cfg = THEMES.get(theme_key, THEMES["windows"])
    ttk_name = theme_cfg.get("ttk_theme", "forest-light")

    style = ttk.Style(root)

    if ttk_name not in style.theme_names():
        tcl_path = os.path.join(
            get_resource_dir(), "assets", "themes", f"{ttk_name}.tcl"
        )
        if os.path.isfile(tcl_path):
            root.tk.call("source", tcl_path)

    try:
        style.theme_use(ttk_name)
    except Exception:
        # При ошибке оставляем текущую тему style.theme_use()
        pass

    # Производные стили
    style.configure(
        "Accent.TButton",
        foreground=theme_cfg["accent_fg"],
        font=("Segoe UI", 9),
    )
    style.configure("TButton", padding=(10, 4))

    # Сборка 18: явный маппинг цвета текста неактивных кнопок
    # (state="disabled", например «Обзор...» в AssignDialog) —
    # в тёмной теме forest-dark дефолтный disabled-цвет темы
    # был нечитаем на тёмно-сером фоне кнопки.
    style.map(
        "TButton",
        foreground=[("disabled", theme_cfg["fg_disabled"])],
    )
    style.map(
        "Accent.TButton",
        foreground=[("disabled", theme_cfg["fg_disabled"])],
    )
    style.configure(
        "TCheckbutton",
        background=theme_cfg["bg"],
        foreground=theme_cfg["fg"],
    )

    return style.theme_use()


# Сборка 14.004: папка программы (папка лаунчера) как константа —
# используется диалогами экспорта/импорта в качестве стартовой папки.
APP_DIR = get_base_dir()


def get_config_path() -> str:
    """Возвращает полный путь к config.json рядом с приложением."""
    return os.path.join(get_base_dir(), CONFIG_FILENAME)


def make_empty_slot() -> Dict[str, Any]:
    """Создаёт пустой слот кнопки."""
    return {
        "kind": KIND_EMPTY,
        "service_id": "",
        "target": "",
        "label": "",
        "args": "",
        "admin": False,
    }


def make_service_slot(
    service_id: str,
    label: Optional[str] = None,
    args: Optional[str] = None,
    admin: Optional[bool] = None,
) -> Dict[str, Any]:
    """Создаёт слот для одной из 18 встроенных системных служб."""
    svc = SERVICES_BY_ID.get(service_id)
    if not svc:
        return make_empty_slot()
    return {
        "kind": KIND_SERVICE,
        "service_id": svc["id"],
        "target": svc["cmd"],
        # Сборка 14.003: при отсутствии пользовательского названия label
        # сохраняется пустым — плитка отрисует локализованное имя утилиты
        # (ключ service.*) на активном языке.
        "label": (label.strip() if isinstance(label, str) and label.strip() else ""),
        "args": svc["args"] if args is None else str(args),
        "admin": bool(svc["admin"]) if admin is None else bool(admin),
    }


def make_url_slot(url: str, label: Optional[str] = None) -> Dict[str, Any]:
    """Создаёт слот для веб-ссылки (URL)."""
    clean_url = normalize_url(url)
    auto_label = derive_url_label(clean_url)
    return {
        "kind": KIND_URL,
        "service_id": "",
        "target": clean_url,
        "label": (label.strip() if isinstance(label, str) and label.strip() else auto_label),
        "args": "",
        "admin": False,
    }


def make_file_slot(
    filepath: str,
    label: Optional[str] = None,
    args: str = "",
    admin: bool = False,
) -> Dict[str, Any]:
    """Создаёт слот для локальной программы или файла."""
    clean_path = filepath.strip().strip('"')
    auto_label = derive_file_label(clean_path)
    return {
        "kind": KIND_FILE,
        "service_id": "",
        "target": clean_path,
        "label": (label.strip() if isinstance(label, str) and label.strip() else auto_label),
        "args": str(args or ""),
        "admin": bool(admin),
    }


def normalize_url(raw_url: str) -> str:
    """Нормализует URL, добавляя https:// при отсутствии схемы."""
    text = (raw_url or "").strip()
    if not text:
        return ""
    if "://" not in text:
        return "https://" + text
    return text


def derive_url_label(url: str) -> str:
    """Формирует читаемое название кнопки по умолчанию из URL."""
    norm = normalize_url(url)
    if not norm:
        return "Веб-ссылка"
    try:
        parsed = urlparse(norm)
        host = parsed.netloc or parsed.path
        if host.startswith("www."):
            host = host[4:]
        return host or norm
    except Exception:
        return norm


def derive_file_label(filepath: str) -> str:
    """Формирует читаемое название кнопки по умолчанию из имени файла."""
    clean = (filepath or "").strip().strip('"')
    if not clean:
        return "Программа"
    base = os.path.basename(clean)
    name, _ = os.path.splitext(base)
    return name or base or "Программа"


def _migrate_single_slot(raw: Any) -> Dict[str, Any]:
    """Приводит слот любого формата (v02–v08 или v09) к единой схеме v09."""
    if raw is None or raw == "":
        return make_empty_slot()

    # Старый формат, где слот хранился просто строкой service_id
    if isinstance(raw, str):
        mapped = LEGACY_ID_MAP.get(raw.strip(), raw.strip())
        if mapped in SERVICES_BY_ID:
            return make_service_slot(mapped)
        return make_empty_slot()

    if not isinstance(raw, dict):
        return make_empty_slot()

    kind = raw.get("kind", "")

    # Новый формат v09
    if kind == KIND_EMPTY:
        return make_empty_slot()
    if kind == KIND_SERVICE:
        sid = LEGACY_ID_MAP.get(str(raw.get("service_id", "")).strip(), str(raw.get("service_id", "")).strip())
        if sid not in SERVICES_BY_ID:
            return make_empty_slot()
        return make_service_slot(
            sid,
            label=raw.get("label"),
            args=raw.get("args"),
            admin=raw.get("admin"),
        )
    if kind == KIND_URL:
        target = str(raw.get("target", "")).strip()
        if not target:
            return make_empty_slot()
        return make_url_slot(target, label=raw.get("label"))
    if kind == KIND_FILE:
        target = str(raw.get("target", "")).strip()
        if not target:
            return make_empty_slot()
        return make_file_slot(
            target,
            label=raw.get("label"),
            args=str(raw.get("args", "")),
            admin=bool(raw.get("admin", False)),
        )

    # Формат v02–v08 (ключи вида id / service / service_id / name)
    legacy_key = (
        raw.get("service_id")
        or raw.get("id")
        or raw.get("service")
        or raw.get("cmd")
        or ""
    )
    legacy_str = str(legacy_key).strip()
    if not legacy_str:
        return make_empty_slot()

    mapped_id = LEGACY_ID_MAP.get(legacy_str, legacy_str)
    if mapped_id in SERVICES_BY_ID:
        custom_label = raw.get("label") or raw.get("name")
        return make_service_slot(
            mapped_id,
            label=custom_label if isinstance(custom_label, str) else None,
            args=raw.get("args"),
            admin=raw.get("admin"),
        )

    return make_empty_slot()


def _safe_optional_int(value: Any) -> Optional[int]:
    """Возвращает значение как int либо None; bool и некорректные типы не принимаются."""
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return value


def default_config() -> Dict[str, Any]:
    """Возвращает конфигурацию по умолчанию (сетка 2x2, стандартная тема)."""
    total = DEFAULT_ROWS * DEFAULT_COLS
    return {
        "version": APP_VERSION,
        "rows": DEFAULT_ROWS,
        "cols": DEFAULT_COLS,
        "theme": "windows",
        "slots": [make_empty_slot() for _ in range(total)],
        "minimize_to_tray": False,
        "remember_window_pos": False,
        "window_x": None,
        "window_y": None,
        "start_with_windows": False,
        "start_minimized": False,
        # Сборка 14.004: язык по умолчанию определяется по языку ОС
        "language": detect_system_language(),
        # v19: глобальная горячая клавиша вызова лаунчера (Ctrl+Alt+Z)
        "hotkey_enabled": True,
        # Битовая маска WinAPI: MOD_ALT (1) | MOD_CONTROL (2) = 3
        "hotkey_modifiers": 3,
        # Виртуальный код клавиши Z (0x5A = 90)
        "hotkey_vk": 90,
        "hotkey_label": "Ctrl+Alt+Z",
    }


def _backup_broken_config(cfg_path: str) -> Optional[str]:
    """
    Сборка 12.006: создаёт резервную копию повреждённого config.json.

    Если файл существует и не пустой, копирует его (shutil.copy2) в файл
    вида config.json.broken_YYYYMMDD_HHMMSS.bak в той же папке (при
    совпадении имени — config.json.bak). Возвращает полный путь к
    резервной копии или None, если файл пуст/отсутствует либо копирование
    завершилось ошибкой.
    """
    try:
        if not os.path.isfile(cfg_path) or os.path.getsize(cfg_path) <= 0:
            return None
        folder = os.path.dirname(os.path.abspath(cfg_path)) or "."
        base = os.path.basename(cfg_path)
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        backup_path = os.path.join(folder, f"{base}.broken_{stamp}.bak")
        if os.path.exists(backup_path):
            backup_path = os.path.join(folder, base + ".bak")
        shutil.copy2(cfg_path, backup_path)
        return backup_path
    except (OSError, shutil.Error):
        return None


def load_config(path: Optional[str] = None) -> Dict[str, Any]:
    """
    Загружает config.json и при необходимости мигрирует его до актуального формата.

    Сборка 12.006: расширенная диагностика ошибок конфигурации. Если файл не
    читается (OSError / UnicodeDecodeError), повреждён синтаксис JSON
    (json.JSONDecodeError) или корневой элемент не является объектом, перед
    сбросом на default_config() создаётся резервная копия повреждённого файла
    (_backup_broken_config()), а в cfg["_load_warning"] записывается понятное
    русское сообщение с причиной ошибки и именем сохранённой резервной копии.
    При некорректных размерах сетки (rows/cols вне 2..5) или неизвестной теме
    в cfg["_load_warning"] фиксируется краткая диагностическая заметка, если
    ранее предупреждения не было. Служебный ключ "_load_warning" сохраняется
    только в памяти и НИКОГДА не записывается на диск в save_config().
    """
    cfg_path = path or get_config_path()
    if not os.path.exists(cfg_path):
        cfg = default_config()
        save_config(cfg, cfg_path)
        return cfg

    def _fallback_cfg(warning_text: str) -> Dict[str, Any]:
        """Сбрасывает конфигурацию на значения по умолчанию с диагностикой."""
        fallback = default_config()
        fallback["_load_warning"] = warning_text
        save_config(fallback, cfg_path)
        return fallback

    def _backup_suffix() -> str:
        """Хвост сообщения о сохранении резервной копии повреждённого файла."""
        backup = _backup_broken_config(cfg_path)
        if backup:
            return f"\nРезервная копия повреждённого файла сохранена: {os.path.basename(backup)}"
        return "\nРезервную копию создать не удалось."

    try:
        with open(cfg_path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except json.JSONDecodeError as exc:
        return _fallback_cfg(
            "Файл config.json повреждён: некорректный синтаксис JSON "
            f"(строка {exc.lineno}, позиция {exc.colno}). "
            "Конфигурация сброшена на значения по умолчанию."
            + _backup_suffix()
        )
    except UnicodeDecodeError:
        return _fallback_cfg(
            "Файл config.json повреждён: неверная кодировка (ожидался UTF-8). "
            "Конфигурация сброшена на значения по умолчанию."
            + _backup_suffix()
        )
    except OSError as exc:
        return _fallback_cfg(
            f"Не удалось прочитать файл config.json:\n{exc} "
            "Конфигурация сброшена на значения по умолчанию."
            + _backup_suffix()
        )

    if not isinstance(data, dict):
        return _fallback_cfg(
            "Файл config.json повреждён: корневой элемент JSON не является "
            "объектом. Конфигурация сброшена на значения по умолчанию."
            + _backup_suffix()
        )

    cfg = _normalize_config_data(data)

    # Сборка 12.006: диагностические заметки о некорректных параметрах,
    # если критического предупреждения (повреждение файла) ещё нет.
    if "_load_warning" not in cfg:
        notes: List[str] = []
        raw_rows = data.get("rows", DEFAULT_ROWS)
        raw_cols = data.get("cols", DEFAULT_COLS)
        grid_invalid = (
            isinstance(raw_rows, bool) or not isinstance(raw_rows, int)
            or not (MIN_GRID <= raw_rows <= MAX_GRID)
            or isinstance(raw_cols, bool) or not isinstance(raw_cols, int)
            or not (MIN_GRID <= raw_cols <= MAX_GRID)
        )
        if grid_invalid:
            notes.append(
                f"Некорректный размер сетки в config.json (rows={raw_rows!r}, "
                f"cols={raw_cols!r}); размер сброшен на "
                f"{DEFAULT_ROWS}x{DEFAULT_COLS}."
            )
        raw_theme = data.get("theme", "windows")
        if raw_theme not in THEMES:
            notes.append(
                f"Неизвестная тема оформления «{raw_theme}» в config.json; "
                f"применена тема «{THEMES['windows']['title']}»."
            )
        if notes:
            cfg["_load_warning"] = "\n".join(notes)

    if data.get("version") != APP_VERSION:
        save_config(cfg, cfg_path)

    return cfg


def _normalize_config_data(data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Приводит словарь конфигурации к единой схеме v10 (без записи на диск).

    Содержит общую логику нормализации и обратной совместимости, которую
    используют load_config() и import_config_from_file(): размер сетки,
    тема, булевы флаги, позиция окна, автозапуск (с сбросом
    start_minimized в False при start_with_windows == False) и слоты
    с миграцией форматов v02–v08.
    """
    rows = data.get("rows", DEFAULT_ROWS)
    cols = data.get("cols", DEFAULT_COLS)
    if not isinstance(rows, int) or not (MIN_GRID <= rows <= MAX_GRID):
        rows = DEFAULT_ROWS
    if not isinstance(cols, int) or not (MIN_GRID <= cols <= MAX_GRID):
        cols = DEFAULT_COLS

    theme = data.get("theme", "windows")
    if theme not in THEMES:
        theme = "windows"

    minimize_to_tray = bool(data.get("minimize_to_tray", False))
    remember_window_pos = bool(data.get("remember_window_pos", False))
    window_x = _safe_optional_int(data.get("window_x"))
    window_y = _safe_optional_int(data.get("window_y"))
    start_with_windows = bool(data.get("start_with_windows", False))
    # Свёрнутый запуск возможен только вместе с автозапуском Windows
    start_minimized = bool(data.get("start_minimized", False)) and start_with_windows

    # Сборка 14.001: язык интерфейса. Валидация при загрузке конфига:
    # принимается только непустая строка.
    # Сборка 14.004: если валидного поля "language" нет (первый запуск),
    # язык по умолчанию определяется по языковым настройкам ОС
    # (detect_system_language()).
    language = data.get("language")
    if not isinstance(language, str) or not language.strip():
        language = detect_system_language()
    language = language.strip()

    # v19: глобальная горячая клавиша вызова лаунчера. В старом config.json
    # этих ключей может не быть — при невалидных значениях применяются
    # настройки по умолчанию из default_config().
    hotkey_enabled = bool(data.get("hotkey_enabled", True))
    raw_modifiers = data.get("hotkey_modifiers", 3)
    if (
        isinstance(raw_modifiers, bool)
        or not isinstance(raw_modifiers, int)
        or not (0 <= raw_modifiers <= 0xFFFF)
    ):
        hotkey_modifiers = 3
    else:
        hotkey_modifiers = raw_modifiers
    raw_vk = data.get("hotkey_vk", 90)
    if (
        isinstance(raw_vk, bool)
        or not isinstance(raw_vk, int)
        or not (0x01 <= raw_vk <= 0xFE)
    ):
        hotkey_vk = 90
    else:
        hotkey_vk = raw_vk
    hotkey_label = data.get("hotkey_label", "Ctrl+Alt+Z")
    if not isinstance(hotkey_label, str) or not hotkey_label.strip():
        hotkey_label = "Ctrl+Alt+Z"
    else:
        hotkey_label = hotkey_label.strip()

    raw_slots = data.get("slots", [])
    if not isinstance(raw_slots, list):
        raw_slots = []

    total = rows * cols
    migrated_slots: List[Dict[str, Any]] = []
    seen_services = set()

    for idx in range(total):
        if idx < len(raw_slots):
            slot = _migrate_single_slot(raw_slots[idx])
            if slot["kind"] == KIND_SERVICE:
                sid = slot["service_id"]
                if sid in seen_services:
                    slot = make_empty_slot()
                else:
                    seen_services.add(sid)
            migrated_slots.append(slot)
        else:
            migrated_slots.append(make_empty_slot())

    return {
        "version": APP_VERSION,
        "rows": rows,
        "cols": cols,
        "theme": theme,
        "slots": migrated_slots,
        "minimize_to_tray": minimize_to_tray,
        "remember_window_pos": remember_window_pos,
        "window_x": window_x,
        "window_y": window_y,
        "start_with_windows": start_with_windows,
        "start_minimized": start_minimized,
        "language": language,
        "hotkey_enabled": hotkey_enabled,
        "hotkey_modifiers": hotkey_modifiers,
        "hotkey_vk": hotkey_vk,
        "hotkey_label": hotkey_label,
    }


def save_config(cfg: Dict[str, Any], path: Optional[str] = None) -> None:
    """
    Атомарно сохраняет конфигурацию в config.json.

    Сборка 12.006: payload формируется только из явных ключей конфигурации,
    поэтому служебные ключи, начинающиеся с "_" (в частности
    "_load_warning" — диагностическое сообщение load_config()), НИКОГДА не
    попадают в сохраняемый JSON-файл.
    """
    cfg_path = path or get_config_path()
    tmp_path = cfg_path + ".tmp"
    payload = {
        "version": APP_VERSION,
        "rows": int(cfg.get("rows", DEFAULT_ROWS)),
        "cols": int(cfg.get("cols", DEFAULT_COLS)),
        "theme": cfg.get("theme", "windows") if cfg.get("theme") in THEMES else "windows",
        "slots": cfg.get("slots", []),
        "minimize_to_tray": bool(cfg.get("minimize_to_tray", False)),
        "remember_window_pos": bool(cfg.get("remember_window_pos", False)),
        "window_x": _safe_optional_int(cfg.get("window_x")),
        "window_y": _safe_optional_int(cfg.get("window_y")),
        "start_with_windows": bool(cfg.get("start_with_windows", False)),
        "start_minimized": bool(cfg.get("start_minimized", False))
        and bool(cfg.get("start_with_windows", False)),
        "language": cfg.get("language", DEFAULT_LANGUAGE)
        if isinstance(cfg.get("language"), str) and cfg.get("language").strip()
        else DEFAULT_LANGUAGE,
        # v19: глобальная горячая клавиша (значения по умолчанию —
        # как в default_config(): True, 3, 90, "Ctrl+Alt+Z")
        "hotkey_enabled": bool(cfg.get("hotkey_enabled", True)),
        "hotkey_modifiers": cfg.get("hotkey_modifiers", 3)
        if isinstance(cfg.get("hotkey_modifiers"), int)
        and not isinstance(cfg.get("hotkey_modifiers"), bool)
        and 0 <= cfg.get("hotkey_modifiers") <= 0xFFFF
        else 3,
        "hotkey_vk": cfg.get("hotkey_vk", 90)
        if isinstance(cfg.get("hotkey_vk"), int)
        and not isinstance(cfg.get("hotkey_vk"), bool)
        and 0x01 <= cfg.get("hotkey_vk") <= 0xFE
        else 90,
        "hotkey_label": cfg.get("hotkey_label", "Ctrl+Alt+Z")
        if isinstance(cfg.get("hotkey_label"), str)
        and cfg.get("hotkey_label").strip()
        else "Ctrl+Alt+Z",
    }
    try:
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
        os.replace(tmp_path, cfg_path)
    except Exception:
        if os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass


# ==================== Экспорт / импорт конфигурации ====================

def export_config_to_file(target_path: str, cfg: Dict[str, Any]) -> Tuple[bool, str]:
    """
    Экспортирует текущую конфигурацию в указанный JSON-файл (резервную копию).

    Файл сохраняется в UTF-8 с читаемым форматированием (indent=2).
    Возвращает (True, "") при успехе или (False, текст_ошибки) при исключении.
    """
    try:
        with open(target_path, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
        return True, ""
    except OSError as exc:
        return False, f"Не удалось сохранить файл:\n{exc}"
    except Exception as exc:
        return False, f"Ошибка экспорта настроек:\n{exc}"


def import_config_from_file(source_path: str) -> Tuple[Optional[Dict[str, Any]], str]:
    """
    Загружает конфигурацию из JSON-файла, созданного «Экспортом настроек...».

    Проверяет корректность JSON и обязательных структур (сетка rows/cols
    в диапазоне 2..5, список или словарь слотов slots / buttons), затем
    прогоняет данные через _normalize_config_data() — ту же нормализацию
    и обратную совместимость, что и load_config().

    Возвращает (нормализованный_cfg, "") при успехе или
    (None, понятное_сообщение_об_ошибке) при невалидных данных.
    """
    if not os.path.isfile(source_path):
        return None, "Файл не найден."

    try:
        with open(source_path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except json.JSONDecodeError:
        return None, "Файл повреждён: некорректный формат JSON."
    except UnicodeDecodeError:
        return None, "Файл повреждён: неверная кодировка (ожидался UTF-8)."
    except OSError as exc:
        return None, f"Не удалось прочитать файл:\n{exc}"

    if not isinstance(data, dict):
        return None, "Файл не является резервной копией настроек LauncherPPK (ожидался JSON-объект)."

    # Проверка размера сетки
    rows = data.get("rows")
    cols = data.get("cols")
    if isinstance(rows, bool) or not isinstance(rows, int) or not (MIN_GRID <= rows <= MAX_GRID):
        return None, "В файле отсутствует корректный размер сетки (rows: целое число от 2 до 5)."
    if isinstance(cols, bool) or not isinstance(cols, int) or not (MIN_GRID <= cols <= MAX_GRID):
        return None, "В файле отсутствует корректный размер сетки (cols: целое число от 2 до 5)."

    # Список слотов: ключ «slots» либо устаревший ключ «buttons» (список или словарь)
    raw_slots = data.get("slots", data.get("buttons"))
    if raw_slots is None:
        return None, "В файле отсутствуют назначения кнопок (slots / buttons)."
    if isinstance(raw_slots, dict):
        # Словарная форма («0», «1», ...): упорядочиваем ключи по числу
        try:
            ordered_keys = sorted(raw_slots.keys(), key=lambda k: int(k))
        except (TypeError, ValueError):
            return None, "Файл содержит повреждённые назначения кнопок (неверный формат ключей)."
        raw_slots = [raw_slots[k] for k in ordered_keys]
    if not isinstance(raw_slots, list):
        return None, "Файл содержит повреждённые назначения кнопок (ожидался список слотов)."

    # Нормализация, идентичная load_config()
    source = dict(data)
    source["slots"] = raw_slots
    return _normalize_config_data(source), ""


def get_assigned_service_ids(slots: List[Dict[str, Any]], exclude_index: Optional[int] = None) -> set:
    """Возвращает множество ID уже назначенных системных служб."""
    assigned = set()
    for idx, slot in enumerate(slots):
        if exclude_index is not None and idx == exclude_index:
            continue
        if isinstance(slot, dict) and slot.get("kind") == KIND_SERVICE:
            sid = slot.get("service_id")
            if sid:
                assigned.add(sid)
    return assigned


def resize_slots(
    old_slots: List[Dict[str, Any]],
    old_rows: int,
    old_cols: int,
    new_rows: int,
    new_cols: int,
) -> Tuple[List[Dict[str, Any]], int]:
    """
    Перестраивает список слотов при смене размера сетки (с сохранением координат r, c).
    Возвращает (новый_список_слотов, количество_потерянных_назначенных_кнопок).
    """
    new_slots = [make_empty_slot() for _ in range(new_rows * new_cols)]
    dropped = 0

    for r in range(old_rows):
        for c in range(old_cols):
            old_idx = r * old_cols + c
            slot = old_slots[old_idx] if old_idx < len(old_slots) else make_empty_slot()
            if r < new_rows and c < new_cols:
                new_idx = r * new_cols + c
                new_slots[new_idx] = slot
            else:
                if isinstance(slot, dict) and slot.get("kind") != KIND_EMPTY:
                    dropped += 1

    return new_slots, dropped


def _is_empty_slot(slot: Any) -> bool:
    """Возвращает True, если ячейка сетки считается пустой («+ Назначить»).

    Пустым является любой из вариантов: None, значение не-словарь или
    словарь с kind == KIND_EMPTY (именно такой создаёт make_empty_slot()
    при нормализации конфигурации).
    """
    if slot is None or not isinstance(slot, dict):
        return True
    return slot.get("kind", KIND_EMPTY) == KIND_EMPTY


def reorder_slots(
    slots: List[Optional[Dict[str, Any]]],
    source_idx: int,
    target_idx: int,
) -> List[Optional[Dict[str, Any]]]:
    """
    Сборка 13.003 (исправление): переставляет слоты по принципу «пятнашки».

    ЖЁСТКОЕ ПРАВИЛО: если целевая ячейка пуста (None или слот с
    kind == KIND_EMPTY, т. е. «+ Назначить»), перетаскиваемое назначение
    прямо встаёт в target_idx, source_idx становится None (освобождается),
    остальные ячейки НЕ сдвигаются — функция сразу возвращает результат.

    Сдвиг вправо/влево («пятнашки» до ближайшей пустой ячейки) выполняется
    ТОЛЬКО тогда, когда целевая ячейка уже занята.

    Параметры:
        slots      — список слотов (dict назначения или None для пустой ячейки);
        source_idx — индекс перетаскиваемого слота;
        target_idx — индекс целевой ячейки.

    Возвращает НОВЫЙ список той же длины; исходный список не мутируется.

    Валидация: при выходе индексов за границы, source_idx == target_idx или
    пустом source_idx возвращается копия list(slots) без изменений.

    Пустой ячейкой считается любое из значений: None, не-словарь или
    словарь с kind == KIND_EMPTY (см. _is_empty_slot()).

    Логика:
        а) Целевая ячейка пуста — назначение переносится в target_idx,
           source_idx становится None, остальные ячейки не сдвигаются.
        б) Целевая ячейка занята — сначала освобождается source_idx (оно
           автоматически становится кандидатом в пустые ячейки), затем:
           - при наличии пустой ячейки справа от target_idx (включая
             освободившийся source_idx, если source_idx > target_idx)
             элементы от target_idx до ближайшей пустой ячейки сдвигаются
             на 1 позицию вправо, всё, что правее пустой ячейки, не трогается;
           - иначе при наличии пустой ячейки левее target_idx (включая
             source_idx, если source_idx < target_idx) элементы сдвигаются
             на 1 позицию влево до этой пустой ячейки;
           - если пустых ячеек нет вовсе (сетка заполнена на 100%),
             выполняется обычная вставка со сдвигом: элемент извлекается
             из source_idx и вставляется в target_idx.
    """
    total = len(slots)

    # Валидация индексов и состояния исходной ячейки
    if not (isinstance(source_idx, int) and 0 <= source_idx < total):
        return list(slots)
    if not (isinstance(target_idx, int) and 0 <= target_idx < total):
        return list(slots)
    if source_idx == target_idx:
        return list(slots)
    if _is_empty_slot(slots[source_idx]):
        return list(slots)

    new_slots = list(slots)
    dragged = new_slots[source_idx]

    # ЖЁСТКОЕ ПРАВИЛО: целевая ячейка пуста («+ Назначить») — перетаскиваемое
    # назначение прямо встаёт в target_idx, исходная ячейка освобождается,
    # остальные ячейки НЕ сдвигаются; функция сразу возвращает результат
    if _is_empty_slot(new_slots[target_idx]):
        new_slots[target_idx] = dragged
        new_slots[source_idx] = None
        return new_slots

    # Целевая ячейка ЗАНЯТА: только теперь освобождаем исходную ячейку
    # (она автоматически становится кандидатом в пустую) и выполняем
    # сдвиг «пятнашками» до ближайшей пустой ячейки
    new_slots[source_idx] = None

    # Ищем ближайшую пустую ячейку справа от target_idx
    empty_idx = -1
    for i in range(target_idx + 1, total):
        if _is_empty_slot(new_slots[i]):
            empty_idx = i
            break

    if empty_idx != -1:
        # Сдвигаем элементы от target_idx до пустой ячейки на 1 вправо
        # (пустая ячейка заполняется, всё, что правее неё, не трогается)
        for i in range(empty_idx, target_idx, -1):
            new_slots[i] = new_slots[i - 1]
        new_slots[target_idx] = dragged
        return new_slots

    # Справа пустых ячеек нет — ищем ближайшую пустую левее target_idx
    for i in range(target_idx - 1, -1, -1):
        if _is_empty_slot(new_slots[i]):
            empty_idx = i
            break

    if empty_idx != -1:
        # Сдвигаем элементы от пустой ячейки до target_idx на 1 влево,
        # затем ставим перетаскиваемый элемент в target_idx
        for i in range(empty_idx, target_idx):
            new_slots[i] = new_slots[i + 1]
        new_slots[target_idx] = dragged
        return new_slots

    # Ветка для сетки, заполненной на 100%: обычная вставка со сдвигом.
    # (Достижима только при альтернативной политике валидации индексов.)
    result = [s for idx, s in enumerate(slots) if idx != source_idx]
    insert_at = target_idx if source_idx > target_idx else target_idx - 1
    insert_at = max(0, min(insert_at, len(result)))
    result.insert(insert_at, dragged)
    return result


def is_slot_target_available(slot: Dict[str, Any]) -> bool:
    """
    Проверяет доступность назначенного пути для слота типа «файл».

    Для слотов иных типов (пустой, служба, URL) всегда возвращает True.
    Для KIND_FILE проверяет существование локального пути с раскрытием
    переменных среды.UNC-сетевые пути (\\\\server\\share или //server/share)
    считаются доступными без вызова os.path.exists() — проверка сетевых
    путей может блокировать интерфейс на 20–30 секунд. Для системных команд
    без разделителей каталогов и буквы диска (например, "notepad.exe")
    дополнительно используется поиск по системному PATH через shutil.which().
    При ошибке ОС (OSError) возвращается True, чтобы не выдавать ложное
    предупреждение.
    """
    if not isinstance(slot, dict) or slot.get("kind") != KIND_FILE:
        return True

    target = str(slot.get("target", "")).strip().strip('"').strip("'")
    if not target:
        return False

    # Раскрытие переменных среды (%ProgramFiles%, %USERPROFILE% и т. п.)
    path = os.path.expandvars(target).strip().strip('"').strip("'")

    # Сетевые UNC-пути — быстрый возврат True без обращения к сети
    if path.startswith("\\\\") or path.startswith("//"):
        return True

    # Команда без разделителей каталогов и буквы диска (например,
    # "notepad.exe", "calc.exe") — ищем её также по системному PATH
    has_separator = ("\\" in path) or ("/" in path)
    has_drive = len(path) >= 2 and path[0].isalpha() and path[1] == ":"
    if not has_separator and not has_drive:
        return os.path.exists(path) or shutil.which(path) is not None

    try:
        return os.path.exists(path)
    except OSError:
        return True


def is_unc_path(raw_path: str) -> bool:
    """
    Сборка 12.005: определяет сетевой UNC-путь (\\\\server\\share или
    //server/share). Путь раскрывается через os.path.expandvars(),
    очищается от внешних кавычек и пробелов перед проверкой.
    """
    path = os.path.expandvars(str(raw_path)).strip().strip('"').strip("'")
    return path.startswith("\\\\") or path.startswith("//")


def check_unc_path_available(raw_path: str, timeout: float = 1.5) -> Optional[bool]:
    """
    Сборка 12.005: неблокирующая проверка доступности сетевого UNC-пути.

    os.path.exists(path) выполняется в отдельном daemon-потоке, результат
    ожидается через threading.Event.wait(timeout) — это исключает зависание
    интерфейса на 20–30 секунд при недоступном сетевом сервере.
    Возвращает:
        True  — путь доступен;
        False — путь не найден или ошибка ОС (OSError);
        None  — истёк таймаут ожидания (сеть не ответила).
    """
    path = os.path.expandvars(str(raw_path)).strip().strip('"').strip("'")
    result: Dict[str, Any] = {}
    done = threading.Event()

    def _worker() -> None:
        try:
            result["exists"] = os.path.exists(path)
        except OSError:
            result["exists"] = False
        finally:
            done.set()

    thread = threading.Thread(target=_worker, daemon=True)
    thread.start()
    if not done.wait(timeout):
        return None
    return bool(result.get("exists", False))


def validate_launch_args(args: str) -> Tuple[bool, str]:
    """
    Сборка 12.005: проверяет корректность строки аргументов запуска.

    Отсеивает незакрытые двойные кавычки и управляющие символы переноса
    строки / нулевой байт, которые ломают командную строку оболочки Windows.
    Возвращает (корректно, текст_ошибки_если_есть).
    """
    text = str(args or "")
    if text.count('"') % 2 != 0:
        return False, 'В аргументах запуска обнаружена незакрытая двойная кавычка (").'
    for bad_char in ("\r", "\n", "\x00"):
        if bad_char in text:
            return False, "Аргументы запуска содержат недопустимые символы переноса строки."
    return True, ""


# Сборка 21: кэш целей ярлыков .lnk (ключ: (путь, mtime файла)).
_LNK_TARGET_CACHE: Dict[Tuple[str, float], str] = {}

# Расширения целевых файлов ярлыка, распознаваемых при извлечении цели.
_LNK_TARGET_EXTS = (".exe", ".bat", ".cmd")


def _extract_target_from_lnk(lnk_path: str) -> str:
    """
    Сборка 21: читает бинарное содержимое ярлыка .lnk и извлекает из
    ASCII / UTF-16LE строк путь к целевому файлу .exe / .bat / .cmd.
    В приоритете полный путь с буквой диска или UNC-путь, иначе имя файла.
    Результат кэшируется по (путь, mtime). Возвращает os.path.basename(...)
    в нижнем регистре ('' — если цель не распознана).
    """
    cache_key = None
    try:
        mtime = os.stat(lnk_path).st_mtime
        cache_key = (lnk_path, mtime)
        if cache_key in _LNK_TARGET_CACHE:
            return _LNK_TARGET_CACHE[cache_key]
    except OSError:
        cache_key = None
    result = ""
    try:
        with open(lnk_path, "rb") as fh:
            data = fh.read()
        candidates = set()
        # ASCII-строки (печатные символы подряд).
        for match in re.findall(rb"[\x20-\x7e]{4,}", data):
            candidates.add(match.decode("ascii", "ignore"))
        # UTF-16LE-строки (печатный символ + нулевой байт подряд).
        for match in re.findall(rb"(?:[\x20-\x7e]\x00){4,}", data):
            candidates.add(match.decode("utf-16-le", "ignore"))
        # Сборка 22: приоритет .bat / .cmd над .exe — путь к значку
        # в ярлыке не должен перебивать .bat-скрипт.
        full_script = ""
        full_exe = ""
        fallback_script = ""
        fallback_exe = ""
        for text in candidates:
            name = text.strip().strip('"').strip("'")
            if "\\" not in name and "/" not in name:
                # Одиночные имена без каталога — только резервный вариант.
                base = name.lower()
                if base.endswith(_LNK_TARGET_EXTS):
                    if base.endswith((".bat", ".cmd")):
                        fallback_script = fallback_script or base
                    else:
                        fallback_exe = fallback_exe or base
                continue
            base = os.path.basename(name.replace("/", "\\")).lower()
            if not base.endswith(_LNK_TARGET_EXTS):
                continue
            is_script = base.endswith((".bat", ".cmd"))
            # Приоритет: полный путь с буквой диска или UNC-путь.
            if (
                re.match(r"^[A-Za-z]:\\", name)
                or name.startswith("\\\\")
                or name.startswith("//")
            ):
                if is_script:
                    full_script = full_script or base
                else:
                    full_exe = full_exe or base
                continue
            if is_script:
                fallback_script = fallback_script or base
            else:
                fallback_exe = fallback_exe or base
        result = full_script or full_exe or fallback_script or fallback_exe
    except OSError:
        result = ""
    if cache_key is not None:
        _LNK_TARGET_CACHE[cache_key] = result
    return result


def _extract_exe_from_lnk(lnk_path: str) -> str:
    """
    Сборка 20 (обёртка для обратной совместимости): возвращает имя цели
    ярлыка .lnk в нижнем регистре, если оно оканчивается на '.exe',
    иначе ''. Основная логика извлечения — в _extract_target_from_lnk().
    """
    target = _extract_target_from_lnk(lnk_path)
    if target.endswith(".exe"):
        return target
    return ""


def resolve_slot_process_names(slot: Dict[str, Any]) -> Set[str]:
    """
    Сборка 20: возвращает множество имён процессов (в нижнем регистре),
    соответствующих слоту кнопки, независимо от способа запуска
    (через LauncherPPK или вручную пользователем — Ctrl+Alt+Del, ярлык и т.д.).

    Для kind == KIND_FILE извлекает имя .exe из целевого пути напрямую
    либо из ярлыка .lnk; системные оболочки (explorer.exe, cmd.exe и др.)
    исключаются, чтобы их окна не считались окнами назначенной программы.

    Для kind == KIND_SERVICE сопоставляет имя процесса только с теми службами,
    у которых есть собственный .exe; для .msc/.cpl/cmd/search/startup/desk
    возвращает пустое множество — иначе один процесс mmc.exe или explorer.exe
    подсвечивал бы сразу все оснастки.
    """
    kind = slot.get("kind", KIND_EMPTY)
    if kind == KIND_FILE:
        target = str(slot.get("target", "")).strip()
        target = target.strip('"').strip("'")
        target = os.path.expandvars(target)
        if not target:
            return set()
        target_lower = target.lower()
        exe = ""
        if target_lower.endswith(".exe"):
            exe = os.path.basename(target).lower()
        elif target_lower.endswith(".lnk"):
            exe = _extract_exe_from_lnk(target)
        if not exe or exe in (
            "explorer.exe", "cmd.exe", "powershell.exe", "pwsh.exe",
            "conhost.exe", "rundll32.exe", "msiexec.exe", "launcherppk.exe",
        ):
            return set()
        return {exe}
    if kind == KIND_SERVICE:
        sid = str(slot.get("service_id", ""))
        svc = SERVICES_BY_ID.get(sid)
        if not svc:
            return set()
        # Службы с собственным исполняемым файлом; остальные (.msc / .cpl /
        # cmd / search / startup / desk) обрабатываются через заголовки окон
        # в _focus_existing_service_window, здесь намеренно исключены.
        exe_services = (
            "taskmgr", "msinfo", "regedit", "msconfig", "cleanmgr",
            "rstrui", "netplwiz", "winver", "resmon",
        )
        if sid not in exe_services:
            return set()
        if sid == "resmon":
            # Монитор ресурсов мог быть открыт из сводки производительности.
            return {"resmon.exe", "perfmon.exe"}
        return {os.path.basename(str(svc.get("cmd", ""))).lower()}
    return set()


def resolve_slot_script_tokens(slot: Dict[str, Any]) -> Set[str]:
    """
    Сборка 21: возвращает множество текстовых токенов скрипта для слота
    кнопки, если он назначен на пакетный файл (.bat / .cmd) или на ярлык
    .lnk с такой целью. Токены нужны для сопоставления с заголовками
    открытых консольных окон (get_running_script_tokens /
    _find_script_console_window).

    Для kind == KIND_FILE очищает target от кавычек и раскрывает переменные
    среды (os.path.expandvars); если цель — ярлык .lnk, берёт имя цели
    через _extract_target_from_lnk(), иначе os.path.basename(target).
    Если итоговое имя оканчивается на .bat или .cmd, возвращает
    {stem, base_name} (например, {"start-monitor", "start-monitor.bat"}),
    иначе пустое множество.
    """
    kind = slot.get("kind", KIND_EMPTY)
    if kind != KIND_FILE:
        return set()
    target = str(slot.get("target", "")).strip()
    target = target.strip('"').strip("'")
    target = os.path.expandvars(target)
    if not target:
        return set()
    target_lower = target.lower()
    if target_lower.endswith(".lnk"):
        base_name = _extract_target_from_lnk(target)
    else:
        base_name = os.path.basename(target).lower()
    if not base_name.endswith((".bat", ".cmd")):
        return set()
    stem = os.path.splitext(base_name)[0].strip().lower()
    if len(stem) >= 2:
        return {stem, base_name}
    return set()


# Сборка 21: процессы-хосты консольных окон Windows 10/11 (cmd, conhost,
# Windows Terminal, PowerShell / pwsh) — по ним распознаются окна скриптов.
_CONSOLE_HOST_PROCS = (
    "cmd.exe", "conhost.exe", "windowsterminal.exe",
    "powershell.exe", "pwsh.exe",
)
# Классы консольных окон: классический ConsoleWindowClass и хост Windows Terminal.
_CONSOLE_WINDOW_CLASSES = (
    "ConsoleWindowClass", "CASCADIA_HOSTING_WINDOW_CLASS",
)


def _collect_console_window_info(
    hwnd: int, user32, kernel32, wintypes_mod
) -> Tuple[str, str]:
    """
    Сборка 21: возвращает (proc_name, class_name) окна верхнего уровня.
    proc_name — имя процесса через OpenProcess +
    QueryFullProcessImageNameW (PROCESS_QUERY_LIMITED_INFORMATION 0x1000),
    class_name — класс окна через GetClassNameW. При ошибке поля пустые.
    """
    proc_name = ""
    class_name = ""
    try:
        pid = wintypes_mod.DWORD(0)
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value:
            handle = kernel32.OpenProcess(0x1000, False, pid.value)
            if handle:
                try:
                    path_buf = ctypes.create_unicode_buffer(260)
                    path_size = wintypes_mod.DWORD(260)
                    if kernel32.QueryFullProcessImageNameW(
                        handle, 0, path_buf, ctypes.byref(path_size)
                    ):
                        proc_name = os.path.basename(path_buf.value).lower()
                finally:
                    kernel32.CloseHandle(handle)
        class_buf = ctypes.create_unicode_buffer(256)
        user32.GetClassNameW(hwnd, class_buf, 256)
        class_name = class_buf.value
    except Exception:
        pass
    return proc_name, class_name


def _enum_visible_top_level_windows() -> List[Tuple[int, str]]:
    """
    Сборка 22: обход видимых окон верхнего уровня Windows, ограниченный
    только консольными окнами (процесс из _CONSOLE_HOST_PROCS либо класс
    ConsoleWindowClass / CASCADIA_HOSTING_WINDOW_CLASS). Фильтры:
    IsWindowVisible, отсутствие окна-владельца (GW_OWNER = 4),
    GetWindowTextLengthW > 0, pid != os.getpid() (исключаются собственные
    окна LauncherPPK). Возвращает список пар (hwnd, title_lower).

    На других ОС или при ошибке возвращается пустой список.
    """
    if os.name != "nt":
        return []
    results: List[Tuple[int, str]] = []
    try:
        from ctypes import wintypes

        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        own_pid = os.getpid()
        enum_proc_type = ctypes.WINFUNCTYPE(
            ctypes.c_bool, wintypes.HWND, wintypes.LPARAM
        )

        def _enum_proc(hwnd: int, lparam: int) -> bool:
            try:
                if not user32.IsWindowVisible(hwnd):
                    return True
                # Пропускаем окна-спутники с окном-владельцем (GW_OWNER = 4).
                if user32.GetWindow(hwnd, 4):
                    return True
                if user32.GetWindowTextLengthW(hwnd) == 0:
                    return True
                pid = wintypes.DWORD(0)
                user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                if pid.value == own_pid:
                    return True  # Пропускаем окна собственного процесса.
                proc_name, class_name = _collect_console_window_info(
                    hwnd, user32, kernel32, wintypes
                )
                if not (
                    proc_name in _CONSOLE_HOST_PROCS
                    or class_name in _CONSOLE_WINDOW_CLASSES
                ):
                    return True
                title_buf = ctypes.create_unicode_buffer(512)
                user32.GetWindowTextW(hwnd, title_buf, 512)
                title = title_buf.value.strip().lower()
                if title:
                    results.append((hwnd, title))
            except Exception:
                pass
            return True

        user32.EnumWindows(enum_proc_type(_enum_proc), 0)
    except Exception:
        return []
    return results


def get_running_script_tokens() -> Set[str]:
    """
    Сборка 22: собирает заголовки (в нижнем регистре) всех видимых открытых
    консольных окон Windows верхнего уровня. Окно считается консольным, если
    принадлежит процессу из _CONSOLE_HOST_PROCS или имеет класс
    ConsoleWindowClass / CASCADIA_HOSTING_WINDOW_CLASS (детерминированная
    проверка без эвристик по названиям слотов). На других ОС или при ошибке
    возвращает пустое множество.
    """
    return {title for _hwnd, title in _enum_visible_top_level_windows()}


def is_script_window_running(tokens: Set[str], console_titles: List[str]) -> bool:
    """
    Сборка 22: детерминированная проверка — возвращает True, если хотя бы
    один токен скрипта (stem / base_name файла .bat / .cmd из
    resolve_slot_script_tokens) встречается в заголовке одного из активных
    консольных окон (см. get_running_script_tokens). Эвристики по словам
    названия слота кнопки удалены.
    """
    if not tokens or not console_titles:
        return False
    for title in console_titles:
        title_lower = title.lower()
        if any(token in title_lower for token in tokens):
            return True
    return False


def _find_script_console_window(tokens: Set[str]) -> int:
    """
    Сборка 22: ищет видимое консольное окно верхнего уровня (процесс из
    _CONSOLE_HOST_PROCS либо класс ConsoleWindowClass /
    CASCADIA_HOSTING_WINDOW_CLASS), заголовок которого содержит один из
    токенов скрипта (stem / base_name файла .bat / .cmd). Возвращает
    HWND найденного окна либо 0. Эвристики по словам названия слота
    кнопки удалены.
    """
    if os.name != "nt" or not tokens:
        return 0
    found_hwnd = 0
    try:
        from ctypes import wintypes

        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        enum_proc_type = ctypes.WINFUNCTYPE(
            ctypes.c_bool, wintypes.HWND, wintypes.LPARAM
        )

        def _enum_proc(hwnd: int, lparam: int) -> bool:
            nonlocal found_hwnd
            try:
                if not user32.IsWindowVisible(hwnd):
                    return True
                # Пропускаем окна-спутники с окном-владельцем (GW_OWNER = 4).
                if user32.GetWindow(hwnd, 4):
                    return True
                if user32.GetWindowTextLengthW(hwnd) == 0:
                    return True
                proc_name, class_name = _collect_console_window_info(
                    hwnd, user32, kernel32, wintypes
                )
                is_console = (
                    proc_name in _CONSOLE_HOST_PROCS
                    or class_name in _CONSOLE_WINDOW_CLASSES
                )
                if not is_console:
                    return True
                title_buf = ctypes.create_unicode_buffer(512)
                user32.GetWindowTextW(hwnd, title_buf, 512)
                title = title_buf.value.strip().lower()
                if not title:
                    return True
                if any(tok in title for tok in tokens):
                    found_hwnd = hwnd
                    return False  # Останавливаем обход — окно найдено.
            except Exception:
                pass
            return True

        user32.EnumWindows(enum_proc_type(_enum_proc), 0)
    except Exception:
        return 0
    return found_hwnd


# Служебные .msc snap-in: окна рисует mmc.exe, различаем по заголовку.
_SERVICE_MSC_KEYWORDS = {
    "devmgmt": ("диспетчер устройств", "device manager"),
    "services": ("службы", "services"),
    "diskmgmt": ("управление дисками", "disk management"),
    "eventvwr": ("просмотр событий", "event viewer"),
    "taskschd": ("планировщик заданий", "task scheduler"),
    "firewall": ("брандмауэр", "firewall"),
}
# Апплеты control: окно принадлежит explorer.exe / control.exe,
# различаем только по заголовку окна.
_SERVICE_CPL_KEYWORDS = {
    "control": ("панель управления", "панели управления", "control panel"),
    "ncpa": ("сетевые подключения", "network connections"),
    "appwiz": ("программы и компоненты", "programs and features"),
    "powercfg": ("электропитание", "power options"),
    "mmsys": ("звук", "sound"),
    "sysdm": ("свойства системы", "system properties"),
}
# Службы с собственным исполняемым файлом.
_SERVICE_EXE_IDS = (
    "taskmgr", "msinfo", "regedit", "msconfig", "cleanmgr",
    "rstrui", "netplwiz", "winver", "resmon",
)


def get_running_process_names() -> Set[str]:
    """
    Сборка 20: собирает множество имён всех запущенных процессов Windows
    (в нижнем регистре) через WinAPI CreateToolhelp32Snapshot /
    Process32FirstW / Process32NextW. На других ОС или при ошибке
    возвращает пустое множество.
    """
    if os.name != "nt":
        return set()
    try:
        from ctypes import wintypes

        class PROCESSENTRY32W(ctypes.Structure):
            _fields_ = [
                ("dwSize", wintypes.DWORD),
                ("cntUsage", wintypes.DWORD),
                ("th32ProcessID", wintypes.DWORD),
                ("th32DefaultHeapID", ctypes.c_void_p),
                ("th32ModuleID", wintypes.DWORD),
                ("cntThreads", wintypes.DWORD),
                ("th32ParentProcessID", wintypes.DWORD),
                ("pcPriClassBase", wintypes.LONG),
                ("dwFlags", wintypes.DWORD),
                ("szExeFile", wintypes.WCHAR * 260),
            ]

        kernel32 = ctypes.windll.kernel32
        # TH32CS_SNAPPROCESS = 0x00000002, снимок всех процессов системы.
        snapshot = kernel32.CreateToolhelp32Snapshot(0x00000002, 0)
        if not snapshot or snapshot == -1:
            return set()
        names: Set[str] = set()
        try:
            entry = PROCESSENTRY32W()
            entry.dwSize = ctypes.sizeof(PROCESSENTRY32W)
            if kernel32.Process32FirstW(snapshot, ctypes.byref(entry)):
                while True:
                    name = entry.szExeFile.strip().lower()
                    if name:
                        names.add(name)
                    if not kernel32.Process32NextW(snapshot, ctypes.byref(entry)):
                        break
        finally:
            kernel32.CloseHandle(snapshot)
        return names
    except Exception:
        return set()


def get_running_service_ids(running_procs: Optional[Set[str]] = None) -> Set[str]:
    """
    Сборка 20: собирает множество service_id встроенных системных служб,
    которые считаются запущенными. Для exe-служб сопоставляет имена процессов,
    для .msc-служб — процесс mmc.exe + ключевые слова в заголовке окна,
    для .cpl-апплетов, cmd, автозагрузки и параметров экрана — заголовки окон
    верхнего уровня. При необходимости снимок процессов берётся через
    get_running_process_names(). Возвращает Set[str] активных service_id.
    """
    if running_procs is None:
        running_procs = get_running_process_names()
    active: Set[str] = set()

    # Exe-службы: сопоставление по имени процесса.
    for sid in _SERVICE_EXE_IDS:
        if sid == "resmon":
            # Монитор ресурсов мог быть открыт из сводки производительности.
            if running_procs & {"resmon.exe", "perfmon.exe"}:
                active.add("resmon")
        else:
            svc = SERVICES_BY_ID.get(sid)
            if not svc:
                continue
            if os.path.basename(str(svc.get("cmd", ""))).lower() in running_procs:
                active.add(sid)

    # Командная строка: отдельный признак по процессу cmd.exe.
    if "cmd.exe" in running_procs:
        active.add("cmd")

    # Оконные службы (.msc / .cpl / startup / desk) — по заголовкам окон.
    if os.name == "nt":
        try:
            from ctypes import wintypes
            user32 = ctypes.windll.user32
            kernel32 = ctypes.windll.kernel32

            enum_proc_type = ctypes.WINFUNCTYPE(
                ctypes.c_bool, wintypes.HWND, wintypes.LPARAM
            )

            def _enum_proc(hwnd: int, lparam: int) -> bool:
                try:
                    if not user32.IsWindowVisible(hwnd):
                        return True
                    # Пропускаем окна-спутники с окном-владельцем (GW_OWNER = 4).
                    if user32.GetWindow(hwnd, 4):
                        return True
                    if user32.GetWindowTextLengthW(hwnd) == 0:
                        return True
                    pid = wintypes.DWORD(0)
                    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                    proc_name = ""
                    title = ""
                    if pid.value:
                        # PROCESS_QUERY_LIMITED_INFORMATION (0x1000) — доступный
                        # без повышения прав доступ к процессам от админа.
                        handle = kernel32.OpenProcess(0x1000, False, pid.value)
                        if handle:
                            try:
                                path_buf = ctypes.create_unicode_buffer(260)
                                path_size = wintypes.DWORD(260)
                                if kernel32.QueryFullProcessImageNameW(
                                    handle, 0, path_buf, ctypes.byref(path_size)
                                ):
                                    proc_name = os.path.basename(
                                        path_buf.value
                                    ).lower()
                            finally:
                                kernel32.CloseHandle(handle)
                        title_buf = ctypes.create_unicode_buffer(512)
                        user32.GetWindowTextW(hwnd, title_buf, 512)
                        title = title_buf.value
                    title_lower = title.lower()
                    for sid, keywords in _SERVICE_MSC_KEYWORDS.items():
                        if (
                            proc_name == "mmc.exe"
                            and any(k in title_lower for k in keywords)
                        ):
                            active.add(sid)
                    for sid, keywords in _SERVICE_CPL_KEYWORDS.items():
                        if any(k in title_lower for k in keywords):
                            active.add(sid)
                    if proc_name == "explorer.exe" and any(
                        k in title_lower for k in ("автозагрузка", "startup")
                    ):
                        active.add("startup")
                    if proc_name in (
                        "applicationframehost.exe",
                        "systemsettings.exe",
                    ) and any(
                        k in title_lower
                        for k in ("дисплей", "экран", "display",
                                  "параметры", "settings")
                    ):
                        active.add("desk")
                except Exception:
                    pass
                return True

            user32.EnumWindows(enum_proc_type(_enum_proc), 0)
        except Exception:
            pass
    return active


def _focus_existing_app_window(
    exe_names: Set[str],
    target_path: str = "",
    script_tokens: Optional[Set[str]] = None,
) -> bool:
    """
    Сборка 20: по аналогии с _focus_existing_service_window ищет уже открытое
    окно приложения для kind == KIND_FILE и выводит его на передний план
    вместо создания дубликата. Перебирает видимые окна верхнего уровня без
    владельца, определяет полный путь процесса через OpenProcess +
    QueryFullProcessImageNameW и сопоставляет его с exe_names. Если target_path
    указывает на существующий .exe, сначала предпочитает точное совпадение
    полного пути, при его отсутствии фоллбэчит на совпадение по имени
    процесса. Сборка 21: если окно процесса не найдено и переданы токены
    скрипта (script_tokens), ищет открытое консольное окно по заголовку.
    Сборка 22: эвристики по словам названия слота кнопки удалены — поиск
    окна скрипта ведётся только по токенам stem / base_name файла .bat / .cmd.
    Возвращает True, если окно найдено и выведено на передний план.
    """
    if os.name != "nt" or not exe_names:
        return False
    try:
        from ctypes import wintypes
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32

        # Канонический путь целевого .exe для точного сопоставления.
        exact_norm = ""
        if target_path.lower().endswith(".exe") and os.path.isfile(target_path):
            exact_norm = os.path.normcase(os.path.abspath(target_path))

        # Собираем (hwnd, полный путь процесса) по видимым окнам верхнего уровня.
        windows: List[Tuple[int, str]] = []
        enum_proc_type = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)

        def _enum_proc(hwnd: int, lparam: int) -> bool:
            try:
                if not user32.IsWindowVisible(hwnd):
                    return True
                # Пропускаем окна-спутники с окном-владельцем (GW_OWNER = 4).
                if user32.GetWindow(hwnd, 4):
                    return True
                if user32.GetWindowTextLengthW(hwnd) == 0:
                    return True
                pid = wintypes.DWORD(0)
                user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                full_path = ""
                if pid.value:
                    # PROCESS_QUERY_LIMITED_INFORMATION (0x1000) — доступный без
                    # повышения прав доступ к процессам, запущенным от админа.
                    handle = kernel32.OpenProcess(0x1000, False, pid.value)
                    if handle:
                        try:
                            path_buf = ctypes.create_unicode_buffer(260)
                            path_size = wintypes.DWORD(260)
                            if kernel32.QueryFullProcessImageNameW(
                                handle, 0, path_buf, ctypes.byref(path_size)
                            ):
                                full_path = path_buf.value
                        finally:
                            kernel32.CloseHandle(handle)
                windows.append((hwnd, full_path))
            except Exception:
                pass
            return True

        user32.EnumWindows(enum_proc_type(_enum_proc), 0)

        # Первый проход: точное совпадение полного пути (если задано).
        if exact_norm:
            for hwnd, full_path in windows:
                if not full_path:
                    continue
                if os.path.basename(full_path).lower() not in exe_names:
                    continue
                if os.path.normcase(os.path.abspath(full_path)) == exact_norm:
                    if _toggle_or_bring_window(hwnd):
                        return True
        # Фоллбэк: совпадение по имени процесса из exe_names.
        for hwnd, full_path in windows:
            if not full_path:
                continue
            if os.path.basename(full_path).lower() in exe_names:
                if _toggle_or_bring_window(hwnd):
                    return True
        # Сборка 21: скрипты .bat / .cmd рисуют окно в консоли — если окно
        # процесса не найдено, ищем консольное окно по токенам скрипта.
        if script_tokens:
            script_hwnd = _find_script_console_window(script_tokens)
            if script_hwnd and _toggle_or_bring_window(script_hwnd):
                return True
        return False
    except Exception:
        return False


def _bring_window_to_front(hwnd: int) -> bool:
    """
    Сборка 17: выводит окно на передний план строго средствами WinAPI.
    Восстанавливает свёрнутое окно (SW_RESTORE) и дополнительно отправляет
    системную команду SC_RESTORE через WM_SYSCOMMAND — это заставляет
    развернуться сам процесс окна даже при ограничениях UIPI (процессы,
    запущенные с повышенными правами, например Taskmgr.exe / mmc.exe).
    Затем подключает поток текущего активного окна к потоку целевого
    через AttachThreadInput, поднимает окно на верх и делает его активным,
    затем отключает AttachThreadInput.
    """
    if not hwnd:
        return False
    try:
        user32 = ctypes.windll.user32
        if user32.IsIconic(hwnd):
            user32.ShowWindow(hwnd, 9)  # SW_RESTORE
            # Системная команда восстановления: надёжнее при ограничениях UIPI,
            # так как сообщение обрабатывает поток, владеющий окном.
            # WM_SYSCOMMAND = 0x0112, SC_RESTORE = 0xF120.
            user32.PostMessageW(hwnd, 0x0112, 0xF120, 0)
        foreground = user32.GetForegroundWindow()
        fg_thread = user32.GetWindowThreadProcessId(foreground, None)
        target_thread = user32.GetWindowThreadProcessId(hwnd, None)
        attached = False
        if fg_thread and target_thread and fg_thread != target_thread:
            attached = bool(user32.AttachThreadInput(fg_thread, target_thread, True))
        user32.BringWindowToTop(hwnd)
        user32.SetForegroundWindow(hwnd)
        if attached:
            user32.AttachThreadInput(fg_thread, target_thread, False)
        return True
    except Exception:
        return False


# Сборка 20: HWND окна, выведенного на передний план последним кликом по
# плитке LauncherPPK. Повторный клик по тому же окну сворачивает его
# (переключение «окно ↔ LauncherPPK» вместо простого поднятия окна).
_LAST_FOCUSED_HWND: int = 0

# Системные оверлеи Windows 10/11 — пропускаются при обходе Z-порядка,
# чтобы не принимать их за «чужое окно под LauncherPPK».
_WINDOW_OVERLAY_PROCS = (
    "textinputhost.exe",
    "shellexperiencehost.exe",
    "searchhost.exe",
    "startmenuexperiencehost.exe",
    "lockapp.exe",
)


def _is_window_topmost_behind_launcher(hwnd: int) -> bool:
    """
    Сборка 20: определяет, находится ли целевое окно сразу под LauncherPPK —
    то есть является первым чужим видимым окном верхнего уровня в Z-порядке
    (окно было активным прямо перед кликом по плитке LauncherPPK).

    Дополнительно учитывает окно, выведенное на передний план последним
    (_LAST_FOCUSED_HWND), и пропускает скрытые cloaked UWP-окна и системные
    оверлеи Windows 10/11 при обходе Z-порядка.

    Возвращает True, если окно сворачивать; False — если окно свёрнуто
    (его надо развернуть), само активное (foreground) или под ним находится
    другое чужое окно.
    """
    if not hwnd:
        return False
    try:
        from ctypes import wintypes
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        # Окно свёрнуто — его надо развернуть, а не сворачивать.
        if user32.IsIconic(hwnd):
            return False
        if hwnd == _LAST_FOCUSED_HWND or user32.GetForegroundWindow() == hwnd:
            return True
        # Обход Z-порядка сверху вниз (GW_HWNDNEXT = 2).
        cur = user32.GetTopWindow(None)
        while cur:
            try:
                # WS_EX_TOOLWINDOW (0x80) — всплывающие системные панели,
                # тулбары и плавающие виджеты — пропускаем их.
                ex_style = user32.GetWindowLongW(cur, -20)  # GWL_EXSTYLE
                if ex_style & 0x00000080:
                    cur = user32.GetWindow(cur, 2)
                    continue
                # Окна с пустыми/нулевыми размерами — невидимые технические
                # окна, которые не должны мешать определению верхнего
                # видимого окна пользователя.
                rect = wintypes.RECT()
                if user32.GetWindowRect(cur, ctypes.byref(rect)):
                    if (
                        rect.right - rect.left <= 0
                        or rect.bottom - rect.top <= 0
                    ):
                        cur = user32.GetWindow(cur, 2)
                        continue
                # Пропускаем невидимые окна, окна с владельцем (GW_OWNER = 4),
                # окна без заголовка и окна собственного процесса (сам
                # LauncherPPK получил фокус в момент клика по плитке).
                if (
                    user32.IsWindowVisible(cur)
                    and not user32.GetWindow(cur, 4)
                    and user32.GetWindowTextLengthW(cur) > 0
                ):
                    # DWMWA_CLOAKED = 14: скрытое системное UWP-окно
                    # Windows 10/11 — пропускаем его.
                    cloaked = wintypes.DWORD(0)
                    try:
                        ctypes.windll.dwmapi.DwmGetWindowAttribute(
                            cur, 14, ctypes.byref(cloaked), ctypes.sizeof(cloaked)
                        )
                    except Exception:
                        cloaked.value = 0
                    if cloaked.value == 0:
                        pid = wintypes.DWORD(0)
                        user32.GetWindowThreadProcessId(cur, ctypes.byref(pid))
                        if pid.value != os.getpid():
                            # Пропускаем системные оверлеи по имени процесса.
                            proc_name = ""
                            # PROCESS_QUERY_LIMITED_INFORMATION (0x1000) —
                            # доступный без повышения прав к процессам,
                            # запущенным от админа.
                            handle = kernel32.OpenProcess(0x1000, False, pid.value)
                            if handle:
                                try:
                                    path_buf = ctypes.create_unicode_buffer(260)
                                    path_size = wintypes.DWORD(260)
                                    if kernel32.QueryFullProcessImageNameW(
                                        handle, 0, path_buf, ctypes.byref(path_size)
                                    ):
                                        proc_name = os.path.basename(
                                            path_buf.value
                                        ).lower()
                                finally:
                                    kernel32.CloseHandle(handle)
                            if proc_name not in _WINDOW_OVERLAY_PROCS:
                                # Первое чужое видимое окно верхнего уровня.
                                return cur == hwnd
            except Exception:
                pass
            cur = user32.GetWindow(cur, 2)  # GW_HWNDNEXT
        return False
    except Exception:
        return False


def _toggle_or_bring_window(hwnd: int) -> bool:
    """
    Сборка 20: клик по плитке с уже запущенным процессом.

    Если целевое окно находится сразу под LauncherPPK (первое чужое окно
    в Z-порядке) или было выведено на передний план последним кликом
    (_LAST_FOCUSED_HWND) — сворачивает его (SW_MINIMIZE = 6 + WM_SYSCOMMAND /
    SC_MINIMIZE), чтобы пользователь вернулся к LauncherPPK. Иначе выводит
    окно на передний план через _bring_window_to_front() и запоминает его.
    Возвращает True при успехе обоих сценариев.
    """
    global _LAST_FOCUSED_HWND
    if not hwnd:
        return False
    if _is_window_topmost_behind_launcher(hwnd):
        user32 = ctypes.windll.user32
        user32.ShowWindow(hwnd, 6)  # SW_MINIMIZE
        # Системная команда сворачивания: надёжнее при ограничениях UIPI,
        # работает даже для окон с повышенными правами UAC (обрабатывается
        # потоком, владеющим окном). WM_SYSCOMMAND = 0x0112, SC_MINIMIZE = 0xF020.
        user32.PostMessageW(hwnd, 0x0112, 0xF020, 0)
        _LAST_FOCUSED_HWND = 0
        return True
    ok = _bring_window_to_front(hwnd)
    if ok:
        _LAST_FOCUSED_HWND = hwnd
    return ok


def _focus_existing_service_window(service_id: str, target: str) -> bool:
    """
    Сборка 17: ищет уже открытое окно встроенной системной службы и выводит
    его на передний план вместо создания дубликата.

    Для командной строки, поиска, папки автозагрузки и параметров UWP
    (cmd / search / startup / desk) всегда возвращает False — для них
    корректнее стандартный сценарий запуска. Иначе перебирает видимые окна
    верхнего уровня, определяет исполняемый файл процесса окна и сопоставляет
    его со службой:
        - .exe-службы — по имени процесса (для resmon также perfmon.exe);
        - .msc-службы — процесс mmc.exe + ключевая подстрока в заголовке;
        - .cpl-службы (и control.exe) — ключевая подстрока в заголовке,
          так как их окна принадлежат explorer.exe / control.exe.
    Возвращает True, если окно найдено и выведено на передний план.
    """
    if os.name != "nt":
        return False
    if service_id in ("cmd", "search", "startup", "desk"):
        return False
    try:
        from ctypes import wintypes
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32

        # Словари сопоставления вынесены на уровень модуля и общие с
        # get_running_service_ids: _SERVICE_MSC_KEYWORDS,
        # _SERVICE_CPL_KEYWORDS, _SERVICE_EXE_IDS.
        # Собираем (hwnd, proc_name, title) по всем видимым окнам верхнего уровня.
        windows: List[Tuple[int, str, str]] = []
        enum_proc_type = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)

        def _enum_proc(hwnd: int, lparam: int) -> bool:
            try:
                if not user32.IsWindowVisible(hwnd):
                    return True
                # Пропускаем дочерние/вспомогательные окна-спутники с окном-
                # владельцем (GW_OWNER = 4), чтобы не цеплять скрытые или
                # вспомогательные окна вместо главного окна службы.
                if user32.GetWindow(hwnd, 4):
                    return True
                if user32.GetWindowTextLengthW(hwnd) == 0:
                    return True
                pid = wintypes.DWORD(0)
                user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                proc_name = ""
                title = ""
                if pid.value:
                    # PROCESS_QUERY_LIMITED_INFORMATION (0x1000) — доступный без
                    # повышения прав доступ к процессам, запущенным от админа.
                    handle = kernel32.OpenProcess(0x1000, False, pid.value)
                    if handle:
                        try:
                            path_buf = ctypes.create_unicode_buffer(260)
                            path_size = wintypes.DWORD(260)
                            if kernel32.QueryFullProcessImageNameW(
                                handle, 0, path_buf, ctypes.byref(path_size)
                            ):
                                proc_name = os.path.basename(path_buf.value).lower()
                        finally:
                            kernel32.CloseHandle(handle)
                    title_buf = ctypes.create_unicode_buffer(512)
                    user32.GetWindowTextW(hwnd, title_buf, 512)
                    title = title_buf.value
                windows.append((hwnd, proc_name, title))
            except Exception:
                pass
            return True

        user32.EnumWindows(enum_proc_type(_enum_proc), 0)

        # Сопоставляем окна со службой и выводим первое совпадение на передний план.
        target_base = os.path.basename(target).lower()
        for hwnd, proc_name, title in windows:
            title_lower = title.lower()
            if service_id in _SERVICE_EXE_IDS:
                if service_id == "resmon":
                    # Монитор ресурсов мог быть открыт из сводки производительности.
                    matched = proc_name in ("resmon.exe", "perfmon.exe")
                else:
                    matched = bool(proc_name) and proc_name == target_base
            elif service_id in _SERVICE_MSC_KEYWORDS:
                keywords = _SERVICE_MSC_KEYWORDS[service_id]
                matched = (
                    proc_name == "mmc.exe"
                    and any(key in title_lower for key in keywords)
                )
            elif service_id in _SERVICE_CPL_KEYWORDS:
                keywords = _SERVICE_CPL_KEYWORDS[service_id]
                matched = any(key in title_lower for key in keywords)
            else:
                matched = False
            if matched and _toggle_or_bring_window(hwnd):
                return True
        return False
    except Exception:
        return False


def launch_slot(slot: Dict[str, Any]) -> Tuple[bool, str]:
    """
    Запускает действие назначенной кнопки.
    Возвращает (успех, текст_ошибки_если_есть).
    """
    if not isinstance(slot, dict):
        return False, "Некорректные данные кнопки."

    kind = slot.get("kind", KIND_EMPTY)
    if kind == KIND_EMPTY:
        return False, "Кнопка не назначена."

    if kind == KIND_URL:
        url = normalize_url(str(slot.get("target", "")))
        if not url:
            return False, "Не указан URL для запуска."
        try:
            webbrowser.open(url, new=2)
            return True, ""
        except Exception as exc:
            return False, f"Не удалось открыть ссылку:\n{exc}"

    if kind == KIND_SERVICE:
        sid = str(slot.get("service_id", ""))
        svc = SERVICES_BY_ID.get(sid)
        if not svc:
            return False, "Неизвестная системная служба."
        target = svc["cmd"]
        args = str(slot.get("args", "")).strip()
        run_admin = bool(slot.get("admin", False))
        # Сборка 17: при повторном нажатии сначала ищем уже открытое окно
        # службы и выводим его на передний план, чтобы не плодить дубликаты
        # (исключение — cmd / search / startup / desk, см. _focus_existing_service_window).
        if _focus_existing_service_window(sid, target):
            return True, ""
        # Сборка 17: системные службы запускаем через доверенный Проводник
        # (explorer.exe), чтобы поведенческая защита антивирусов (360 Total
        # Security и др.) не считала запуск taskmgr/resmon/devmgmt и прочих
        # служб попыткой родителя LauncherPPK.exe их «перехватить».
        return _execute_command(target, args, run_admin=run_admin, via_explorer=True)

    if kind == KIND_FILE:
        target = str(slot.get("target", "")).strip()
        if not target:
            return False, "Не указан путь к программе или файлу."
        args = str(slot.get("args", "")).strip()
        run_admin = bool(slot.get("admin", False))
        # Сборка 20: при обычном открытии программы (без спец-аргументов)
        # сначала ищем уже запущенный её процесс — независимо от способа
        # запуска (через LauncherPPK или вручную пользователем) — и выводим
        # окно на передний план, чтобы не плодить дубликаты.
        if not args:
            exe_names = resolve_slot_process_names(slot)
            # Сборка 21: токены скриптов (.bat / .cmd) для сопоставления
            # с заголовками открытых консольных окон.
            script_tokens = resolve_slot_script_tokens(slot)
            if exe_names and _focus_existing_app_window(
                exe_names, target.strip().strip('"').strip("'"),
                script_tokens=script_tokens,
            ):
                return True, ""
            # Сборка 21: для скриптов .bat / .cmd имя процесса окна — cmd.exe
            # / conhost.exe, поэтому дубликат ищется по заголовку консоли.
            if script_tokens:
                script_hwnd = _find_script_console_window(script_tokens)
                if script_hwnd and _toggle_or_bring_window(script_hwnd):
                    return True, ""
        return _execute_command(target, args, run_admin)

    return False, "Неподдерживаемый тип назначения."


def _windows_launch_error_message(code: int, target: str) -> str:
    """
    Сборка 12.005: понятные русские сообщения для кодов ошибок запуска
    Windows (ShellExecuteW / CreateProcess).
    """
    if code == 2:
        return f"Файл или команда не найдены:\n{target}"
    if code == 3:
        return f"Путь не найден:\n{target}"
    if code == 5:
        return "Отказано в доступе при запуске."
    if code == 31:
        return f"Не найдено приложение для открытия файла:\n{target}"
    if code in (53, 67, 1231):
        return (
            "Сетевой путь или имя сетевого ресурса не найдены.\n"
            f"Проверьте подключение к сети и адрес:\n{target}"
        )
    return f"Ошибка запуска Windows (код {code}):\n{target}"


def _is_console_exe(exe_path: str) -> bool:
    """
    Сборка 17: определяет по PE-заголовку, является ли exe консольным
    приложением (Subsystem == 3, IMAGE_SUBSYSTEM_WINDOWS_CUI). Оконные GUI-
    приложения (Chromium/CEF и т.п.) возвращают False и запускаются через
    ShellExecuteW. При любой ошибке чтения возвращает False (безопасный
    fallback — штатный ShellExecuteW).
    """
    try:
        with open(exe_path, "rb") as fh:
            dos_hdr = fh.read(64)
            if len(dos_hdr) < 64 or dos_hdr[:2] != b"MZ":
                return False
            e_lfanew = struct.unpack_from("<I", dos_hdr, 0x3C)[0]
            fh.seek(e_lfanew)
            pe_hdr = fh.read(24 + 68 + 2)
            if len(pe_hdr) < 24 or pe_hdr[:4] != b"PE\x00\x00":
                return False
            # Optional header: magic в первых 2 байтах (0x10B — PE32, 0x20B — PE32+)
            magic = struct.unpack_from("<H", pe_hdr, 24)[0]
            if magic not in (0x10B, 0x20B):
                return False
            # Subsystem — 2-байтовое поле Optional header по смещению 68
            subsystem = struct.unpack_from("<H", pe_hdr, 24 + 68)[0]
            return subsystem == 3
    except Exception:
        return False


def _build_clean_env() -> Dict[str, str]:
    """
    Сборка 17: чистое окружение для дочерних процессов — удаляет следы
    PyInstaller (_MEIPASS2, TCL_LIBRARY, TK_LIBRARY и каталоги временной
    распаковки sys._MEIPASS из PATH), чтобы GUI-приложения не наследовали
    переменные окружения лаунчера.
    """
    env = os.environ.copy()
    if getattr(sys, "frozen", False):
        for key in ("_MEIPASS2", "TCL_LIBRARY", "TK_LIBRARY"):
            env.pop(key, None)
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            meipass_norm = os.path.normcase(os.path.normpath(meipass))
            path_val = env.get("PATH", "")
            kept = [
                part for part in path_val.split(os.pathsep)
                if part and os.path.normcase(os.path.normpath(part)) != meipass_norm
            ]
            env["PATH"] = os.pathsep.join(kept)
    return env


def _execute_command(target: str, args: str = "", run_admin: bool = False, via_explorer: bool = False) -> Tuple[bool, str]:
    """Выполняет системную команду или локальный файл в Windows."""
    # Сборка 17: исходный путь до подмены .cpl на control.exe — его открывает
    # Проводник, который нативно понимает .exe, .msc и .cpl.
    orig_target = os.path.expandvars(target).strip()
    expanded_target = os.path.expandvars(target).strip()
    launch_args = str(args or "").strip()

    # Сборка 12.005: не запускаем команду с некорректными аргументами —
    # незакрытые кавычки или символы переноса строки ломают командную строку.
    args_ok, err_msg = validate_launch_args(launch_args)
    if not args_ok:
        return False, err_msg

    # Апплеты .cpl надёжнее открывать через штатный диспетчер control.exe.
    # Передача .cpl непосредственно в ShellExecuteW на некоторых сборках
    # Windows 10 завершается ошибкой 31 (неверная функция).
    target_lower = expanded_target.lower()
    if target_lower.endswith(".cpl"):
        launch_args = (expanded_target + (" " + launch_args if launch_args else "")).strip()
        expanded_target = "control.exe"

    work_dir = None
    target_exists = os.path.isfile(expanded_target)
    if target_exists:
        work_dir = os.path.dirname(os.path.abspath(expanded_target)) or None
    # Ярлыки .lnk: передаём lpDirectory=None в ShellExecuteW, чтобы Windows
    # строго применила родную «Рабочую папку» (Start in), сохранённую внутри
    # самого ярлыка, а не папку, где лежит ярлык.
    if target_lower.endswith(".lnk"):
        work_dir = None

    if os.name == "nt":
        # Сборка 17: запуск встроенных системных служб через доверенный
        # Проводник Windows (explorer.exe). Родительским процессом для
        # taskmgr.exe, resmon.exe, devmgmt.msc, ncpa.cpl и остальных служб
        # становится explorer.exe, а не LauncherPPK.exe — это исключает
        # ложные срабатывания поведенческой защиты антивирусов (360 Total
        # Security и др.). Проводник нативно открывает .exe, .msc и .cpl,
        # поэтому используем исходный orig_target до подмены на control.exe.
        # Для run_admin и ms-settings: сохраняем штатную логику ShellExecuteW.
        if via_explorer and not run_admin and not target_lower.startswith("ms-settings:"):
            import shlex
            explorer_args = shlex.split(launch_args) if launch_args else []
            try:
                # Голый «explorer» Проводник трактует как команду открыть
                # папку «Документы», а не как запуск процесса — стартуем
                # его вообще без аргументов (или только с пользовательскими).
                if orig_target.lower() in ("explorer.exe", "explorer"):
                    subprocess.Popen(
                        ["explorer.exe"] + explorer_args,
                        env=_build_clean_env(),
                        close_fds=True,
                    )
                    return True, ""
                # Системные утилиты передаём Проводнику строго полным путём:
                # при передаче голого имени (taskmgr, diskmgmt.msc) Проводник
                # не находит её и вместо запуска открывает папку «Документы».
                # shutil уже импортирован на уровне модуля (строка 37).
                resolved = shutil.which(orig_target)
                if resolved:
                    subprocess.Popen(
                        ["explorer.exe", resolved] + explorer_args,
                        env=_build_clean_env(),
                        close_fds=True,
                    )
                    return True, ""
                # resolved is None — не возвращаемся, переходим ниже к
                # штатному ShellExecuteW (например, для URL и ms-settings).
            except Exception as exc:
                return False, f"Ошибка запуска через Проводник:\n{exc}"

        # Сборка 17: CREATE_NEW_CONSOLE применяется только к консольным
        # приложениям (Far Manager и т.п.) — проверяем PE-заголовок через
        # _is_console_exe(). Оконные GUI-программы (Lesta Game Center /
        # lgc.exe на Chromium/CEF и подобные) пропускаем эту ветку, чтобы
        # они запускались нативно через ShellExecuteW ниже — без лишней
        # консоли и без наследования «грязного» окружения PyInstaller.
        if (
            target_exists
            and expanded_target.lower().endswith(".exe")
            and not run_admin
            and _is_console_exe(expanded_target)
        ):
            try:
                creation_flags = getattr(subprocess, "CREATE_NEW_CONSOLE", 0x00000010)
                creation_flags |= getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200)
                command_line = expanded_target
                if launch_args:
                    command_line += " " + launch_args
                subprocess.Popen(
                    command_line,
                    executable=expanded_target,
                    cwd=work_dir,
                    env=_build_clean_env(),
                    creationflags=creation_flags,
                    close_fds=True,
                )
                return True, ""
            except OSError as exc:
                # Некоторые программы (в том числе отдельные сборки CPU-Z)
                # содержат манифест requireAdministrator. Даже если пользователь
                # не включал флаг администратора в LauncherPPK, Windows отклоняет
                # обычный CreateProcess с ERROR_ELEVATION_REQUIRED (740).
                # Повторяем запуск через ShellExecuteW/runas: Windows сама покажет
                # штатный запрос UAC. ShellExecuteW запускает приложение отдельно
                # от консоли LauncherPPK, поэтому его вывод не наследует её потоки.
                if getattr(exc, "winerror", None) != 740:
                    # Сборка 12.005: понятные сообщения для типичных кодов
                    # CreateProcess (2, 3, 31, 53, 67, 1231).
                    win_error = getattr(exc, "winerror", None)
                    if win_error in (2, 3, 5, 31, 53, 67, 1231):
                        return False, _windows_launch_error_message(win_error, expanded_target)
                    return False, f"Ошибка запуска программы:\n{exc}"
                try:
                    shell32 = ctypes.WinDLL("shell32", use_last_error=True)
                    shell_execute = shell32.ShellExecuteW
                    shell_execute.restype = ctypes.c_void_p
                    shell_execute.argtypes = (
                        ctypes.c_void_p,
                        ctypes.c_wchar_p,
                        ctypes.c_wchar_p,
                        ctypes.c_wchar_p,
                        ctypes.c_wchar_p,
                        ctypes.c_int,
                    )
                    ctypes.set_last_error(0)
                    result = shell_execute(
                        None, "runas", expanded_target,
                        launch_args if launch_args else None,
                        work_dir, 1,
                    )
                    result_code = int(result or 0)
                    if result_code > 32:
                        return True, ""
                    last_error = ctypes.get_last_error()
                    if last_error == 1223 or result_code == 1223:
                        # Пользователь отменил запрос UAC — это штатный отказ.
                        return True, ""
                    # Сборка 12.005: сетевые коды ошибок (53, 67, 1231)
                    # диагностируем по last_error, остальное — по коду возврата.
                    if last_error in (3, 53, 67, 1231):
                        return False, _windows_launch_error_message(last_error, expanded_target)
                    return False, _windows_launch_error_message(result_code, expanded_target)
                except Exception as elevated_exc:
                    return False, f"Ошибка запуска программы с повышением прав:\n{elevated_exc}"
            except Exception as exc:
                return False, f"Ошибка запуска программы:\n{exc}"

        verb = "runas" if run_admin else "open"
        try:
            # Ярлыки .lnk запускаются напрямую через ShellExecuteW (без
            # распаковки в .exe), чтобы Windows применила сохранённые в
            # ярлыке параметры окна и консоли (размер, шрифт, позиция).
            # use_last_error=True позволяет отличить отмену UAC (1223)
            # от настоящего отказа в доступе (5).
            shell32 = ctypes.WinDLL("shell32", use_last_error=True)
            shell_execute = shell32.ShellExecuteW
            shell_execute.restype = ctypes.c_void_p
            shell_execute.argtypes = (
                ctypes.c_void_p,
                ctypes.c_wchar_p,
                ctypes.c_wchar_p,
                ctypes.c_wchar_p,
                ctypes.c_wchar_p,
                ctypes.c_int,
            )
            ctypes.set_last_error(0)
            result = shell_execute(
                None,
                verb,
                expanded_target,
                launch_args if launch_args else None,
                work_dir,
                1,  # SW_SHOWNORMAL
            )
            result_code = int(result or 0)
            if result_code <= 32:
                last_error = ctypes.get_last_error()
                if run_admin and (last_error == 1223 or result_code == 1223):
                    # Пользователь нажал «Нет» в запросе UAC — штатная отмена.
                    return True, ""
                # Сборка 12.005: понятная диагностика кодов ShellExecuteW /
                # CreateProcess (2, 3, 31, 53, 67, 1231).
                if result_code > 32 and last_error in (3, 53, 67, 1231):
                    return False, _windows_launch_error_message(last_error, expanded_target)
                return False, _windows_launch_error_message(result_code, expanded_target)
            return True, ""
        except Exception as exc:
            return False, f"Ошибка выполнения:\n{exc}"

    # Fallback для не-Windows сред при отладке
    try:
        import shlex
        cmd_list = [expanded_target] + (shlex.split(launch_args) if launch_args else [])
        subprocess.Popen(cmd_list, cwd=work_dir)
        return True, ""
    except Exception as exc:
        return False, f"Ошибка запуска:\n{exc}"


# =====================================================================
# Программная генерация иконок 18x18 (tk.PhotoImage, без внешних файлов)
# =====================================================================

_ICON_PATTERNS: Dict[str, List[str]] = {
    "empty": [
        "..................",
        "..................",
        "..................",
        "........##........",
        "........##........",
        "........##........",
        "........##........",
        "...############...",
        "...############...",
        "........##........",
        "........##........",
        "........##........",
        "........##........",
        "..................",
        "..................",
        "..................",
        "..................",
        "..................",
    ],
    "chip": [
        "..................",
        ".....#..#..#......",
        "....#########.....",
        "...##.......##....",
        "..##..#####..##...",
        "...#..#...#..#....",
        "..##..#.#.#..##...",
        "...#..#...#..#....",
        "..##..#####..##...",
        "...##.......##....",
        "....#########.....",
        ".....#..#..#......",
        "..................",
        "..................",
        "..................",
        "..................",
        "..................",
        "..................",
    ],
    "sliders": [
        "..................",
        "....##............",
        "..##############..",
        "....##............",
        "..................",
        "..........##......",
        "..##############..",
        "..........##......",
        "..................",
        "......##..........",
        "..##############..",
        "......##..........",
        "..................",
        "..................",
        "..................",
        "..................",
        "..................",
        "..................",
    ],
    "net": [
        "..................",
        "......######......",
        "....##......##....",
        "..##...####...##..",
        ".....##....##.....",
        "...##...##...##...",
        "........##........",
        ".......####.......",
        ".......####.......",
        "..................",
        "..##############..",
        "........##........",
        "......######......",
        "..................",
        "..................",
        "..................",
        "..................",
        "..................",
    ],
    "terminal": [
        "..................",
        "..##############..",
        "..#............#..",
        "..#..##........#..",
        "..#...##.......#..",
        "..#....##......#..",
        "..#...##.......#..",
        "..#..##..#####.#..",
        "..#............#..",
        "..##############..",
        "..................",
        "..................",
        "..................",
        "..................",
        "..................",
        "..................",
        "..................",
        "..................",
    ],
    "registry": [
        "..................",
        "..#####....#####..",
        "..#...#....#...#..",
        "..#####....#####..",
        "..................",
        ".......#####......",
        "..#####....#......",
        "..#...#....#####..",
        "..#####...........",
        ".......#####......",
        ".......#...#......",
        ".......#####......",
        "..................",
        "..................",
        "..................",
        "..................",
        "..................",
        "..................",
    ],
    "search": [
        "..................",
        ".....######.......",
        "...##......##.....",
        "..##........##....",
        "..##........##....",
        "...##......##.....",
        ".....######.......",
        "..........##......",
        "...........##.....",
        "............##....",
        ".............##...",
        "..................",
        "..................",
        "..................",
        "..................",
        "..................",
        "..................",
        "..................",
    ],
    "folder": [
        "..................",
        "..######..........",
        "..#....#########..",
        "..#............#..",
        "..#............#..",
        "..#............#..",
        "..#............#..",
        "..#............#..",
        "..##############..",
        "..................",
        "..................",
        "..................",
        "..................",
        "..................",
        "..................",
        "..................",
        "..................",
        "..................",
    ],
    "info": [
        "..................",
        "......######......",
        "....##......##....",
        "...##...##...##...",
        "..##..........##..",
        "..##....##....##..",
        "..##....##....##..",
        "..##....##....##..",
        "...##...##...##...",
        "....##......##....",
        "......######......",
        "..................",
        "..................",
        "..................",
        "..................",
        "..................",
        "..................",
        "..................",
    ],
    "chart": [
        "..................",
        "..##############..",
        "..#............#..",
        "..#........#...#..",
        "..#....#..###..#..",
        "..#...###.#.#..#..",
        "..#..##.###.#..#..",
        "..#.##......#..#..",
        "..#............#..",
        "..##############..",
        "..................",
        "..................",
        "..................",
        "..................",
        "..................",
        "..................",
        "..................",
        "..................",
    ],
    "gear": [
        "..................",
        ".......####.......",
        "....###....###....",
        "....#..####..#....",
        "..###.#....#.###..",
        "..#...#....#...#..",
        "..###.#....#.###..",
        "....#..####..#....",
        "....###....###....",
        ".......####.......",
        "..................",
        "..................",
        "..................",
        "..................",
        "..................",
        "..................",
        "..................",
        "..................",
    ],
    "disk": [
        "..................",
        "..##############..",
        "..#............#..",
        "..#............#..",
        "..#............#..",
        "..##############..",
        "..#..##....##..#..",
        "..#............#..",
        "..##############..",
        "..................",
        "..................",
        "..................",
        "..................",
        "..................",
        "..................",
        "..................",
        "..................",
        "..................",
    ],
    "log": [
        "..................",
        "...############...",
        "...#..........#...",
        "...#..######..#...",
        "...#..........#...",
        "...#..######..#...",
        "...#..........#...",
        "...#..####....#...",
        "...#..........#...",
        "...############...",
        "..................",
        "..................",
        "..................",
        "..................",
        "..................",
        "..................",
        "..................",
        "..................",
    ],
    "win": [
        "..................",
        "..######..######..",
        "..#....#..#....#..",
        "..#....#..#....#..",
        "..######..######..",
        "..................",
        "..######..######..",
        "..#....#..#....#..",
        "..#....#..#....#..",
        "..######..######..",
        "..................",
        "..................",
        "..................",
        "..................",
        "..................",
        "..................",
        "..................",
        "..................",
    ],
    "apps": [
        "..................",
        "..####..####..##..",
        "..####..####..##..",
        "..................",
        "..####..####..##..",
        "..####..####..##..",
        "..................",
        "..####..####..##..",
        "..####..####..##..",
        "..................",
        "..................",
        "..................",
        "..................",
        "..................",
        "..................",
        "..................",
        "..................",
        "..................",
    ],
    "url": [
        "..................",
        ".....######.......",
        "...##..##..##.....",
        "..##...##...##....",
        "..############....",
        "..##...##...##....",
        "..############....",
        "..##...##...##....",
        "...##..##..##.....",
        ".....######.......",
        "..................",
        "..................",
        "..................",
        "..................",
        "..................",
        "..................",
        "..................",
        "..................",
    ],
    "file": [
        "..................",
        "...#########......",
        "...#.......##.....",
        "...#........##....",
        "...#..#####..#....",
        "...#.........#....",
        "...#..#####..#....",
        "...#.........#....",
        "...###########....",
        "..................",
        "..................",
        "..................",
        "..................",
        "..................",
        "..................",
        "..................",
        "..................",
        "..................",
    ],
    # Сборка 13.002: шестерёнка конфигурации системы с галочкой подтверждения.
    "msconfig": [
        "..................",
        ".......####.......",
        "....###....###....",
        "....#..####..#....",
        "..###.#....#.###..",
        "..#...#....#...#..",
        "..#...#....#...#..",
        "..###.#....#.###..",
        "....#..####..#....",
        "....###....###....",
        ".......####.......",
        "..................",
        ".............##...",
        "..#.........##....",
        "..##.......##.....",
        "...##.....##......",
        "....######........",
        "..................",
    ],
    # Сборка 13.002: циферблат планировщика заданий со стрелками расписания.
    "taskschd": [
        "..................",
        "..................",
        "..................",
        "......######......",
        ".....##....##.....",
        "....#...#....#....",
        "...#....#.....#...",
        "...#....#.....#...",
        "...#....####..#...",
        "...#..........#...",
        "....#........#....",
        ".....##....##.....",
        "......######......",
        "..................",
        "..................",
        "..................",
        "..................",
        "..................",
    ],
    # Сборка 13.002: столбики нагрузки монитора ресурсов на общей шкале.
    "resmon": [
        "..................",
        "..................",
        "..........##......",
        "..........##......",
        "..........##......",
        "..##..##..##..##..",
        "..##..##..##..##..",
        "..##..##..##..##..",
        "..##..##..##..##..",
        "..##..##..##..##..",
        "..##..##..##..##..",
        "..##..##..##..##..",
        "..##..##..##..##..",
        "..##..##..##..##..",
        "..##############..",
        "..................",
        "..................",
        "..................",
    ],
    # Сборка 13.002: накопитель с метёлкой очистки (щетиной вниз).
    "cleanmgr": [
        "..................",
        "..##############..",
        "..#............#..",
        "..#............#..",
        "..##############..",
        "..#..##....##..#..",
        "..#............#..",
        "..##############..",
        "..................",
        "............#.....",
        "...........#......",
        "..........#.......",
        ".......#######....",
        ".....#.#.#.#......",
        "....#.#.#.#.......",
        "..................",
        "..................",
        "..................",
    ],
    # Сборка 15.001: батарея электропитания.
    "power": [
        "..................",
        "....########......",
        "....#......#......",
        "....#..##..#......",
        "....#..##..#......",
        "....#......#......",
        "....#......#......",
        "....#......#......",
        "....########......",
        "......####........",
        "......####........",
        "..................",
        "..................",
        "..................",
        "..................",
        "..................",
        "..................",
        "..................",
    ],
    # Сборка 15.001: динамик с волнами звука.
    "sound": [
        "..................",
        "..................",
        "..................",
        "..................",
        ".........##..#....",
        "....####..#..#....",
        "....####.#...#....",
        "....####.#...#....",
        "....####..#..#....",
        ".........##..#....",
        "..................",
        "..................",
        "..................",
        "..................",
        "..................",
        "..................",
        "..................",
        "..................",
    ],
    # Сборка 15.001: круговая стрелка восстановления.
    "restore": [
        "..................",
        "..................",
        "....######........",
        "...#......#.......",
        "..#...##....#.....",
        "..#...##....#.....",
        "..#........##.....",
        "..#.......#.......",
        "...#.....##.......",
        "....#####.........",
        "..................",
        "..................",
        "..................",
        "..................",
        "..................",
        "..................",
        "..................",
        "..................",
    ],
    # Сборка 15.001: щит с галочкой (брандмауэр).
    "shield": [
        "..................",
        "....########......",
        "...#........#.....",
        "...#....#.....#...",
        "...#...###.....#..",
        "...#..###.........",
        "...#.###..........",
        "...####...........",
        "....##............",
        "....#.............",
        "..................",
        "..................",
        "..................",
        "..................",
        "..................",
        "..................",
        "..................",
        "..................",
    ],
    # Сборка 15.001: две учётные записи.
    "users": [
        "..................",
        "..####....####....",
        "..#..#....#..#....",
        "..####....####....",
        "...##......##.....",
        "..................",
        ".######..######...",
        ".#....#..#....#...",
        ".#....#..#....#...",
        ".######..######...",
        "..................",
        "..................",
        "..................",
        "..................",
        "..................",
        "..................",
        "..................",
        "..................",
    ],
    # Сборка 15.001: монитор со шестерёнкой (свойства системы).
    "sysprops": [
        "..................",
        "..############....",
        "..#..........#....",
        "..#...####...#....",
        "..#..#....#..#....",
        "..#..#....#..#....",
        "..#...####...#....",
        "..#..........#....",
        "..############....",
        "........##........",
        "......######......",
        "..................",
        "..................",
        "..................",
        "..................",
        "..................",
        "..................",
        "..................",
    ],
    # Сборка 15.001: монитор с стрелками (параметры экрана).
    "display": [
        "..................",
        "..############....",
        "..#..........#....",
        "..#....##....#....",
        "..#...####...#....",
        "..#....##....#....",
        "..#..........#....",
        "..############....",
        "........##........",
        "......######......",
        "..................",
        "..................",
        "..................",
        "..................",
        "..................",
        "..................",
        "..................",
        "..................",
    ],
}


def build_icon(master: tk.Misc, icon_key: str, color: str) -> tk.PhotoImage:
    """Создаёт программную иконку 18x18 заданного цвета без внешних ресурсов."""
    pattern = _ICON_PATTERNS.get(icon_key, _ICON_PATTERNS["file"])
    img = tk.PhotoImage(master=master, width=ICON_SIZE, height=ICON_SIZE)
    for y in range(min(ICON_SIZE, len(pattern))):
        row = pattern[y]
        for x in range(min(ICON_SIZE, len(row))):
            if row[x] == "#":
                img.put(color, (x, y))
    return img


def build_uac_shield_icon(master: tk.Misc) -> tk.PhotoImage:
    """Создаёт классический 3-цветный щит UAC размером 14x14 без внешних ресурсов."""
    # '.' — прозрачный, 'K' — светло-стальной контрастный контур (виден и на тёмном,
    # и на светлом фоне), 'B' — синий сектор (верх-лево и низ-право), 'Y' — жёлтый сектор.
    pattern = [
        "......KK......",
        "..KKKKBBYYKKK.",
        ".KKBBBBYYYYKK.",
        ".KBBBBBYYYYYK.",
        ".KBBBBBYYYYYK.",
        ".KBBBBBYYYYYK.",
        ".KYYYYYBBBBBK.",
        ".KYYYYYBBBBBK.",
        "..KYYYYBBBBK..",
        "..KYYYYBBBBK..",
        "...KYYYBBBK...",
        "....KYYBBK....",
        ".....KYBK.....",
        "......KK......",
    ]
    colors = {
        "K": "#94A3B8",
        "B": "#1D6FE8",
        "Y": "#F5B800",
    }
    img = tk.PhotoImage(master=master, width=UAC_ICON_SIZE, height=UAC_ICON_SIZE)
    for y in range(min(UAC_ICON_SIZE, len(pattern))):
        row = pattern[y]
        for x in range(min(UAC_ICON_SIZE, len(row))):
            color = colors.get(row[x])
            if color is not None:
                img.put(color, (x, y))
    return img


def extract_native_icon(master: tk.Misc, target_path: str, size: int = ICON_SIZE) -> Optional[tk.PhotoImage]:
    """
    Извлекает системную иконку файла или ярлыка Windows (маленькая, 16x16)
    и возвращает её как tk.PhotoImage, упакованную в PNG в памяти.

    Использует только стандартную библиотеку: ctypes (shell32.SHGetFileInfoW,
    gdi32.CreateDIBSection, user32.DrawIconEx), struct и zlib (сборка PNG: IHDR,
    IDAT, IEND). Пиксели отрисовываются в 32-битный top-down DIB-буфер
    размером size x size (иконка 16x16 по центру), затем BGRA переводится
    в RGBA. Если альфа-канал полностью пуст (A == 0), но есть цветные
    пиксели, для них выставляется A = 255.

    Возвращает None при: не-Windows, пустом пути, отсутствующей иконке,
    полностью пустом изображении или любой ошибке. Все ресурсы Windows
    (иконка, HDC, HBITMAP, DIB) освобождаются в блоке finally.
    """
    if os.name != "nt":
        return None
    path = os.path.expandvars(str(target_path or "")).strip().strip('"').strip("'")
    if not path:
        return None
    path = os.path.normpath(path)

    hIcon = None
    hdc_screen = None
    hMemDC = None
    hBmp = None
    old_bmp = None
    com_inited = False
    try:
        from ctypes import wintypes

        shell32 = ctypes.WinDLL("shell32")
        user32 = ctypes.WinDLL("user32")
        gdi32 = ctypes.WinDLL("gdi32")
        ole32 = ctypes.WinDLL("ole32")

        # --- Инициализация COM (требуется для нативного извлечения иконки .lnk) ---
        ole32.CoInitialize.argtypes = [ctypes.c_void_p]
        ole32.CoInitialize.restype = ctypes.c_long
        ole32.CoUninitialize.argtypes = []
        ole32.CoUninitialize.restype = None

        # --- Явные сигнатуры WinAPI (64-битные дескрипторы не обрезаются) ---
        # shell32: ExtractIconExW (основной метод для .exe/.lnk)
        shell32.ExtractIconExW.argtypes = [
            wintypes.LPCWSTR,   # szFile
            ctypes.c_int,      # iFirstIcon
            ctypes.c_void_p,   # phIconLarge (может быть None)
            ctypes.c_void_p,   # phIconSmall
            ctypes.c_uint,     # nIcons
        ]
        shell32.ExtractIconExW.restype = ctypes.c_uint  # кол-во извлечённых иконок

        # shell32: SHGetFileInfoW (фолбэк)
        shell32.SHGetFileInfoW.argtypes = [
            wintypes.LPCWSTR,   # pszPath
            wintypes.DWORD,    # dwFileAttributes
            ctypes.c_void_p,   # psf (указатель на структуру, передаётся через byref)
            wintypes.UINT,     # cbSize
            wintypes.DWORD,    # uFlags
        ]
        shell32.SHGetFileInfoW.restype = ctypes.c_void_p  # DWORD_PTR (64-бит)

        # user32: GetDC / ReleaseDC / DrawIconEx / DestroyIcon
        user32.GetDC.argtypes = [wintypes.HWND]
        user32.GetDC.restype = wintypes.HDC

        user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
        user32.ReleaseDC.restype = ctypes.c_int

        user32.DrawIconEx.argtypes = [
            wintypes.HDC,       # hdc
            ctypes.c_int,       # x
            ctypes.c_int,       # y
            wintypes.HICON,     # hicon
            ctypes.c_int,       # cx
            ctypes.c_int,       # cy
            wintypes.UINT,      # uStep
            wintypes.HDC,       # hdcMask
            wintypes.UINT,      # fuFlags
        ]
        user32.DrawIconEx.restype = wintypes.BOOL

        user32.DestroyIcon.argtypes = [wintypes.HICON]
        user32.DestroyIcon.restype = wintypes.BOOL

        # gdi32: CreateCompatibleDC / CreateDIBSection / SelectObject /
        #        DeleteObject / DeleteDC
        gdi32.CreateCompatibleDC.argtypes = [wintypes.HDC]
        gdi32.CreateCompatibleDC.restype = wintypes.HDC

        gdi32.CreateDIBSection.argtypes = [
            wintypes.HDC,                    # hdc
            ctypes.c_void_p,                 # pbmi (BITMAPINFOHEADER)
            wintypes.UINT,                   # iUsage
            ctypes.POINTER(ctypes.c_void_p), # ppvBits
            wintypes.HANDLE,                 # hSection
            wintypes.DWORD,                  # dwOffset
        ]
        gdi32.CreateDIBSection.restype = wintypes.HBITMAP

        gdi32.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
        gdi32.SelectObject.restype = wintypes.HGDIOBJ

        gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
        gdi32.DeleteObject.restype = wintypes.BOOL

        gdi32.DeleteDC.argtypes = [wintypes.HDC]
        gdi32.DeleteDC.restype = wintypes.BOOL

        # --- Инициализация COM: hr == 0 (S_OK) или 1 (S_FALSE) — COM готов ---
        hr = ole32.CoInitialize(None)
        if hr in (0, 1):
            com_inited = True

        # --- Получение иконки ---
        # Основной способ: SHGetFileInfoW. При инициализированном COM и
        # нормализованном пути нативно извлекает иконку для .lnk (включая
        # кастомные IconLocation), .exe, .ico и папок.
        class SHFILEINFOW(ctypes.Structure):
            _fields_ = [
                ("hIcon", wintypes.HICON),
                ("iIcon", ctypes.c_int),
                ("dwAttributes", wintypes.DWORD),
                ("szDisplayName", wintypes.WCHAR * 260),
                ("szTypeName", wintypes.WCHAR * 80),
            ]

        SHGFI_ICON = 0x000000100
        SHGFI_SMALLICON = 0x000000001
        shfi = SHFILEINFOW()
        result = shell32.SHGetFileInfoW(
            path, 0, ctypes.byref(shfi), ctypes.sizeof(shfi),
            SHGFI_ICON | SHGFI_SMALLICON,
        )
        if result and shfi.hIcon:
            hIcon = shfi.hIcon

        # Фолбэк: ExtractIconExW для файлов с ресурсами иконок
        if not hIcon and path.lower().endswith((".exe", ".dll", ".ico")):
            hIconSmall = wintypes.HICON()
            count = shell32.ExtractIconExW(path, 0, None, ctypes.byref(hIconSmall), 1)
            if count > 0 and hIconSmall:
                hIcon = hIconSmall

        if not hIcon:
            return None

        # --- Создание 32-битного top-down DIB-буфера size x size ---
        class BITMAPINFOHEADER(ctypes.Structure):
            _fields_ = [
                ("biSize", wintypes.DWORD),
                ("biWidth", ctypes.c_long),
                ("biHeight", ctypes.c_long),
                ("biPlanes", wintypes.WORD),
                ("biBitCount", wintypes.WORD),
                ("biCompression", wintypes.DWORD),
                ("biSizeImage", wintypes.DWORD),
                ("biXPelsPerMeter", ctypes.c_long),
                ("biYPelsPerMeter", ctypes.c_long),
                ("biClrUsed", wintypes.DWORD),
                ("biClrImportant", wintypes.DWORD),
            ]

        hdc_screen = user32.GetDC(None)
        hMemDC = gdi32.CreateCompatibleDC(hdc_screen)
        if not hMemDC:
            return None

        bmi = BITMAPINFOHEADER()
        bmi.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        bmi.biWidth = size
        bmi.biHeight = -size  # отрицательная высота — top-down DIB
        bmi.biPlanes = 1
        bmi.biBitCount = 32
        bmi.biCompression = 0  # BI_RGB

        bits = ctypes.c_void_p()
        hBmp = gdi32.CreateDIBSection(
            hdc_screen, ctypes.byref(bmi), 0, ctypes.byref(bits), None, 0
        )
        if not hBmp or not bits.value:
            return None

        old_bmp = gdi32.SelectObject(hMemDC, hBmp)

        # --- Отрисовка иконки 16x16 по центру буфера ---
        icon_size = 16
        offset_x = max((size - icon_size) // 2, 0)
        offset_y = max((size - icon_size) // 2, 0)
        DI_NORMAL = 0x0003
        drawn = user32.DrawIconEx(
            hMemDC, offset_x, offset_y, hIcon, icon_size, icon_size, 0, None, DI_NORMAL
        )
        if not drawn:
            return None

        # --- Чтение пикселей BGRA и перевод в RGBA ---
        pixel_buf = (ctypes.c_ubyte * (size * size * 4)).from_address(bits.value)
        bgra = bytes(pixel_buf)
        rgba = bytearray(size * size * 4)
        has_alpha = False
        has_color = False
        for i in range(0, len(bgra), 4):
            b, g, r, a = bgra[i], bgra[i + 1], bgra[i + 2], bgra[i + 3]
            rgba[i] = r
            rgba[i + 1] = g
            rgba[i + 2] = b
            rgba[i + 3] = a
            if a != 0:
                has_alpha = True
            if r or g or b:
                has_color = True
        if not has_alpha:
            if not has_color:
                return None  # все пиксели полностью пустые
            for i in range(0, len(rgba), 4):
                if rgba[i] or rgba[i + 1] or rgba[i + 2]:
                    rgba[i + 3] = 255

        # --- Упаковка RGBA в PNG в памяти (IHDR + IDAT + IEND) ---
        def _png_chunk(tag: bytes, data: bytes) -> bytes:
            body = tag + data
            crc = zlib.crc32(body) & 0xFFFFFFFF
            return struct.pack(">I", len(data)) + body + struct.pack(">I", crc)

        ihdr_data = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)  # 8-bit RGBA
        stride = size * 4
        raw_rows = bytearray()
        for y in range(size):
            raw_rows.append(0)  # фильтр строки: None
            raw_rows += rgba[y * stride:(y + 1) * stride]
        png_bytes = (
            b"\x89PNG\r\n\x1a\n"
            + _png_chunk(b"IHDR", ihdr_data)
            + _png_chunk(b"IDAT", zlib.compress(bytes(raw_rows)))
            + _png_chunk(b"IEND", b"")
        )
        return tk.PhotoImage(master=master, data=png_bytes)
    except Exception:
        return None
    finally:
        # Обязательное освобождение всех ресурсов Windows
        try:
            if hMemDC and old_bmp:
                gdi32.SelectObject(hMemDC, old_bmp)
            if hBmp:
                gdi32.DeleteObject(hBmp)
            if hMemDC:
                gdi32.DeleteDC(hMemDC)
            if hdc_screen:
                user32.ReleaseDC(None, hdc_screen)
            if hIcon:
                user32.DestroyIcon(hIcon)
        except Exception:
            pass
        if com_inited:
            ole32.CoUninitialize()


def get_slot_icon_key(slot: Dict[str, Any]) -> str:
    """Определяет ключ иконки для слота кнопки."""
    if not isinstance(slot, dict):
        return "empty"
    kind = slot.get("kind", KIND_EMPTY)
    if kind == KIND_EMPTY:
        return "empty"
    if kind == KIND_URL:
        return "url"
    if kind == KIND_FILE:
        return "file"
    if kind == KIND_SERVICE:
        svc = SERVICES_BY_ID.get(str(slot.get("service_id", "")))
        if svc:
            return svc.get("icon", "gear")
    return "file"


# ==================== Автозапуск вместе с Windows ====================

AUTOSTART_REG_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"


def _get_main_script_path() -> str:
    """Возвращает путь к main_v19.py, расположенному рядом с core_v19.py."""
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "main_v19.py")


def build_autostart_command(minimized: bool = False) -> str:
    """
    Формирует строку запуска для автозагрузки Windows.

    Для EXE-сборки (sys.frozen) используется только путь к исполняемому файлу,
    иначе — путь к python и main_v17.py. При minimized=True добавляется
    аргумент « --minimized».
    """
    if getattr(sys, "frozen", False):
        cmd = f'"{os.path.realpath(sys.executable)}"'
    else:
        cmd = f'"{sys.executable}" "{os.path.abspath(_get_main_script_path())}"'
    if minimized:
        cmd += " --minimized"
    return cmd


def set_windows_autostart(enabled: bool, minimized: bool = False) -> Tuple[bool, str]:
    """
    Создаёт или удаляет запись LauncherPPK в HKCU\\...\\CurrentVersion\\Run
    (без прав администратора).

    Возвращает кортеж (успех, текст_ошибки_если_есть).
    """
    try:
        key = winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, AUTOSTART_REG_PATH, 0, winreg.KEY_SET_VALUE
        )
    except OSError:
        try:
            key = winreg.CreateKey(winreg.HKEY_CURRENT_USER, AUTOSTART_REG_PATH)
        except OSError as exc:
            return False, f"Не удалось открыть ветку реестра: {exc}"
    try:
        if enabled:
            winreg.SetValueEx(
                key, APP_NAME, 0, winreg.REG_SZ, build_autostart_command(minimized)
            )
        else:
            try:
                winreg.DeleteValue(key, APP_NAME)
            except FileNotFoundError:
                pass  # записи нет — удалять нечего, это не ошибка
        return True, ""
    except OSError as exc:
        return False, f"Ошибка записи в реестр: {exc}"
    finally:
        try:
            key.Close()
        except OSError:
            pass


def is_windows_autostart_enabled() -> bool:
    """Проверяет наличие записи автозапуска в реестре."""
    try:
        key = winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, AUTOSTART_REG_PATH, 0, winreg.KEY_READ
        )
    except OSError:
        return False
    try:
        value, _ = winreg.QueryValueEx(key, APP_NAME)
        return isinstance(value, str) and value.strip() != ""
    except OSError:
        return False
    finally:
        try:
            key.Close()
        except OSError:
            pass


# ==================== Контроль видимости координат окна ====================

# Метрики виртуального рабочего стола всех подключённых мониторов
SM_XVIRTUALSCREEN = 76
SM_YVIRTUALSCREEN = 77
SM_CXVIRTUALSCREEN = 78
SM_CYVIRTUALSCREEN = 79

# Минимальная видимая часть окна (оставлено для обратной совместимости;
# сборка 12.007: validate_window_position() больше эти пороги не использует —
# позиция окна всегда прижимается к границам экрана целиком).
MIN_VISIBLE_WIDTH = 60
MIN_VISIBLE_HEIGHT = 40

# Сборка 12.007: допуск на рамки окна при прижиме позиции к границам
# виртуального экрана (заголовок/рамка окна могут выступать незначительно).
WINDOW_FRAME_MARGIN = 8


def validate_window_position(
    x: Optional[int], y: Optional[int], win_w: int, win_h: int
) -> Optional[Tuple[int, int]]:
    """
    Проверяет и корректирует координаты окна (x, y) при восстановлении
    сохранённой позиции.

    Сборка 12.007: окно при восстановлении позиции должно ЦЕЛИКОМ помещаться
    в границы виртуального экрана [vx .. vx + vw] x [vy .. vy + vh]
    (с небольшим допуском WINDOW_FRAME_MARGIN ~ 8 px на рамки окна). Если
    правый или нижний край выходит за экран (например, после расширения
    сетки при меньшем мониторе), координаты корректно прижимаются к
    границам экрана (clamping):

        x = max(vx, min(x, vx + vw - win_w))
        y = max(vy, min(y, vy + vh - win_h))

    Возвращает скорректированные (int(x), int(y)) либо None, если координаты
    не заданы (window_x / window_y == None) — в этом случае вызывающий код
    должен открыть окно по центру основного экрана.
    """
    if x is None or y is None:
        return None
    user32 = ctypes.windll.user32
    vx = user32.GetSystemMetrics(SM_XVIRTUALSCREEN)
    vy = user32.GetSystemMetrics(SM_YVIRTUALSCREEN)
    vw = user32.GetSystemMetrics(SM_CXVIRTUALSCREEN)
    vh = user32.GetSystemMetrics(SM_CYVIRTUALSCREEN)
    # Прижим к правому краю: окно не выходит за vx + vw (с допуском на рамки).
    # Если окно шире экрана, max_x оказывается левее vx — тогда используем vx.
    max_x = max(vx, vx + vw - win_w + WINDOW_FRAME_MARGIN)
    max_y = max(vy, vy + vh - win_h + WINDOW_FRAME_MARGIN)
    clamped_x = max(vx - WINDOW_FRAME_MARGIN, min(x, max_x))
    clamped_y = max(vy - WINDOW_FRAME_MARGIN, min(y, max_y))
    return (int(clamped_x), int(clamped_y))


# ==================== Системный трей Windows (чистый ctypes) ====================

WM_NULL = 0x0000
WM_CLOSE = 0x0010
WM_COMMAND = 0x0111
WM_DESTROY = 0x0002
WM_LBUTTONUP = 0x0202
WM_RBUTTONUP = 0x0205

# Пользовательское сообщение о событиях иконки в трее
WM_TRAY_CALLBACK = 0x8001

# Команды контекстного меню трея
IDM_OPEN = 1001
IDM_EXIT = 1002

# Флаги Shell_NotifyIconW
NIM_ADD = 0x00000000
NIM_MODIFY = 0x00000001
NIM_DELETE = 0x00000002
NIF_MESSAGE = 0x00000001
NIF_ICON = 0x00000002
NIF_TIP = 0x00000004

# Флаги пунктов меню
MF_STRING = 0x00000000
MF_SEPARATOR = 0x00000800

# Стандартная системная иконка приложения
IDI_APPLICATION = 32512

# Идентификатор стрелки курсора
IDC_ARROW = 32512

TRAY_CLASS_NAME = "LauncherPPKTrayWindow"
TRAY_TIP = APP_NAME

if sys.platform == "win32":
    from ctypes import wintypes

    # LRESULT отсутствует в ctypes.wintypes отдельных сборок Python —
    # определяем явно как знаковое 64-битное целое (x64 Windows)
    _LRESULT = ctypes.c_ssize_t

    # Прототип оконной процедуры (WNDPROC)
    _WNDPROC_TYPE = ctypes.WINFUNCTYPE(
        _LRESULT,
        wintypes.HWND,
        wintypes.UINT,
        wintypes.WPARAM,
        wintypes.LPARAM,
    )

    _user32 = ctypes.windll.user32
    _shell32 = ctypes.windll.shell32
    _kernel32 = ctypes.windll.kernel32

    class NOTIFYICONDATAW(ctypes.Structure):
        """Структура NOTIFYICONDATAW для Shell_NotifyIconW."""

        _fields_ = [
            ("cbSize", wintypes.UINT),
            ("hWnd", wintypes.HWND),
            ("uID", wintypes.UINT),
            ("uFlags", wintypes.UINT),
            ("uCallbackMessage", wintypes.UINT),
            ("hIcon", wintypes.HICON),
            ("szTip", wintypes.WCHAR * 128),
            ("dwState", wintypes.DWORD),
            ("dwStateMask", wintypes.DWORD),
            ("szInfo", wintypes.WCHAR * 256),
            ("uTimeout", wintypes.UINT),
            ("szInfoTitle", wintypes.WCHAR * 64),
            ("dwInfoFlags", wintypes.DWORD),
        ]

    class WNDCLASSEXW(ctypes.Structure):
        """Структура WNDCLASSEXW для RegisterClassExW."""

        _fields_ = [
            ("cbSize", wintypes.UINT),
            ("style", wintypes.UINT),
            ("lpfnWndProc", _WNDPROC_TYPE),
            ("cbClsExtra", ctypes.c_int),
            ("cbWndExtra", ctypes.c_int),
            ("hInstance", wintypes.HINSTANCE),
            ("hIcon", wintypes.HICON),
            ("hCursor", wintypes.HCURSOR),
            ("hbrBackground", wintypes.HBRUSH),
            ("lpszMenuName", wintypes.LPCWSTR),
            ("lpszClassName", wintypes.LPCWSTR),
            ("hIconSm", wintypes.HICON),
        ]

    # Явные прототипы user32 — защита от OverflowError / Access Violation на 64-битной Windows
    _user32.GetSystemMetrics.argtypes = [ctypes.c_int]
    _user32.GetSystemMetrics.restype = ctypes.c_int
    _kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
    _kernel32.GetModuleHandleW.restype = wintypes.HINSTANCE
    _user32.RegisterClassExW.argtypes = [ctypes.POINTER(WNDCLASSEXW)]
    _user32.RegisterClassExW.restype = wintypes.ATOM
    _user32.CreateWindowExW.argtypes = [
        wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
        ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
        wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID,
    ]
    _user32.CreateWindowExW.restype = wintypes.HWND
    _user32.DefWindowProcW.argtypes = [
        wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM
    ]
    _user32.DefWindowProcW.restype = _LRESULT
    _user32.GetMessageW.argtypes = [
        ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT
    ]
    _user32.GetMessageW.restype = ctypes.c_int
    _user32.TranslateMessage.argtypes = [ctypes.POINTER(wintypes.MSG)]
    _user32.TranslateMessage.restype = wintypes.BOOL
    _user32.DispatchMessageW.argtypes = [ctypes.POINTER(wintypes.MSG)]
    _user32.DispatchMessageW.restype = _LRESULT
    _user32.PostQuitMessage.argtypes = [ctypes.c_int]
    _user32.PostMessageW.argtypes = [
        wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM
    ]
    _user32.PostMessageW.restype = wintypes.BOOL
    _user32.DestroyWindow.argtypes = [wintypes.HWND]
    _user32.DestroyWindow.restype = wintypes.BOOL
    # Идентификаторы ресурсов передаются через MAKEINTRESOURCE — тип c_void_p
    _user32.LoadIconW.argtypes = [wintypes.HINSTANCE, ctypes.c_void_p]
    _user32.LoadIconW.restype = wintypes.HICON
    _user32.LoadImageW.argtypes = [
        wintypes.HINSTANCE, wintypes.LPCWSTR, wintypes.UINT,
        ctypes.c_int, ctypes.c_int, wintypes.UINT,
    ]
    _user32.LoadImageW.restype = wintypes.HICON
    _user32.LoadCursorW.argtypes = [wintypes.HINSTANCE, ctypes.c_void_p]
    _user32.LoadCursorW.restype = wintypes.HCURSOR
    _user32.CreatePopupMenu.restype = wintypes.HMENU
    _user32.AppendMenuW.argtypes = [
        wintypes.HMENU, wintypes.UINT, wintypes.WPARAM, wintypes.LPCWSTR
    ]
    _user32.AppendMenuW.restype = wintypes.BOOL
    _user32.SetMenuDefaultItem.argtypes = [
        wintypes.HMENU, wintypes.UINT, wintypes.UINT
    ]
    _user32.SetMenuDefaultItem.restype = wintypes.BOOL
    _user32.DestroyMenu.argtypes = [wintypes.HMENU]
    _user32.DestroyMenu.restype = wintypes.BOOL
    _user32.SetForegroundWindow.argtypes = [wintypes.HWND]
    _user32.SetForegroundWindow.restype = wintypes.BOOL
    _user32.TrackPopupMenu.argtypes = [
        wintypes.HMENU, wintypes.UINT, ctypes.c_int, ctypes.c_int,
        ctypes.c_int, wintypes.HWND, wintypes.LPVOID,
    ]
    _user32.TrackPopupMenu.restype = wintypes.BOOL
    _user32.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
    _user32.GetCursorPos.restype = wintypes.BOOL

    _shell32.Shell_NotifyIconW.argtypes = [
        wintypes.DWORD, ctypes.POINTER(NOTIFYICONDATAW)
    ]
    _shell32.Shell_NotifyIconW.restype = wintypes.BOOL


def _load_tray_icon() -> Optional[int]:
    """Загружает иконку трея из assets/launcher.ico либо системную IDI_APPLICATION."""
    icon_path = get_app_icon_path()
    if icon_path:
        try:
            handle = _user32.LoadImageW(
                None, icon_path, 1, 0, 0, 0x00000010 | 0x00004000
            )  # LR_LOADFROMFILE | LR_DEFAULTSIZE
            if handle:
                return int(handle)
        except Exception:
            pass
    try:
        return int(_user32.LoadIconW(None, IDI_APPLICATION))
    except Exception:
        return None


# ============================================================================
# v19: Глобальная горячая клавиша (Global Hotkey) на чистом ctypes/WinAPI
# ============================================================================

# Сообщение WinAPI о нажатии зарегистрированной горячей клавиши
WM_HOTKEY = 0x0312

# Модификаторы RegisterHotKey (битовая маска)
MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000

# Идентификаторы регистрации: тестовый (для проверки занятости) и рабочий
HOTKEY_TEST_ID = 0xBFFE
HOTKEY_LISTENER_ID = 0xBFFF

# Виртуальные коды клавиш, запрещённые для роли «основной» клавиши хоткея
VK_SHIFT = 0x10
VK_CONTROL = 0x11
VK_MENU = 0x12
VK_ESCAPE = 0x1B
VK_LWIN = 0x5B
VK_RWIN = 0x5C

# Отображаемые названия клавиш по виртуальному коду (VK) — не зависят
# от текущей раскладки клавиатуры.
_VK_NAMES: Dict[int, str] = {}
for _i in range(26):  # A-Z (0x41-0x5A)
    _VK_NAMES[0x41 + _i] = chr(ord("A") + _i)
for _i in range(10):  # цифры 0-9 (0x30-0x39)
    _VK_NAMES[0x30 + _i] = str(_i)
for _i in range(1, 13):  # F1-F12 (0x70-0x7B)
    _VK_NAMES[0x6F + _i] = f"F{_i}"
for _i in range(10):  # Numpad 0-9 (0x60-0x69)
    _VK_NAMES[0x60 + _i] = f"Numpad {_i}"
_VK_NAMES.update({
    0x20: "Space",
    0x09: "Tab",
    0x08: "Backspace",
    0x13: "Pause",
    0x91: "ScrollLock",
    0x2C: "PrintScreen",
    0x2D: "Insert",
    0x2E: "Delete",
    0x24: "Home",
    0x23: "End",
    0x21: "PageUp",
    0x22: "PageDown",
    0x25: "Left",
    0x26: "Up",
    0x27: "Right",
    0x28: "Down",
    0xC0: "`",
    0xBD: "-",
    0xBB: "=",
    0xDB: "[",
    0xDD: "]",
    0xDC: "\\",
    0xBA: ";",
    0xDE: "'",
    0xBC: ",",
    0xBE: ".",
    0xBF: "/",
})


def vk_to_key_name(vk: int) -> str:
    """
    Возвращает отображаемое название клавиши по её виртуальному коду (VK).

    Имена фиксируются латиницей и не зависят от текущей раскладки
    клавиатуры (A-Z, 0-9, F1-F12, Numpad 0-9, стрелки, спецклавиши и знаки
    препинания). Для неизвестного кода возвращает строку вида «VK 0xXX».
    """
    try:
        code = int(vk)
    except (TypeError, ValueError):
        return "?"
    return _VK_NAMES.get(code, f"VK 0x{code:02X}")


def format_hotkey(modifiers: int, vk: int) -> str:
    """
    Собирает строку горячего клавишного сочетания вида «Ctrl+Alt+Shift+Win+Z».

    Модификаторы перечисляются в фиксированном порядке (Ctrl, Alt, Shift,
    Win); при vk <= 0 возвращается только строка модификаторов (пустая,
    если модификаторов нет).
    """
    parts: List[str] = []
    try:
        mods = int(modifiers)
    except (TypeError, ValueError):
        mods = 0
    if mods & MOD_CONTROL:
        parts.append("Ctrl")
    if mods & MOD_ALT:
        parts.append("Alt")
    if mods & MOD_SHIFT:
        parts.append("Shift")
    if mods & MOD_WIN:
        parts.append("Win")
    try:
        code = int(vk)
    except (TypeError, ValueError):
        code = 0
    if code > 0:
        parts.append(vk_to_key_name(code))
    return "+".join(parts)


def is_valid_hotkey(modifiers: int, vk: int) -> bool:
    """
    Проверяет допустимость комбинации горячей клавиши.

    Правила:
    * запрещаются сами клавиши-модификаторы (VK_SHIFT / VK_CONTROL /
      VK_MENU, диапазоны 0x10..0x12, 0xA0..0xA5, 0x5B..0x5C) и VK_ESCAPE;
    * функциональные клавиши (F1-F12 0x70..0x7B, Pause 0x13, ScrollLock
      0x91, PrintScreen 0x2C) разрешены как без модификаторов, так и с
      любыми модификаторами (включая одиночный Shift);
    * для остальных клавиш требуется хотя бы один из модификаторов
      MOD_CONTROL, MOD_ALT или MOD_WIN — одиночное «Shift + буква/цифра»
      ломало бы обычный ввод текста.
    """
    try:
        mods = int(modifiers)
        code = int(vk)
    except (TypeError, ValueError):
        return False
    if code <= 0:
        return False
    # Esc и клавиши-модификаторы не могут быть основной клавишей хоткея
    if code == VK_ESCAPE:
        return False
    if 0x10 <= code <= 0x12:  # Shift / Ctrl / Alt
        return False
    if 0xA0 <= code <= 0xA5:  # левые/правые Shift / Ctrl / Alt
        return False
    if 0x5B <= code <= 0x5C:  # левая/правая клавиша Win
        return False
    # Функциональные и сервисные клавиши — всегда допустимы
    if (
        0x70 <= code <= 0x7B  # F1-F12
        or code in (0x13, 0x91, 0x2C)  # Pause / ScrollLock / PrintScreen
    ):
        return True
    # Остальные клавиши требуют хотя бы один из Ctrl / Alt / Win
    return bool(mods & (MOD_CONTROL | MOD_ALT | MOD_WIN))


def test_hotkey_available(modifiers: int, vk: int) -> bool:
    """
    Проверяет, свободна ли комбинация горячей клавиши в системе.

    Регистрирует временный хоткей с MOD_NOREPEAT для hwnd=None и тестовым
    идентификатором HOTKEY_TEST_ID (0xBFFE), затем сразу снимает
    регистрацию. Возвращает True, если комбинация свободна, и False, если
    она занята системой или другой программой.
    """
    try:
        mods = int(modifiers) | MOD_NOREPEAT
        code = int(vk)
        user32 = ctypes.windll.user32
        if not user32.RegisterHotKey(None, HOTKEY_TEST_ID, mods, code):
            return False
        user32.UnregisterHotKey(None, HOTKEY_TEST_ID)
        return True
    except Exception:
        return False


class GlobalHotkeyListener:
    """
    Слушатель глобальной горячей клавиши на чистом ctypes/WinAPI (v19).

    Внутри собственного daemon-потока регистрирует хоткей через
    RegisterHotKey (hwnd=None — сообщение WM_HOTKEY приходит в очередь
    сообщений этого же потока) и опрашивает очередь PeekMessageW. При
    срабатывании вызывает callback через root.after(0, callback), то есть
    безопасно из главного потока Tkinter.

    При stop() / restart() регистрация корректно снимается
    (UnregisterHotKey). Флаг last_error становится True, если регистрация
    не удалась (комбинация занята) либо произошла ошибка очереди
    сообщений.
    """

    def __init__(
        self,
        root: Any,
        callback: Callable[[], None],
        modifiers: int,
        vk: int,
        hotkey_id: int = HOTKEY_LISTENER_ID,
    ) -> None:
        self._root = root
        self._callback = callback
        self._modifiers = int(modifiers)
        self._vk = int(vk)
        self._hotkey_id = int(hotkey_id)
        self._thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        self._registered = False
        self.last_error = False
        self._lock = threading.Lock()

    @property
    def registered(self) -> bool:
        """True, если хоткей в данный момент зарегистрирован в системе."""
        return self._registered

    def start(self) -> None:
        """Запускает слушатель: фоновый daemon-поток с циклом сообщений."""
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return  # уже запущен — повторный старт игнорируется
            self._stop_event.clear()
            self.last_error = False
            self._thread = threading.Thread(
                target=self._run, name="GlobalHotkeyListener", daemon=True
            )
            self._thread.start()

    def stop(self) -> None:
        """Останавливает слушатель и снимает регистрацию хоткея."""
        with self._lock:
            self._stop_event.set()
            thread = self._thread
            self._thread = None
        if thread is not None and thread.is_alive():
            thread.join(timeout=2.0)
        self._registered = False

    def restart(self, modifiers: int, vk: int) -> None:
        """Перерегистрирует хоткей с новой комбинацией: stop -> параметры -> start."""
        self._modifiers = int(modifiers)
        self._vk = int(vk)
        self.stop()
        self.start()

    def _invoke_callback(self) -> None:
        """Перенаправляет callback в главный поток Tkinter через root.after."""
        try:
            self._root.after(0, self._callback)
        except Exception:
            self.last_error = True

    def _run(self) -> None:
        """Цикл фонового потока: регистрация хоткея и опрос очереди сообщений."""
        from ctypes import wintypes

        user32 = ctypes.windll.user32
        mods = self._modifiers | MOD_NOREPEAT
        try:
            if not user32.RegisterHotKey(None, self._hotkey_id, mods, self._vk):
                # Комбинация занята другой программой или системной службой
                self.last_error = True
                self._registered = False
                return
            self._registered = True
        except Exception:
            self.last_error = True
            self._registered = False
            return

        msg = wintypes.MSG()
        try:
            while not self._stop_event.is_set():
                # PeekMessageW(..., PM_REMOVE=1) — вынуть сообщение из очереди
                result = user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1)
                if result == -1:
                    self.last_error = True
                    break
                if result == 0:
                    # Очередь пуста — короткое ожидание сигнала остановки
                    if self._stop_event.wait(0.05):
                        break
                    continue
                if msg.message == WM_HOTKEY and int(msg.wParam) == self._hotkey_id:
                    self._invoke_callback()
        finally:
            try:
                user32.UnregisterHotKey(None, self._hotkey_id)
            except Exception:
                pass
            self._registered = False


class SystemTrayIcon:
    """
    Иконка системного трея Windows на чистом ctypes.

    Создаёт скрытое служебное Win32-окно в отдельном daemon-потоке с циклом
    сообщений. Одинарный левый клик по иконке вызывает on_restore(), правый клик
    показывает нативное контекстное меню («Открыть LauncherPPK» / «Выход»).

    Колбэки вызываются из потока трея — вызывающий код должен обеспечивать
    их потокобезопасность (например, перенаправлять в главный цикл Tkinter
    через root.after).
    """

    def __init__(
        self,
        on_restore: Optional[Callable] = None,
        on_exit: Optional[Callable] = None,
        menu_open_label: str = "Открыть LauncherPPK",
        menu_exit_label: str = "Выход",
    ) -> None:
        self.on_restore = on_restore
        self.on_exit = on_exit
        # Сборка 14.002: локализуемые надписи контекстного меню трея —
        # обновляются из главного потока через set_menu_labels() при смене
        # языка интерфейса без перезапуска приложения.
        self._menu_open_label = menu_open_label
        self._menu_exit_label = menu_exit_label
        self._thread: Optional[threading.Thread] = None
        self._ready = threading.Event()
        self._hwnd: Optional[int] = None
        self._hicon: Optional[int] = None
        self._class_ref = None  # удержание WNDCLASSEXW/WNDPROC от сборки мусора
        self._running = False
        self._icon_present = False

    # ---------- Публичный API ----------

    def set_menu_labels(self, open_label: str, exit_label: str) -> None:
        """
        Обновляет надписи пунктов контекстного меню трея (сборка 14.002).

        Вызывается из главного потока Tkinter при смене языка интерфейса;
        меню перестраивается при следующем показе (ПКМ по иконке трея).
        """
        if isinstance(open_label, str) and open_label.strip():
            self._menu_open_label = open_label
        if isinstance(exit_label, str) and exit_label.strip():
            self._menu_exit_label = exit_label

    def show(self) -> None:
        """Показывает иконку в трее; при необходимости запускает служебный поток."""
        if self._running and self._hwnd:
            self._sync_icon()
            return
        self._thread = threading.Thread(
            target=self._message_loop, name="LauncherPPK-Tray", daemon=True
        )
        self._thread.start()
        self._ready.wait(timeout=2.0)

    def hide(self) -> None:
        """Удаляет иконку из трея (служебное окно продолжает работать)."""
        if self._icon_present:
            try:
                self._notify(NIM_DELETE)
            except Exception:
                pass
            self._icon_present = False

    def destroy(self, timeout: float = 2.0) -> None:
        """Удаляет иконку и корректно завершает цикл сообщений без зависаний."""
        self.hide()
        thread = self._thread
        if thread and thread.is_alive() and self._hwnd:
            try:
                _user32.PostMessageW(self._hwnd, WM_CLOSE, 0, 0)
            except Exception:
                pass
            thread.join(timeout)
        self._thread = None
        self._hwnd = None
        self._running = False
        self._icon_present = False

    # ---------- Внутренняя реализация ----------

    def _sync_icon(self) -> None:
        """Добавляет иконку (NIM_ADD) или обновляет её (NIM_MODIFY)."""
        if not self._hwnd:
            return
        cmd = NIM_MODIFY if self._icon_present else NIM_ADD
        if self._notify(cmd):
            self._icon_present = True

    def _notify(self, cmd: int) -> bool:
        """Вызывает Shell_NotifyIconW с заданной командой."""
        if not self._hwnd:
            return False
        nid = NOTIFYICONDATAW()
        nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
        nid.hWnd = self._hwnd
        nid.uID = 1
        if cmd == NIM_DELETE:
            nid.uFlags = 0
        else:
            nid.uFlags = NIF_MESSAGE | NIF_ICON | NIF_TIP
            nid.uCallbackMessage = WM_TRAY_CALLBACK
            nid.hIcon = self._hicon or 0
            nid.szTip = TRAY_TIP
        return bool(_shell32.Shell_NotifyIconW(cmd, ctypes.byref(nid)))

    def _make_wndproc(self):
        """Создаёт WNDPROC служебного окна с обработкой кликов и меню."""
        on_restore = self.on_restore
        on_exit = self.on_exit

        def wnd_proc(hwnd, msg, wparam, lparam):
            try:
                if msg == WM_TRAY_CALLBACK:
                    event = int(lparam) & 0xFFFF
                    if event == WM_LBUTTONUP:
                        SystemTrayIcon._invoke(on_restore)
                    elif event == WM_RBUTTONUP:
                        self._show_context_menu(int(hwnd))
                    return 0
                if msg == WM_COMMAND:
                    command = int(wparam) & 0xFFFF
                    if command == IDM_OPEN:
                        SystemTrayIcon._invoke(on_restore)
                        return 0
                    if command == IDM_EXIT:
                        SystemTrayIcon._invoke(on_exit)
                        return 0
                if msg == WM_CLOSE:
                    _user32.DestroyWindow(int(hwnd))
                    return 0
            except Exception:
                return 0
            return _user32.DefWindowProcW(int(hwnd), msg, wparam, lparam)

        return _WNDPROC_TYPE(wnd_proc)

    def _show_context_menu(self, hwnd: int) -> None:
        """Показывает нативное контекстное меню трея у курсора."""
        menu = _user32.CreatePopupMenu()
        if not menu:
            return
        try:
            _user32.AppendMenuW(
                menu, MF_STRING, IDM_OPEN, self._menu_open_label
            )
            _user32.AppendMenuW(menu, MF_SEPARATOR, 0, None)
            _user32.AppendMenuW(menu, MF_STRING, IDM_EXIT, self._menu_exit_label)
            # Выделяем пункт по умолчанию (жирный шрифт) штатным API,
            # т.к. MF_DEFAULT в AppendMenuW делает пункт неактивным
            _user32.SetMenuDefaultItem(menu, IDM_OPEN, False)
            _user32.SetForegroundWindow(hwnd)
            point = wintypes.POINT()
            _user32.GetCursorPos(ctypes.byref(point))
            _user32.TrackPopupMenu(menu, 0, point.x, point.y, 0, hwnd, None)
            # Сбрасываем модальное состояние меню после выбора пункта
            _user32.PostMessageW(hwnd, WM_NULL, 0, 0)
        except Exception:
            pass
        finally:
            try:
                _user32.DestroyMenu(menu)
            except Exception:
                pass

    @staticmethod
    def _invoke(callback: Optional[Callable]) -> None:
        """Безопасный вызов колбэка: любые исключения гасятся."""
        if callback is None:
            return
        try:
            callback()
        except Exception:
            pass

    def _message_loop(self) -> None:
        """Служебный поток: окно, иконка в трее и цикл сообщений."""
        hinstance = _kernel32.GetModuleHandleW(None)
        wc = WNDCLASSEXW()
        wc.cbSize = ctypes.sizeof(WNDCLASSEXW)
        wc.style = 0
        wc.lpfnWndProc = self._make_wndproc()
        wc.cbClsExtra = 0
        wc.cbWndExtra = 0
        wc.hInstance = hinstance
        wc.hIcon = None
        wc.hCursor = _user32.LoadCursorW(None, IDC_ARROW)
        wc.hbrBackground = None
        wc.lpszMenuName = None
        wc.lpszClassName = TRAY_CLASS_NAME
        wc.hIconSm = None
        self._class_ref = wc  # удержание класса и колбэка от сборки мусора
        atom = _user32.RegisterClassExW(ctypes.byref(wc))
        if not atom:
            self._ready.set()
            return
        hwnd = _user32.CreateWindowExW(
            0, TRAY_CLASS_NAME, TRAY_CLASS_NAME, 0,
            0, 0, 0, 0, None, None, hinstance, None,
        )
        if not hwnd:
            self._ready.set()
            return
        self._hwnd = int(hwnd)
        self._hicon = _load_tray_icon()
        self._sync_icon()
        self._running = True
        self._ready.set()
        msg = wintypes.MSG()
        while _user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            _user32.TranslateMessage(ctypes.byref(msg))
            _user32.DispatchMessageW(ctypes.byref(msg))
        # Корректное завершение: удаляем иконку и уничтожаем окно
        try:
            if self._icon_present:
                self._notify(NIM_DELETE)
            if self._hwnd:
                _user32.DestroyWindow(self._hwnd)
        except Exception:
            pass
        self._running = False
        self._icon_present = False
        self._hwnd = None


# ==================== Защита от второго экземпляра (Single Instance, сборка 13.005) ====================

# Имя системного мьютекса, предотвращающего запуск второй копии приложения.
# Префикс "Local\" ограничивает область действия мьютекса текущей сессией пользователя.
SINGLE_INSTANCE_MUTEX_NAME = "Local\\LauncherPPK_SingleInstance_Mutex"

# Имя именованного auto-reset события для сигнала активации уже запущенному
# экземпляру (сборка 13.005: замена перехвата WNDPROC на событие ядра Windows).
SINGLE_INSTANCE_EVENT_NAME = "Local\\LauncherPPK_Activate_Event"

ERROR_ALREADY_EXISTS = 183   # CreateMutexW: мьютекс уже существует (запущена вторая копия)
WAIT_OBJECT_0 = 0            # WaitForSingleObject: событие в signaled-состоянии
EVENT_MODIFY_STATE = 0x0002  # OpenEventW: права на SetEvent для события

if sys.platform == "win32":
    # Отдельный хэндл kernel32 с use_last_error: только через него
    # ctypes.get_last_error() возвращает результат GetLastError().
    _kernel32_le = ctypes.WinDLL("kernel32", use_last_error=True)
    _kernel32_le.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
    _kernel32_le.CreateMutexW.restype = wintypes.HANDLE
    _kernel32_le.CloseHandle.argtypes = [wintypes.HANDLE]
    _kernel32_le.CloseHandle.restype = wintypes.BOOL

    # Именованное событие активации Single Instance: явные прототипы
    # (хэндлы — c_void_p, коды возврата — c_uint32 / c_int, имена — c_wchar_p).
    _kernel32_le.CreateEventW.argtypes = [
        ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_wchar_p,
    ]
    _kernel32_le.CreateEventW.restype = ctypes.c_void_p
    _kernel32_le.OpenEventW.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_wchar_p]
    _kernel32_le.OpenEventW.restype = ctypes.c_void_p
    _kernel32_le.SetEvent.argtypes = [ctypes.c_void_p]
    _kernel32_le.SetEvent.restype = ctypes.c_int
    _kernel32_le.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    _kernel32_le.WaitForSingleObject.restype = ctypes.c_uint32


def acquire_single_instance(mutex_name: str = SINGLE_INSTANCE_MUTEX_NAME) -> Tuple[bool, Any]:
    """
    Пытается стать основным (единственным) экземпляром приложения.

    Создаёт системный мьютекс через kernel32.CreateMutexW. Если мьютекс уже
    существует (GetLastError() == ERROR_ALREADY_EXISTS == 183), полученный
    хэндл закрывается и возвращается (False, None) — вызывающий код должен
    отправить сигнал активации запущенному экземпляру
    (signal_existing_instance()) и тихо завершиться. На не-Windows платформах
    всегда возвращает (True, None).
    """
    if sys.platform != "win32":
        return True, None
    ctypes.set_last_error(0)
    handle = _kernel32_le.CreateMutexW(None, False, mutex_name)
    if ctypes.get_last_error() == ERROR_ALREADY_EXISTS:
        if handle:
            try:
                _kernel32_le.CloseHandle(handle)
            except Exception:
                pass
        return False, None
    return True, handle


def release_single_instance(mutex_handle: Any) -> None:
    """Безопасно закрывает хэндл мьютекса Single Instance при завершении работы."""
    if sys.platform != "win32" or not mutex_handle:
        return
    try:
        _kernel32_le.CloseHandle(mutex_handle)
    except Exception:
        pass


def create_activate_event(event_name: str = SINGLE_INSTANCE_EVENT_NAME) -> Any:
    """
    Создаёт именованное auto-reset событие активации (сборка 13.005).

    Вызывает kernel32.CreateEventW(None, False, False, event_name):
    событие в начальном unsignaled-состоянии, автоматически сбрасываемое
    системой после каждого ожидания. Возвращает хэндл события (или None
    при ошибке либо вне Windows).
    """
    if sys.platform != "win32":
        return None
    try:
        handle = _kernel32_le.CreateEventW(None, False, False, event_name)
    except Exception:
        return None
    return handle if handle else None


def signal_existing_instance(event_name: str = SINGLE_INSTANCE_EVENT_NAME) -> bool:
    """
    Сигнализирует уже запущенному экземпляру об активации.

    Открывает событие через kernel32.OpenEventW(EVENT_MODIFY_STATE),
    переводит его в signaled-состояние через kernel32.SetEvent и сразу
    закрывает свой хэндл через kernel32.CloseHandle. Возвращает True при
    успехе, False — если событие недоступно (первый экземпляр уже закрыт).
    """
    if sys.platform != "win32":
        return False
    try:
        handle = _kernel32_le.OpenEventW(EVENT_MODIFY_STATE, False, event_name)
    except Exception:
        return False
    if not handle:
        return False
    try:
        _kernel32_le.SetEvent(handle)
    except Exception:
        pass
    finally:
        try:
            _kernel32_le.CloseHandle(handle)
        except Exception:
            pass
    return True


def check_activate_event(event_handle: Any) -> bool:
    """
    Неблокирующая проверка события активации (сборка 13.005).

    Вызывает kernel32.WaitForSingleObject(event_handle, 0) — строгая
    проверка без ожидания (таймаут 0 мс). Возвращает True, если событие
    находилось в signaled-состоянии (результат WAIT_OBJECT_0 == 0),
    иначе False.
    """
    if sys.platform != "win32" or not event_handle:
        return False
    try:
        return int(_kernel32_le.WaitForSingleObject(event_handle, 0)) == WAIT_OBJECT_0
    except Exception:
        return False


def close_activate_event(event_handle: Any) -> None:
    """Безопасно закрывает хэндл события активации при завершении работы."""
    if sys.platform != "win32" or not event_handle:
        return
    try:
        _kernel32_le.CloseHandle(event_handle)
    except Exception:
        pass


# ==================== Ядро локализации (сборка 14.001) ====================

# Имя файла локализации рядом с приложением и имя резервной копии повреждённого файла
LOCALIZATION_FILENAME = "localization.json"
LOCALIZATION_BACKUP_FILENAME = "localization.json.bak"

# Язык интерфейса по умолчанию и резервный язык (fallback-цепочка: активный -> en -> ru)
DEFAULT_LANGUAGE = "ru"
FALLBACK_LANGUAGE = "en"


def detect_system_language() -> str:
    """
    Сборка 14.004: определяет язык интерфейса по настройкам ОС.

    Сначала выполняется попытка ctypes.windll.kernel32.GetUserDefaultUILanguage()
    (основной идентификатор русского языка — 0x19; базовый язык определяется
    маской LANGID & 0x3FF). При сбое вызова резерв — locale.getlocale().
    Если базовый язык ОС русский, возвращается "ru", иначе — "en".
    """
    try:
        langid = int(ctypes.windll.kernel32.GetUserDefaultUILanguage())
        return "ru" if (langid & 0x3FF) == 0x19 else "en"
    except Exception:
        pass
    try:
        loc_name = locale.getlocale()[0] or ""
        if loc_name.lower().startswith("ru"):
            return "ru"
    except Exception:
        pass
    return "en"

# Максимальное количество языковых блоков в localization.json (включая встроенные)
MAX_LANGUAGES = 16

# Лимиты длины переводов (символов): короткие строки (меню, кнопки, заголовки,
# названия языков) и длинные строки (сообщения диалогов и подсказки UI_HINTS).
# Слишком длинные пользовательские переводы автоматически обрезаются с «…».
MAX_SHORT_TEXT_LEN = 48
MAX_LONG_TEXT_LEN = 240

# Сборка 14.004: служебная памятка о добавлении своего языка. Добавляется
# на верхний уровень localization.json под ключом "_help" (массив строк;
# загрузчик игнорирует все ключи верхнего уровня, начинающиеся с "_").
LOCALIZATION_HELP: List[str] = [
    "=== Как добавить свой язык в LauncherPPK ===",
    "1. Откройте файл localization.json в папке программы и скопируйте "
    "любой языковой блок (например, \"en\").",
    "2. Задайте новый уникальный код языка из 2-8 символов: например, "
    "\"de\", \"fr\", \"es\", \"uk\", \"kk\" или \"zh\".",
    "3. Поле \"name\" (language_name) — отображаемое имя языка в меню "
    "«Язык»; максимум 48 символов.",
    "4. Поле \"strings\" — переводы интерфейса: короткие строки до 48 "
    "символов, длинные (ключи hint.*, *.msg) до 240 символов.",
    "5. Всего в localization.json может быть до 16 языков. Ключи, "
    "начинающиеся с \"_\", являются служебными и игнорируются.",
    "6. После изменений перезапустите LauncherPPK.",
    "",
    "=== How to add a custom language ===",
    "1. Open the localization.json file in the program folder and copy "
    "any language block (for example, \"en\").",
    "2. Set a new unique language code of 2-8 characters, e.g.: \"de\", "
    "\"fr\", \"es\", \"uk\", \"kk\" or \"zh\".",
    "3. The \"name\" field (language_name) is the language display name "
    "in the Language menu; maximum 48 characters.",
    "4. The \"strings\" field holds UI translations: short texts up to 48 "
    "characters, long ones (hint.*, *.msg keys) up to 240 characters.",
    "5. localization.json supports up to 16 languages. Keys starting "
    "with \"_\" are service entries and are ignored.",
    "6. Restart LauncherPPK after editing.",
]

# Ключи с длинными значениями, дополнительно попавшие под MAX_LONG_TEXT_LEN
# помимо общего правила «hint.*» и «*.msg»
LONG_TEXT_KEYS: Tuple[str, ...] = (
    "loc.restored",
    "dlg.custom_lang.message",
    # v19: длинные строки диалога глобальной горячей клавиши
    "hotkey.hint_rules",
    "hotkey.status_busy",
    "hotkey.startup_busy",
)


def _is_long_text_key(key: str) -> bool:
    """
    Определяет, относится ли ключ локализации к длинным текстам.

    Длинными считаются ключи подсказок (префикс "hint."), сообщения
    (префикс "msg." или суффикс ".msg") и ключи из явного списка
    LONG_TEXT_KEYS — для них действует лимит MAX_LONG_TEXT_LEN, для
    остальных — MAX_SHORT_TEXT_LEN. (Сборка 14.002: добавлен префикс
    "msg." — сообщения уведомлений главного окна.)
    """
    return (
        key.startswith("hint.")
        or key.startswith("msg.")
        or key.startswith("service_desc.")
        or key.endswith(".msg")
        or key in LONG_TEXT_KEYS
    )


def _clamp_translation(key: str, value: str) -> str:
    """Обрезает слишком длинный перевод по лимиту ключа с многоточием «…»."""
    limit = MAX_LONG_TEXT_LEN if _is_long_text_key(key) else MAX_SHORT_TEXT_LEN
    if len(value) > limit:
        return value[: limit - 1].rstrip() + "…"
    return value


def _apply_translation_format(text: str, kwargs: Dict[str, Any]) -> str:
    """
    Безопасно подставляет параметры в перевод через .format(**kwargs).

    При неверных плейсхолдерах в пользовательском переводе (отсутствующая
    ключевая подстановка, IndexError, Attribute error и т. п.) возвращается
    исходный текст без форматирования — приложение не падает.
    """
    if not kwargs:
        return text
    try:
        return text.format(**kwargs)
    except (KeyError, IndexError, ValueError, AttributeError, TypeError):
        return text


# Встроенный эталонный словарь локализации: полные наборы ключей для языков
# "ru" (Русский) и "en" (English). Используется для первичного создания
# localization.json и для восстановления по умолчанию.
BUILTIN_LOCALIZATIONS: Dict[str, Dict[str, Any]] = {
    "ru": {
        "name": "Русский",
        "strings": {
            # ---- Верхнее меню («Настройки» вместо «Опции») ----
            "menu.settings": "Настройки",
            "menu.language": "Язык",
            # ---- Сборка 14.004: свой язык ----
            "menu.language_add_custom": "Добавить свой…",
            "dlg.custom_lang.title": "Пользовательский язык",
            "dlg.custom_lang.message": (
                "Смотрите файл localization.json в папке программы, "
                "чтобы добавить свой язык."
            ),
            "menu.grid_size": "Размер сетки",
            "menu.theme": "Тема оформления",
            "menu.windows": "Windows",
            "menu.export": "Экспорт настроек...",
            "menu.import": "Импорт настроек...",
            "menu.about": "О программе",
            "menu.support": "Поддержать автора",
            "menu.exit": "Выход",
            # ---- v19: глобальная горячая клавиша ----
            "menu.hotkey": "Горячая клавиша...",
            "hotkey.title": "Горячая клавиша вызова",
            "hotkey.prompt": "Нажмите желаемую комбинацию клавиш:",
            "hotkey.hint_rules": "Допустимы сочетания с Ctrl, Alt, Shift, Win или одиночные F1–F12, Pause.",
            "hotkey.none": "Отключена",
            "hotkey.status_free": "✓ Комбинация свободна",
            "hotkey.status_busy": "⚠ Комбинация занята системой или другой программой",
            "hotkey.status_invalid": "Добавьте Ctrl, Alt, Win или выберите F1–F12",
            "hotkey.status_disabled": "Глобальный вызов по клавише будет отключён",
            "hotkey.btn_clear": "Отключить",
            "hotkey.btn_default": "Назначить (Ctrl+Alt+Z)",
            "hotkey.saved": "Горячая клавиша назначена: {hotkey}",
            "hotkey.startup_busy": "Горячая клавиша {hotkey} занята другой программой",
            # ---- Темы оформления ----
            "theme.windows": "Стандартная Windows",
            "theme.day": "День",
            "theme.night": "Ночь",
            # ---- Подменю «Windows» ----
            "windows.minimize_to_tray": "Сворачивать и закрывать в трей",
            "windows.remember_pos": "Запоминать положение окна",
            "windows.start_with_windows": "Запускать с Windows",
            "windows.start_minimized": "Запускать свёрнутым",
            # ---- Сетка ----
            "grid.size": "{rows}×{cols}",
            "grid.shrink.title": "Уменьшение сетки",
            "grid.shrink.msg": (
                "При уменьшении сетки до {rows}×{cols} назначения кнопок "
                "за её пределами будут потеряны. Продолжить?"
            ),
            "grid.shrink.confirm": "Уменьшить",
            # ---- Плитки сетки и контекстное меню ПКМ ----
            "tile.assign": "Назначить",
            "tile.no_name": "Без названия",
            "tile.admin_suffix": "[Адм.]",
            "tile.warn_prefix": "[!] ",
            "ctx.change": "Изменить назначение...",
            "ctx.reset": "Сбросить назначение...",
            "ctx.about_service": "Об этой службе",
            # ---- Системный трей ----
            "tray.open": "Открыть LauncherPPK",
            "tray.exit": "Выход",
            # ---- Диалог «Назначение кнопки» ----
            "dlg.assign.title": "Назначение кнопки",
            "dlg.assign.service_caption": "Действие или системная служба:",
            "dlg.assign.browse": "Обзор...",
            "dlg.assign.label_caption": "Название кнопки:",
            "dlg.assign.args_caption": "Аргумент запуска (необязательно):",
            "dlg.assign.run_admin": "Запуск от имени администратора",
            "dlg.assign.cancel": "Отмена",
            "dlg.assign.save": "Сохранить",
            "dlg.assign.url": "URL (веб-ссылка)",
            "dlg.assign.url_item": "URL (веб-ссылка)...",
            "dlg.assign.file_item": "Обзор (программа или файл)...",
            "dlg.assign.url_caption": "Адрес веб-сайта (URL):",
            "dlg.assign.file_caption": "Путь к программе или файлу:",
            "dlg.assign.service_cmd_caption": "Системная команда Windows:",
            "dlg.assign.file_dialog_title": "Выберите программу или файл",
            "dlg.assign.filetype_programs": "Программы и скрипты",
            "dlg.assign.filetype_all": "Все файлы",
            "dlg.assign.already_assigned": "{name} (уже назначено)",
            "dlg.assign.placeholder": "Выберите службу, URL или файл...",
            "dlg.assign.target_default": "Объект / Команда:",
            "dlg.assign.file_plain": "Обзор (программа или файл)",
            # ---- Ошибки валидации и запуска ----
            "err.choose_action": "Выберите действие из списка.",
            "err.service_assigned": "Эта служба уже назначена на другую кнопку.",
            "err.url_required": "Укажите адрес веб-сайта (URL).",
            "err.file_required": "Выберите программу или файл через «Обзор...».",
            "err.args_quote": "В аргументах запуска обнаружена незакрытая двойная кавычка (\").",
            "err.args_chars": "Аргументы запуска содержат недопустимые символы переноса строки.",
            "err.path_not_found": "Файл или команда не найдены:\n{path}",
            "err.access_denied": "Отказано в доступе при запуске.",
            "err.no_app_for_file": "Не найдено приложение для открытия файла:\n{path}",
            "err.network_path": "Сетевой путь или имя сетевого ресурса не найдены:\n{path}",
            "err.launch_failed": "Ошибка запуска программы:\n{details}",
            "err.launch_admin_failed": "Ошибка запуска программы с повышением прав:\n{details}",
            "err.launch_code": "Ошибка запуска Windows (код {code}):\n{path}",
            "err.open_url_failed": "Не удалось открыть ссылку:\n{details}",
            "err.bad_slot_data": "Некорректные данные кнопки.",
            "err.slot_not_assigned": "Кнопка не назначена.",
            "err.unknown_service": "Неизвестная системная служба.",
            "err.no_url": "Не указан URL для запуска.",
            "err.no_file_path": "Не указан путь к программе или файлу.",
            "err.unsupported_kind": "Неподдерживаемый тип назначения.",
            # ---- Модальные диалоги ----
            "dlg.label_warn": "Длинное название будет сокращено на кнопке",
            "dlg.file_not_found.title": "Файл не найден",
            "dlg.file_not_found.msg": (
                "Указанный файл или программа не найдены:\n{path}\n\n"
                "Выберите существующий файл через кнопку «Обзор…» или "
                "исправьте путь."
            ),
            "dlg.bad_args.title": "Некорректные аргументы",
            "dlg.reset.title": "Сброс назначения",
            "dlg.reset.confirm": "Сбросить",
            "dlg.reset.msg": "Очистить назначение кнопки «{name}»?",
            "dlg.reset.default_name": "выбранной кнопки",
            "dlg.path_unavailable.title": "Путь недоступен",
            "dlg.path_unavailable.msg": (
                "Файл или программа не найдена по пути:\n{path}\n\n"
                "Открыть окно назначения кнопки для исправления?"
            ),
            "dlg.net_unavailable.title": "Сетевой путь недоступен",
            "dlg.net_unavailable.msg": (
                "Сетевой файл или папка не найдены по пути:\n{path}\n\n"
                "Открыть окно назначения кнопки для исправления?"
            ),
            "dlg.net_timeout.msg": (
                "Сетевой ресурс не отвечает (превышено время ожидания):\n{path}\n\n"
                "Открыть окно назначения кнопки для исправления?"
            ),
            "dlg.edit": "Изменить",
            "dlg.cancel": "Отмена",
            "dlg.ok": "ОК",
            "dlg.close": "Закрыть",
            # ---- Экспорт / импорт настроек ----
            "dlg.export.title": "Экспорт настроек",
            "dlg.import.title": "Импорт настроек",
            "dlg.filetype_json": "Файлы JSON",
            "dlg.filetype_all": "Все файлы",
            "dlg.export.success": "Настройки успешно экспортированы в файл:\n{path}",
            "dlg.export.failed": "Не удалось экспортировать настройки.",
            "dlg.import.success": "Настройки успешно импортированы.",
            "dlg.import.failed": "Не удалось импортировать настройки.",
            "msg.import_autostart_failed": (
                "Настройки импортированы, но не удалось обновить параметры "
                "автозапуска:\n{details}"
            ),
            "msg.autostart_failed": "Не удалось изменить параметры автозапуска.",
            "msg.unknown_error": "неизвестная ошибка",
            "cfg.diag.title": "Диагностика конфигурации",
            # ---- Диалог «О программе» ----
            "dlg.about.title": "О программе",
            "dlg.about.release": "Дата выпуска: {date}",
            "dlg.about.description": (
                "Настольный лаунчер для Windows 10 для быстрого запуска "
                "системных утилит, программ, файлов и веб-ссылок."
            ),
            "dlg.about.author": "Автор: {author}",
            "dlg.about.site": "Сайт: {site}",
            "dlg.about.license": "Лицензия: {license}",
            "about.author": "Автор: {author}",
            "about.support": "Поддержать автора — Boosty",
            "about.license": "Лицензия: Условия лицензии уточняются",
            # ---- Восстановление локализации (сборка 14.001) ----
            "loc.error.title": "Проблема с локализацией",
            "loc.error.msg": (
                "Файл localization.json повреждён или содержит некорректные "
                "данные.\n\nВосстановить стандартную локализацию "
                "(Русский / English) или выйти?"
            ),
            "loc.restore": "Восстановить",
            "loc.restore_long": "Восстановить стандартную локализацию",
            "loc.exit": "Выход",
            "loc.restored": (
                "Стандартная локализация восстановлена. Резервная копия "
                "повреждённого файла: {name}"
            ),
            # ---- 18 встроенных утилит Windows ----
            "service.devmgmt": "Диспетчер устройств",
            "service.control": "Панель управления",
            "service.ncpa": "Сетевые подключения",
            "service.cmd": "Командная строка",
            "service.regedit": "Редактор реестра",
            "service.search": "Поиск Windows",
            "service.startup": "Папка автозагрузки",
            "service.msinfo": "Сведения о системе",
            "service.taskmgr": "Диспетчер задач",
            "service.services": "Службы Windows",
            "service.diskmgmt": "Управление дисками",
            "service.eventvwr": "Просмотр событий",
            "service.winver": "О версии Windows",
            "service.appwiz": "Программы и компоненты",
            "service.msconfig": "Конфигурация системы",
            "service.taskschd": "Планировщик заданий",
            "service.resmon": "Монитор ресурсов",
            "service.cleanmgr": "Очистка диска",
            "service.powercfg": "Электропитание",
            "service.mmsys": "Устройства звука",
            "service.rstrui": "Восстановление системы",
            "service.firewall": "Брандмауэр Windows",
            "service.netplwiz": "Учётные записи",
            "service.sysdm": "Свойства системы",
            "service.desk": "Параметры экрана",
            # ---- Описания служб (сборка 15.001) ----
            "service_desc.devmgmt": "Просмотр и настройка оборудования ПК, обновление, откат или отключение драйверов устройств.",
            "service_desc.control": "Классическая панель управления Windows для доступа к системным настройкам и апплетам.",
            "service_desc.ncpa": "Настройка сетевых адаптеров Wi-Fi и Ethernet, IP-адресов, DNS и параметров подключения.",
            "service_desc.cmd": "Консоль командной строки Windows для выполнения системных команд и пакетных скриптов.",
            "service_desc.regedit": "Просмотр и редактирование системного реестра Windows (требуется осторожность).",
            "service_desc.search": "Открытие встроенного поиска файлов и папок в Проводнике Windows.",
            "service_desc.startup": "Папка автозагрузки текущего пользователя: ярлыки отсюда запускаются при входе в систему.",
            "service_desc.msinfo": "Подробная сводка об оборудовании, версии BIOS, драйверах и конфигурации Windows.",
            "service_desc.taskmgr": "Мониторинг нагрузки на процессор, память и диск, завершение зависших программ и автозагрузка.",
            "service_desc.services": "Управление фоновыми службами Windows: запуск, остановка и выбор типа запуска.",
            "service_desc.diskmgmt": "Управление разделами жёстких дисков и SSD, форматирование и назначение букв томов.",
            "service_desc.eventvwr": "Журналы событий Windows для диагностики ошибок системы, драйверов и приложений.",
            "service_desc.winver": "Отображение точной версии, номера сборки и редакции установленной Windows.",
            "service_desc.appwiz": "Классический список установленных классических программ для их удаления или изменения.",
            "service_desc.msconfig": "Настройка параметров загрузки Windows (включая Безопасный режим) и системных служб при старте.",
            "service_desc.taskschd": "Создание и управление задачами, запускаемыми автоматически по расписанию или событию.",
            "service_desc.resmon": "Детальный мониторинг активности процессора, памяти, диска и сети в реальном времени.",
            "service_desc.cleanmgr": "Очистка диска от временных файлов, кэша обновлений и содержимого корзины.",
            "service_desc.powercfg": "Схемы электропитания, таймер отключения экрана и сна, настройки кнопок питания.",
            "service_desc.mmsys": "Настройка устройств воспроизведения и записи звука, уровней микрофона и форматов аудио.",
            "service_desc.rstrui": "Откат системных файлов и настроек Windows к ранее созданной точке восстановления.",
            "service_desc.firewall": "Настройка правил входящих и исходящих подключений программ и портов в брандмауэре.",
            "service_desc.netplwiz": "Управление учётными записями пользователей, паролями, правами и автовходом в систему.",
            "service_desc.sysdm": "Имя компьютера, переменные среды (PATH), виртуальная память (файл подкачки) и защита системы.",
            "service_desc.desk": "Разрешение экрана, масштаб интерфейса, частота обновления и настройка нескольких мониторов.",
            # Сборка 15.007: подсказки для спецпунктов списка «URL» и «Обзор»
            "service_desc.url": "Открытие указанной веб-ссылки в браузере по умолчанию.",
            "service_desc.file": "Запуск выбранной программы, скрипта, документа или медиафайла.",
            # ---- 7 подсказок UI_HINTS ----
            "hint.drag": "Перетащите кнопку зажатой ЛКМ на другую ячейку сетки, чтобы поменять их местами.",
            "hint.context": "ПКМ по кнопке — изменить или сбросить её назначение",
            "hint.grid": "Размер сетки меняется от 2×2 до 5×5 — назначения кнопок сохраняются.",
            "hint.themes": "Темы «Стандартная Windows», «День» и «Ночь» переключаются в меню «Настройки ▾».",
            "hint.export": "Экспорт настроек сохраняет назначения кнопок в резервный файл.",
            "hint.import": "Импорт настроек загружает назначения кнопок из сохранённого файла.",
            "hint.esc": "Esc во время перетаскивания отменяет операцию.",
            # Сборка Hover Hint Bar: подсказка при наведении на пустую ячейку сетки
            "hint.hover.empty": "Пустая ячейка — нажмите ЛКМ или ПКМ, чтобы назначить программу или службу",
        },
    },
    "en": {
        "name": "English",
        "strings": {
            # ---- Top menu ("Settings") ----
            "menu.settings": "Settings",
            "menu.language": "Language",
            # ---- Build 14.004: custom language ----
            "menu.language_add_custom": "Add custom…",
            "dlg.custom_lang.title": "Custom language",
            "dlg.custom_lang.message": (
                "See the localization.json file in the program folder "
                "to add your own language."
            ),
            "menu.grid_size": "Grid size",
            "menu.theme": "Theme",
            "menu.windows": "Windows",
            "menu.export": "Export settings...",
            "menu.import": "Import settings...",
            "menu.about": "About",
            "menu.support": "Support the author",
            "menu.exit": "Exit",
            # ---- v19: global hotkey ----
            "menu.hotkey": "Global Hotkey...",
            "hotkey.title": "Global Hotkey",
            "hotkey.prompt": "Press desired key combination:",
            "hotkey.hint_rules": "Use combinations with Ctrl, Alt, Shift, Win or single F1–F12, Pause.",
            "hotkey.none": "Disabled",
            "hotkey.status_free": "✓ Shortcut is available",
            "hotkey.status_busy": "⚠ Shortcut is already in use by system or another app",
            "hotkey.status_invalid": "Add Ctrl, Alt, Win or choose F1–F12",
            "hotkey.status_disabled": "Global hotkey wake-up will be disabled",
            "hotkey.btn_clear": "Disable",
            "hotkey.btn_default": "Set Ctrl+Alt+Z",
            "hotkey.saved": "Global hotkey assigned: {hotkey}",
            "hotkey.startup_busy": "Global hotkey {hotkey} is already in use",
            # ---- Themes ----
            "theme.windows": "Standard Windows",
            "theme.day": "Day",
            "theme.night": "Night",
            # ---- "Windows" submenu ----
            "windows.minimize_to_tray": "Minimize and close to tray",
            "windows.remember_pos": "Remember window position",
            "windows.start_with_windows": "Start with Windows",
            "windows.start_minimized": "Start minimized",
            # ---- Grid ----
            "grid.size": "{rows}×{cols}",
            "grid.shrink.title": "Shrink grid",
            "grid.shrink.msg": (
                "Shrinking the grid to {rows}×{cols} will lose button "
                "assignments outside the new grid. Continue?"
            ),
            "grid.shrink.confirm": "Shrink",
            # ---- Grid tiles and context menu ----
            "tile.assign": "Assign",
            "tile.no_name": "Untitled",
            "tile.admin_suffix": "[Admin]",
            "tile.warn_prefix": "[!] ",
            "ctx.change": "Change assignment...",
            "ctx.reset": "Reset assignment...",
            "ctx.about_service": "About this service",
            # ---- System tray ----
            "tray.open": "Open LauncherPPK",
            "tray.exit": "Exit",
            # ---- "Button assignment" dialog ----
            "dlg.assign.title": "Button assignment",
            "dlg.assign.service_caption": "Action or system service:",
            "dlg.assign.browse": "Browse...",
            "dlg.assign.label_caption": "Button name:",
            "dlg.assign.args_caption": "Launch arguments (optional):",
            "dlg.assign.run_admin": "Run as administrator",
            "dlg.assign.cancel": "Cancel",
            "dlg.assign.save": "Save",
            "dlg.assign.url": "URL (web link)",
            "dlg.assign.url_item": "URL (web link)...",
            "dlg.assign.file_item": "Browse (program or file)...",
            "dlg.assign.url_caption": "Website address (URL):",
            "dlg.assign.file_caption": "Path to program or file:",
            "dlg.assign.service_cmd_caption": "Windows system command:",
            "dlg.assign.file_dialog_title": "Select program or file",
            "dlg.assign.filetype_programs": "Programs and scripts",
            "dlg.assign.filetype_all": "All files",
            "dlg.assign.already_assigned": "{name} (already assigned)",
            "dlg.assign.placeholder": "Select a service, URL or file...",
            "dlg.assign.target_default": "Target / Command:",
            "dlg.assign.file_plain": "Browse (program or file)",
            # ---- Validation and launch errors ----
            "err.choose_action": "Choose an action from the list.",
            "err.service_assigned": "This service is already assigned to another button.",
            "err.url_required": "Enter the website URL.",
            "err.file_required": "Select a program or file via «Browse...».",
            "err.args_quote": "Unclosed double quote (\") found in launch arguments.",
            "err.args_chars": "Launch arguments contain invalid newline characters.",
            "err.path_not_found": "File or command not found:\n{path}",
            "err.access_denied": "Access denied while launching.",
            "err.no_app_for_file": "No app found to open the file:\n{path}",
            "err.network_path": "Network path or network resource name not found:\n{path}",
            "err.launch_failed": "Failed to launch program:\n{details}",
            "err.launch_admin_failed": "Failed to launch program with elevation:\n{details}",
            "err.launch_code": "Windows launch error (code {code}):\n{path}",
            "err.open_url_failed": "Failed to open link:\n{details}",
            "err.bad_slot_data": "Invalid button data.",
            "err.slot_not_assigned": "Button is not assigned.",
            "err.unknown_service": "Unknown system service.",
            "err.no_url": "No URL specified for launching.",
            "err.no_file_path": "No path specified for the program or file.",
            "err.unsupported_kind": "Unsupported assignment type.",
            # ---- Modal dialogs ----
            "dlg.label_warn": "A long name will be shortened on the button",
            "dlg.file_not_found.title": "File not found",
            "dlg.file_not_found.msg": (
                "The specified file or program was not found:\n{path}\n\n"
                "Select an existing file via the «Browse…» button or fix "
                "the path."
            ),
            "dlg.bad_args.title": "Invalid arguments",
            "dlg.reset.title": "Reset assignment",
            "dlg.reset.confirm": "Reset",
            "dlg.reset.msg": "Clear the assignment of button «{name}»?",
            "dlg.reset.default_name": "the selected button",
            "dlg.path_unavailable.title": "Path unavailable",
            "dlg.path_unavailable.msg": (
                "File or program not found at path:\n{path}\n\n"
                "Open the button assignment window to fix it?"
            ),
            "dlg.net_unavailable.title": "Network path unavailable",
            "dlg.net_unavailable.msg": (
                "Network file or folder not found at path:\n{path}\n\n"
                "Open the button assignment window to fix it?"
            ),
            "dlg.net_timeout.msg": (
                "Network resource is not responding (timed out):\n{path}\n\n"
                "Open the button assignment window to fix it?"
            ),
            "dlg.edit": "Edit",
            "dlg.cancel": "Cancel",
            "dlg.ok": "OK",
            "dlg.close": "Close",
            # ---- Export / import settings ----
            "dlg.export.title": "Export settings",
            "dlg.import.title": "Import settings",
            "dlg.filetype_json": "JSON files",
            "dlg.filetype_all": "All files",
            "dlg.export.success": "Settings exported successfully to file:\n{path}",
            "dlg.export.failed": "Failed to export settings.",
            "dlg.import.success": "Settings imported successfully.",
            "dlg.import.failed": "Failed to import settings.",
            "msg.import_autostart_failed": (
                "Settings imported, but failed to update the autostart "
                "settings:\n{details}"
            ),
            "msg.autostart_failed": "Failed to change the autostart settings.",
            "msg.unknown_error": "unknown error",
            "cfg.diag.title": "Configuration diagnostics",
            # ---- "About" dialog ----
            "dlg.about.title": "About",
            "dlg.about.release": "Release date: {date}",
            "dlg.about.description": (
                "A desktop launcher for Windows 10 for quick access to "
                "system utilities, programs, files and web links."
            ),
            "dlg.about.author": "Author: {author}",
            "dlg.about.site": "Website: {site}",
            "dlg.about.license": "License: {license}",
            "about.author": "Author: {author}",
            "about.support": "Support the author — Boosty",
            "about.license": "License: License terms to be determined",
            # ---- Localization recovery (build 14.001) ----
            "loc.error.title": "Localization problem",
            "loc.error.msg": (
                "The localization.json file is corrupted or contains "
                "invalid data.\n\nRestore the default localization "
                "(Русский / English) or exit?"
            ),
            "loc.restore": "Restore",
            "loc.restore_long": "Restore default localization",
            "loc.exit": "Exit",
            "loc.restored": (
                "Default localization restored. Backup of the corrupted "
                "file: {name}"
            ),
            # ---- 18 built-in Windows utilities ----
            "service.devmgmt": "Device Manager",
            "service.control": "Control Panel",
            "service.ncpa": "Network Connections",
            "service.cmd": "Command Prompt",
            "service.regedit": "Registry Editor",
            "service.search": "Windows Search",
            "service.startup": "Startup folder",
            "service.msinfo": "System Information",
            "service.taskmgr": "Task Manager",
            "service.services": "Windows Services",
            "service.diskmgmt": "Disk Management",
            "service.eventvwr": "Event Viewer",
            "service.winver": "About Windows",
            "service.appwiz": "Programs and Features",
            "service.msconfig": "System Configuration",
            "service.taskschd": "Task Scheduler",
            "service.resmon": "Resource Monitor",
            "service.cleanmgr": "Disk Cleanup",
            "service.powercfg": "Power Options",
            "service.mmsys": "Sound Devices",
            "service.rstrui": "System Restore",
            "service.firewall": "Windows Firewall",
            "service.netplwiz": "User Accounts",
            "service.sysdm": "System Properties",
            "service.desk": "Display Settings",
            # ---- Service descriptions (build 15.001) ----
            "service_desc.devmgmt": "View and manage PC hardware, update, roll back, or disable device drivers.",
            "service_desc.control": "Classic Windows Control Panel for accessing legacy system settings and applets.",
            "service_desc.ncpa": "Configure Wi-Fi and Ethernet network adapters, IP addresses, DNS, and connections.",
            "service_desc.cmd": "Windows Command Prompt console for running system commands and batch scripts.",
            "service_desc.regedit": "View and edit the Windows system registry (use with caution).",
            "service_desc.search": "Open built-in Windows File Explorer search for files and folders.",
            "service_desc.startup": "Current user Startup folder: shortcuts placed here launch at sign-in.",
            "service_desc.msinfo": "Detailed summary of hardware, BIOS version, drivers, and Windows configuration.",
            "service_desc.taskmgr": "Monitor CPU, memory, and disk usage, end unresponsive apps, and manage startup items.",
            "service_desc.services": "Manage Windows background services: start, stop, and change startup types.",
            "service_desc.diskmgmt": "Manage hard drive and SSD partitions, format volumes, and assign drive letters.",
            "service_desc.eventvwr": "Windows event logs for troubleshooting system, driver, and application errors.",
            "service_desc.winver": "Display the exact version, build number, and edition of installed Windows.",
            "service_desc.appwiz": "Classic list of installed desktop programs to uninstall, repair, or change them.",
            "service_desc.msconfig": "Configure Windows boot options (including Safe Mode) and startup system services.",
            "service_desc.taskschd": "Create and manage tasks that run automatically on a schedule or event.",
            "service_desc.resmon": "Detailed real-time monitoring of CPU, memory, disk, and network activity.",
            "service_desc.cleanmgr": "Free up disk space by removing temporary files, update cache, and Recycle Bin items.",
            "service_desc.powercfg": "Power plans, display and sleep timeouts, and power button action settings.",
            "service_desc.mmsys": "Configure playback and recording audio devices, microphone levels, and sound formats.",
            "service_desc.rstrui": "Roll back Windows system files and settings to a previous restore point.",
            "service_desc.firewall": "Configure inbound and outbound firewall rules for programs and network ports.",
            "service_desc.netplwiz": "Manage user accounts, passwords, administrator rights, and automatic sign-in.",
            "service_desc.sysdm": "Computer name, environment variables (PATH), virtual memory (page file), and System Protection.",
            "service_desc.desk": "Screen resolution, UI scaling, refresh rate, and multiple monitor configuration.",
            # Build 15.007: hints for the special "URL" and "Browse" list items
            "service_desc.url": "Open the specified web link in your default browser.",
            "service_desc.file": "Launch a selected program, script, document, or media file.",
            # ---- 7 UI_HINTS tips ----
            "hint.drag": "Drag a button with the left mouse button to another grid cell to swap them.",
            "hint.context": "Right-click a tile to change or reset its assignment",
            "hint.grid": "The grid size ranges from 2×2 to 5×5 — button assignments are kept.",
            "hint.themes": "Themes «Standard Windows», «Day» and «Night» are switched in the «Settings ▾» menu.",
            "hint.export": "Export settings saves button assignments to a backup file.",
            "hint.import": "Import settings loads button assignments from a saved file.",
            "hint.esc": "Esc cancels the operation while dragging.",
            # Hover Hint Bar: tip for hovering an empty grid cell
            "hint.hover.empty": "Empty slot — left-click or right-click to assign a program or service",
        },
    },
}


def get_localization_path() -> str:
    """Возвращает полный путь к localization.json рядом с приложением."""
    return os.path.join(get_base_dir(), LOCALIZATION_FILENAME)


def build_default_localization_payload() -> Dict[str, Any]:
    """
    Формирует эталонное содержимое localization.json из BUILTIN_LOCALIZATIONS.

    Возвращает копию структуры {"<код>": {"name": ..., "strings": {...}}} —
    запись выполняется в UTF-8 с ensure_ascii=False и indent=2.
    """
    # Сборка 14.004: служебный ключ "_help" верхнего уровня (памятка о
    # добавлении своего языка); загрузчик игнорирует ключи, начинающиеся "_"
    payload: Dict[str, Any] = {"_help": list(LOCALIZATION_HELP)}
    for code, block in BUILTIN_LOCALIZATIONS.items():
        payload[code] = {
            "name": block["name"],
            "strings": dict(block["strings"]),
        }
    return payload


def _write_default_localization(path: str) -> None:
    """Атомарно записывает эталонный localization.json из BUILTIN_LOCALIZATIONS."""
    tmp_path = path + ".tmp"
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(build_default_localization_payload(), f, ensure_ascii=False, indent=2)
    os.replace(tmp_path, path)


def restore_default_localization(path: Optional[str] = None) -> Tuple[bool, str]:
    """
    Восстанавливает стандартную локализацию из BUILTIN_LOCALIZATIONS.

    Повреждённый (или любой текущий) localization.json сохраняется в
    резервную копию localization.json.bak (старый .bak перезаписывается),
    после чего записывается чистый эталонный файл.

    Возвращает (True, имя_резервной_копии) при успехе либо
    (False, текст_ошибки) при сбое записи.
    """
    loc_path = path or get_localization_path()
    backup_name = LOCALIZATION_BACKUP_FILENAME
    try:
        if os.path.isfile(loc_path) and os.path.getsize(loc_path) > 0:
            backup_path = os.path.join(
                os.path.dirname(os.path.abspath(loc_path)), backup_name
            )
            # copy2 перезаписывает существующий .bak
            shutil.copy2(loc_path, backup_path)
        _write_default_localization(loc_path)
        return True, backup_name
    except OSError as exc:
        return False, f"Не удалось восстановить localization.json:\n{exc}"
    except Exception as exc:
        return False, f"Ошибка восстановления локализации:\n{exc}"


class LocalizationManager:
    """
    Менеджер локализации LauncherPPK (сборка 14.001).

    Загружает localization.json из директории приложения. Если файла нет —
    автоматически создаёт его из BUILTIN_LOCALIZATIONS (ensure_ascii=False,
    indent=2). Если файл повреждён (ошибка JSON, неверная корневая
    структура, отсутствуют оба базовых словаря ru/en или нет ни одного
    валидного языкового блока) — свойство load_error содержит описание
    ошибки, приложение при этом не падает, а в память загружается
    встроенный эталонный словарь как резерв.

    Поддерживает пользовательские языковые блоки вида
    {"name": "...", "strings": {...}} — не более MAX_LANGUAGES языков.
    Слишком длинные переводы автоматически обрезаются по лимитам
    MAX_SHORT_TEXT_LEN / MAX_LONG_TEXT_LEN с многоточием «…».
    """

    def __init__(self) -> None:
        self.languages: Dict[str, Dict[str, str]] = {}
        self.language_names: Dict[str, str] = {}
        self.current: str = DEFAULT_LANGUAGE
        self.load_error: Optional[str] = None
        self.file_created: bool = False

    def load(self, path: Optional[str] = None) -> Optional[str]:
        """
        Загружает localization.json.

        Возвращает None при успехе либо текст ошибки загрузки (файл
        повреждён / не читается) без исключения. При ошибке в память
        загружается встроенный эталонный словарь BUILTIN_LOCALIZATIONS.
        """
        self.load_error = None
        self.file_created = False
        loc_path = path or get_localization_path()

        if not os.path.isfile(loc_path):
            # Файл отсутствует — создаём эталонный localization.json
            try:
                _write_default_localization(loc_path)
                self.file_created = True
            except OSError:
                # Записать файл не удалось — работаем на встроенном словаре
                pass
            self._apply_builtin_to_memory()
            self.current = DEFAULT_LANGUAGE
            return None

        try:
            with open(loc_path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except json.JSONDecodeError as exc:
            return self._fail(
                f"некорректный синтаксис JSON (строка {exc.lineno}, "
                f"позиция {exc.colno})"
            )
        except UnicodeDecodeError:
            return self._fail("неверная кодировка (ожидался UTF-8)")
        except OSError as exc:
            return self._fail(f"не удалось прочитать файл:\n{exc}")

        if not isinstance(data, dict):
            return self._fail("корневой элемент JSON не является объектом")

        languages, names = self._parse_language_blocks(data)
        if not languages:
            return self._fail("в файле нет ни одного валидного языка")
        if DEFAULT_LANGUAGE not in languages and FALLBACK_LANGUAGE not in languages:
            return self._fail("в файле отсутствуют оба базовых словаря (ru и en)")

        # Сборка 14.002: автодополнение недостающих встроенных ключей —
        # защищает интерфейс от «сырых» ключей tr() при устаревшем
        # localization.json, созданном до добавления новых ключей.
        added = self._merge_missing_builtin_keys(languages)

        # Сборка 15.008: актуализация localization.json на диске —
        # если были добавлены новые встроенные ключи либо в файле нет
        # служебной памятки "_help", дописываем их в исходный объект
        # data (значения пользователя и его собственные языки не
        # трогаем) и атомарно сохраняем файл.
        if added or "_help" not in data:
            for code, builtin_block in BUILTIN_LOCALIZATIONS.items():
                block = data.get(code)
                if not isinstance(block, dict):
                    continue
                strings = block.get("strings")
                if not isinstance(strings, dict):
                    continue
                for key, value in builtin_block["strings"].items():
                    if key not in strings:
                        strings[key] = _clamp_translation(key, value)
            if "_help" not in data:
                data["_help"] = LOCALIZATION_HELP
            # Атомарная запись: временный файл + os.replace. Ошибка
            # записи (например, диск только для чтения) запуск не ломает.
            try:
                tmp_path = loc_path + ".tmp"
                with open(tmp_path, "w", encoding="utf-8") as f:
                    json.dump(data, f, ensure_ascii=False, indent=2)
                os.replace(tmp_path, loc_path)
            except OSError:
                pass

        self.languages = languages
        self.language_names = names
        if self.current not in self.languages:
            self.set_language(self.current)
        return None

    @staticmethod
    def _merge_missing_builtin_keys(
        languages: Dict[str, Dict[str, str]],
    ) -> bool:
        """
        Дополняет языковые блоки, загруженные из файла, встроенными ключами.

        Возвращает True, если в словари ru/en был добавлен хотя бы один
        новый ключ из BUILTIN_LOCALIZATIONS, и False, если изменений
        не было. Существующие значения пользователя НИКОГДА не
        перезаписываются. Пользовательские языки, отсутствующие во
        встроенном словаре, не изменяются.
        """
        added = False
        for code, builtin_block in BUILTIN_LOCALIZATIONS.items():
            strings = languages.get(code)
            if strings is None:
                continue
            for key, value in builtin_block["strings"].items():
                if key not in strings:
                    strings[key] = _clamp_translation(key, value)
                    added = True
        return added

    def _fail(self, reason: str) -> str:
        """Фиксирует ошибку загрузки и подгружает встроенный словарь в память."""
        self.load_error = reason
        self._apply_builtin_to_memory()
        if self.current not in self.languages:
            self.set_language(self.current)
        return reason

    def _apply_builtin_to_memory(self) -> None:
        """Загружает BUILTIN_LOCALIZATIONS в память (резерв при ошибке файла)."""
        languages: Dict[str, Dict[str, str]] = {}
        names: Dict[str, str] = {}
        for code, block in BUILTIN_LOCALIZATIONS.items():
            languages[code] = {
                key: _clamp_translation(key, value)
                for key, value in block["strings"].items()
            }
            names[code] = block["name"]
        self.languages = languages
        self.language_names = names

    @staticmethod
    def _parse_language_blocks(
        data: Dict[str, Any],
    ) -> Tuple[Dict[str, Dict[str, str]], Dict[str, str]]:
        """
        Извлекает валидные языковые блоки {"name": "...", "strings": {...}}.

        Принимает не более MAX_LANGUAGES языков. Язык валиден, если его код —
        строка, а блок содержит непустой словарь "strings". Значения переводов
        обрезаются по лимитам длины (_clamp_translation).
        """
        languages: Dict[str, Dict[str, str]] = {}
        names: Dict[str, str] = {}
        for code, block in data.items():
            if len(languages) >= MAX_LANGUAGES:
                break
            if not isinstance(code, str) or not (2 <= len(code) <= 8):
                continue
            # Сборка 14.004: служебные ключи верхнего уровня (начинаются с "_",
            # например "_help") не считаются языками и не вызывают ошибок
            if code.startswith("_"):
                continue
            if not isinstance(block, dict):
                continue
            raw_strings = block.get("strings")
            if not isinstance(raw_strings, dict) or not raw_strings:
                continue
            strings: Dict[str, str] = {}
            for key, value in raw_strings.items():
                if not isinstance(key, str) or not key or not isinstance(value, str):
                    continue
                strings[key] = _clamp_translation(key, value)
            if not strings:
                continue
            languages[code] = strings
            raw_name = block.get("name")
            if isinstance(raw_name, str) and raw_name.strip():
                names[code] = raw_name.strip()[:MAX_SHORT_TEXT_LEN]
            else:
                names[code] = code
        return languages, names

    def set_language(self, code: str) -> str:
        """
        Устанавливает активный язык. При неизвестном коде выполняется
        fallback: en -> ru -> первый доступный язык. Возвращает код
        фактически установленного языка.
        """
        if isinstance(code, str) and code in self.languages:
            self.current = code
        elif FALLBACK_LANGUAGE in self.languages:
            self.current = FALLBACK_LANGUAGE
        elif DEFAULT_LANGUAGE in self.languages:
            self.current = DEFAULT_LANGUAGE
        elif self.languages:
            self.current = next(iter(self.languages))
        else:
            self.current = DEFAULT_LANGUAGE
        return self.current

    def get_language_name(self, code: str) -> str:
        """Возвращает отображаемое название языка (например, «Русский»)."""
        return self.language_names.get(code, code)

    def available_languages(self) -> List[str]:
        """Возвращает список кодов доступных языков в порядке загрузки."""
        return list(self.languages.keys())

    def tr(self, key: str, **kwargs: Any) -> str:
        """
        Переводит ключ локализации.

        Цепочка поиска: активный язык -> "en" -> "ru" -> сам ключ.
        При передаче kwargs выполняется безопасная подстановка через
        .format(**kwargs): при неверных плейсхолдерах в пользовательском
        переводе возвращается исходный текст без форматирования.
        """
        for lang in (self.current, FALLBACK_LANGUAGE, DEFAULT_LANGUAGE):
            strings = self.languages.get(lang)
            if not strings:
                continue
            text = strings.get(key)
            if isinstance(text, str):
                return _apply_translation_format(text, kwargs)
        return key

    def service_name(self, service_id: str) -> str:
        """
        Сборка 14.003: локализованное название встроенной системной утилиты.

        Возвращает перевод ключа "service.<id>" на активном языке; при
        неизвестном идентификаторе — имя службы из SERVICES как резерв.
        """
        text = self.tr(f"service.{service_id}")
        if text != f"service.{service_id}":
            return text
        svc = SERVICES_BY_ID.get(service_id)
        return str(svc["name"]) if svc else service_id


def get_service_name(service_id: str, localization: Optional[LocalizationManager] = None) -> str:
    """
    Сборка 14.003: имя встроенной системной утилиты на активном языке.

    При localization=None используется встроенный эталонный словарь
    BUILTIN_LOCALIZATIONS["ru"] (русскоязычный fallback), затем имя
    службы из SERVICES — имя никогда не остаётся «сырым» ключом.
    """
    key = f"service.{service_id}"
    if localization is not None:
        text = localization.service_name(service_id)
        if text != service_id:
            return text
    ru_strings = BUILTIN_LOCALIZATIONS[DEFAULT_LANGUAGE]["strings"]
    text = ru_strings.get(key)
    if isinstance(text, str):
        return text
    svc = SERVICES_BY_ID.get(service_id)
    return str(svc["name"]) if svc else service_id


def get_service_description(service_id: str, localization: Optional[LocalizationManager] = None) -> str:
    """Возвращает локализованное описание встроенной системной утилиты."""
    key = f"service_desc.{service_id}"
    if localization is not None:
        text = localization.tr(key)
        if text != key:
            return text
    ru_strings = BUILTIN_LOCALIZATIONS[DEFAULT_LANGUAGE]["strings"]
    text = ru_strings.get(key)
    return text if isinstance(text, str) else ""


# Встроенные варианты пометки «запуск от имени администратора»:
# используются для отсечения таких суффиксов от сохранённого названия
# службы перед сравнением со встроенным переводом (сборка 14.003).
SERVICE_ADMIN_SUFFIXES: Tuple[str, ...] = ("[Адм.]", "[Admin]")


def strip_service_admin_suffix(label: str) -> str:
    """Отсекает хвостовую пометку «[Адм.]»/«[Admin]» от названия кнопки."""
    text = str(label).strip()
    for suffix in SERVICE_ADMIN_SUFFIXES:
        if text.endswith(suffix):
            text = text[: -len(suffix)].rstrip()
            break
    return text


def is_default_service_label(service_id: str, label: str) -> bool:
    """
    Возвращает True, если название совпадает с одним из встроенных
    вариантов системной утилиты Windows (перевод service.<id> на ru или
    en либо имя службы из SERVICES). Пустое название тоже считается
    «стандартным».

    Используется, чтобы решить, показывать ли на плитке службы
    автоперевод при смене языка, или сохранять пользовательское
    произвольное имя (сборка 14.003).
    """
    text = strip_service_admin_suffix(label)
    if not text:
        return True
    folded = text.casefold()
    candidates = set()
    key = f"service.{service_id}"
    for lang_data in BUILTIN_LOCALIZATIONS.values():
        value = (lang_data.get("strings") or {}).get(key)
        if isinstance(value, str):
            candidates.add(value.strip().casefold())
    svc = SERVICES_BY_ID.get(service_id)
    if svc:
        candidates.add(str(svc["name"]).strip().casefold())
    return folded in candidates


# Порядок ключей подсказок, строго соответствующий позициям в UI_HINTS.
# Сборка 14.003: основной источник подсказок бегущей строки — ключи "hint.*".
UI_HINT_KEYS: Tuple[str, ...] = (
    "hint.drag",
    "hint.context",
    "hint.grid",
    "hint.themes",
    "hint.export",
    "hint.import",
    "hint.esc",
)


def get_ui_hint_texts(localization: Optional[LocalizationManager] = None) -> Tuple[str, ...]:
    """
    Сборка 14.003: локализованные подсказки для бегущей строки UI_HINTS.

    Для каждого ключа UI_HINT_KEYS берётся перевод на активном языке
    (при localization=None — эталонный словарь ru). Если ключа нет —
    используется исходный текст из UI_HINTS по той же позиции.
    """
    hints: List[str] = []
    for idx, key in enumerate(UI_HINT_KEYS):
        text: Optional[str] = None
        if localization is not None:
            translated = localization.tr(key)
            if translated != key:
                text = translated
        if text is None:
            ru_strings = BUILTIN_LOCALIZATIONS[DEFAULT_LANGUAGE]["strings"]
            candidate = ru_strings.get(key)
            if isinstance(candidate, str):
                text = candidate
        if text is None and idx < len(UI_HINTS):
            text = UI_HINTS[idx]
        hints.append(text if text is not None else key)
    return tuple(hints)
