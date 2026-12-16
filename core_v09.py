# -*- coding: utf-8 -*-
"""
LauncherPPK v09 — модуль ядра (core_v09.py).
Содержит модели данных, 14 встроенных служб Windows 10, темы оформления,
программную отрисовку иконок 18x18, миграцию и сохранение config.json,
а также запуск служб, локальных программ/файлов и URL.
"""

import ctypes
import json
import os
import subprocess
import sys
import tkinter as tk
import webbrowser
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse

APP_TITLE = "LauncherPPK"
APP_VERSION = "v09"
CONFIG_FILENAME = "config.json"

MIN_GRID = 2
MAX_GRID = 5
DEFAULT_ROWS = 2
DEFAULT_COLS = 2

BUTTON_WIDTH = 188
BUTTON_HEIGHT = 38
ICON_SIZE = 18

# Типы слотов
KIND_EMPTY = "empty"
KIND_SERVICE = "service"
KIND_URL = "url"
KIND_FILE = "file"

# 14 встроенных системных служб Windows 10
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
        "bg": "#F0F0F0",
        "panel_bg": "#E1E1E1",
        "btn_bg": "#FFFFFF",
        "btn_hover": "#E5F1FB",
        "btn_active": "#CCE4F7",
        "btn_empty_bg": "#F7F7F7",
        "border": "#ADADAD",
        "border_focus": "#0078D7",
        "fg": "#1A1A1A",
        "fg_muted": "#6E6E6E",
        "fg_disabled": "#A0A0A0",
        "accent": "#0078D7",
        "accent_fg": "#FFFFFF",
        "entry_bg": "#FFFFFF",
        "entry_disabled_bg": "#EBEBEB",
        "popup_bg": "#FFFFFF",
        "popup_hover": "#E5F1FB",
    },
    "day": {
        "title": "День",
        "bg": "#FCF8E8",
        "panel_bg": "#F3EBC8",
        "btn_bg": "#FFFDF5",
        "btn_hover": "#F7ECC6",
        "btn_active": "#EFE0AD",
        "btn_empty_bg": "#F9F3DC",
        "border": "#C8B98B",
        "border_focus": "#B87A14",
        "fg": "#2E2614",
        "fg_muted": "#7A6D52",
        "fg_disabled": "#AFA388",
        "accent": "#C47F17",
        "accent_fg": "#FFFFFF",
        "entry_bg": "#FFFDF7",
        "entry_disabled_bg": "#EFE8CE",
        "popup_bg": "#FFFDF5",
        "popup_hover": "#F7ECC6",
    },
    "night": {
        "title": "Ночь",
        "bg": "#1E1F22",
        "panel_bg": "#2B2D30",
        "btn_bg": "#2B2D30",
        "btn_hover": "#393B40",
        "btn_active": "#43454A",
        "btn_empty_bg": "#252629",
        "border": "#4E5157",
        "border_focus": "#4C8EDA",
        "fg": "#E6E8EB",
        "fg_muted": "#9AA0A6",
        "fg_disabled": "#666A70",
        "accent": "#3574F0",
        "accent_fg": "#FFFFFF",
        "entry_bg": "#252629",
        "entry_disabled_bg": "#202124",
        "popup_bg": "#2B2D30",
        "popup_hover": "#393B40",
    },
}


def get_base_dir() -> str:
    """Возвращает каталог расположения исполняемого скрипта или EXE."""
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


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
    """Создаёт слот для одной из 14 встроенных системных служб."""
    svc = SERVICES_BY_ID.get(service_id)
    if not svc:
        return make_empty_slot()
    return {
        "kind": KIND_SERVICE,
        "service_id": svc["id"],
        "target": svc["cmd"],
        "label": (label.strip() if isinstance(label, str) and label.strip() else svc["name"]),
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


def default_config() -> Dict[str, Any]:
    """Возвращает конфигурацию по умолчанию (сетка 2x2, стандартная тема)."""
    total = DEFAULT_ROWS * DEFAULT_COLS
    return {
        "version": APP_VERSION,
        "rows": DEFAULT_ROWS,
        "cols": DEFAULT_COLS,
        "theme": "windows",
        "slots": [make_empty_slot() for _ in range(total)],
    }


def load_config(path: Optional[str] = None) -> Dict[str, Any]:
    """Загружает config.json и при необходимости мигрирует его до v09."""
    cfg_path = path or get_config_path()
    if not os.path.exists(cfg_path):
        cfg = default_config()
        save_config(cfg, cfg_path)
        return cfg

    try:
        with open(cfg_path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        cfg = default_config()
        save_config(cfg, cfg_path)
        return cfg

    if not isinstance(data, dict):
        cfg = default_config()
        save_config(cfg, cfg_path)
        return cfg

    rows = data.get("rows", DEFAULT_ROWS)
    cols = data.get("cols", DEFAULT_COLS)
    if not isinstance(rows, int) or not (MIN_GRID <= rows <= MAX_GRID):
        rows = DEFAULT_ROWS
    if not isinstance(cols, int) or not (MIN_GRID <= cols <= MAX_GRID):
        cols = DEFAULT_COLS

    theme = data.get("theme", "windows")
    if theme not in THEMES:
        theme = "windows"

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

    cfg = {
        "version": APP_VERSION,
        "rows": rows,
        "cols": cols,
        "theme": theme,
        "slots": migrated_slots,
    }

    if data.get("version") != APP_VERSION:
        save_config(cfg, cfg_path)

    return cfg


def save_config(cfg: Dict[str, Any], path: Optional[str] = None) -> None:
    """Атомарно сохраняет конфигурацию в config.json."""
    cfg_path = path or get_config_path()
    tmp_path = cfg_path + ".tmp"
    payload = {
        "version": APP_VERSION,
        "rows": int(cfg.get("rows", DEFAULT_ROWS)),
        "cols": int(cfg.get("cols", DEFAULT_COLS)),
        "theme": cfg.get("theme", "windows") if cfg.get("theme") in THEMES else "windows",
        "slots": cfg.get("slots", []),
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
        return _execute_command(target, args, run_admin)

    if kind == KIND_FILE:
        target = str(slot.get("target", "")).strip()
        if not target:
            return False, "Не указан путь к программе или файлу."
        args = str(slot.get("args", "")).strip()
        run_admin = bool(slot.get("admin", False))
        return _execute_command(target, args, run_admin)

    return False, "Неподдерживаемый тип назначения."


def _resolve_windows_shortcut(shortcut_path: str) -> Tuple[str, str, str]:
    """Возвращает (путь к цели, аргументы ярлыка, рабочую папку) через COM IShellLink."""
    if os.name != "nt":
        raise OSError("Ярлыки Windows поддерживаются только в Windows.")

    from ctypes import wintypes

    CLSID_SHELL_LINK = ctypes.c_ubyte * 16
    clsid = CLSID_SHELL_LINK(
        0x01, 0x14, 0x02, 0x00, 0x00, 0x00, 0x00, 0x00,
        0xC0, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x46
    )
    # GUID IShellLinkW: 000214F9-0000-0000-C000-000000000046
    iid_shell_link = CLSID_SHELL_LINK(
        0xF9, 0x14, 0x02, 0x00, 0x00, 0x00, 0x00, 0x00,
        0xC0, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x46
    )
    # GUID IPersistFile: 0000010B-0000-0000-C000-000000000046
    iid_persist_file = CLSID_SHELL_LINK(
        0x0B, 0x01, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
        0xC0, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x46
    )

    ole32 = ctypes.OleDLL("ole32")
    ole32.CoInitializeEx.argtypes = (ctypes.c_void_p, wintypes.DWORD)
    ole32.CoInitializeEx.restype = ctypes.c_long
    ole32.CoCreateInstance.argtypes = (
        ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD,
        ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)
    )
    ole32.CoCreateInstance.restype = ctypes.c_long
    ole32.CoUninitialize.argtypes = ()
    ole32.CoUninitialize.restype = None

    hr_init = ole32.CoInitializeEx(None, 0x2)  # COINIT_APARTMENTTHREADED
    initialized = hr_init in (0, 1)
    shell_link = ctypes.c_void_p()
    persist = ctypes.c_void_p()
    try:
        if hr_init < 0 and hr_init != -2147417850:  # RPC_E_CHANGED_MODE
            raise OSError("Не удалось инициализировать COM (0x%08X)." % (hr_init & 0xFFFFFFFF))
        hr = ole32.CoCreateInstance(
            ctypes.byref(clsid), None, 1, ctypes.byref(iid_shell_link),
            ctypes.byref(shell_link)
        )
        if hr < 0:
            raise OSError("Не удалось открыть ярлык (0x%08X)." % (hr & 0xFFFFFFFF))

        def vtable_function(pointer, index, restype, argtypes):
            vtable = ctypes.cast(pointer, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
            return ctypes.WINFUNCTYPE(restype, *argtypes)(vtable[index])

        query_interface = vtable_function(
            shell_link, 0, ctypes.c_long,
            (ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p))
        )
        hr = query_interface(shell_link, ctypes.byref(iid_persist_file), ctypes.byref(persist))
        if hr < 0:
            raise OSError("Не удалось прочитать ярлык (0x%08X)." % (hr & 0xFFFFFFFF))

        load = vtable_function(
            persist, 5, ctypes.c_long,
            (ctypes.c_void_p, wintypes.LPCWSTR, wintypes.DWORD)
        )
        hr = load(persist, shortcut_path, 0)
        if hr < 0:
            raise OSError("Не удалось загрузить ярлык (0x%08X)." % (hr & 0xFFFFFFFF))

        get_path = vtable_function(
            shell_link, 3, ctypes.c_long,
            (ctypes.c_void_p, wintypes.LPWSTR, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD)
        )
        get_arguments = vtable_function(
            shell_link, 5, ctypes.c_long,
            (ctypes.c_void_p, wintypes.LPWSTR, ctypes.c_int)
        )
        get_working_dir = vtable_function(
            shell_link, 6, ctypes.c_long,
            (ctypes.c_void_p, wintypes.LPWSTR, ctypes.c_int)
        )

        target_buf = ctypes.create_unicode_buffer(32768)
        args_buf = ctypes.create_unicode_buffer(32768)
        work_buf = ctypes.create_unicode_buffer(32768)
        hr = get_path(shell_link, target_buf, len(target_buf), None, 0)
        if hr < 0 or not target_buf.value:
            raise OSError("В ярлыке не указан исполняемый файл.")
        get_arguments(shell_link, args_buf, len(args_buf))
        get_working_dir(shell_link, work_buf, len(work_buf))
        return target_buf.value, args_buf.value, work_buf.value
    finally:
        if persist:
            release = vtable_function(persist, 2, ctypes.c_ulong, (ctypes.c_void_p,))
            release(persist)
        if shell_link:
            release = vtable_function(shell_link, 2, ctypes.c_ulong, (ctypes.c_void_p,))
            release(shell_link)
        if initialized:
            ole32.CoUninitialize()


def _execute_command(target: str, args: str = "", run_admin: bool = False) -> Tuple[bool, str]:
    """Выполняет системную команду или локальный файл в Windows."""
    expanded_target = os.path.expandvars(target).strip()
    launch_args = str(args or "").strip()

    # Апплеты .cpl надёжнее открывать через штатный диспетчер control.exe.
    # Передача .cpl непосредственно в ShellExecuteW на некоторых сборках
    # Windows 10 завершается ошибкой 31 (неверная функция).
    target_lower = expanded_target.lower()
    if target_lower in ("ncpa.cpl", "appwiz.cpl"):
        launch_args = (expanded_target + (" " + launch_args if launch_args else "")).strip()
        expanded_target = "control.exe"

    work_dir = None
    target_exists = os.path.isfile(expanded_target)
    if target_exists:
        work_dir = os.path.dirname(os.path.abspath(expanded_target)) or None

    # Для ярлыков .lnk извлекаем фактическую цель. Это позволяет запускать
    # консольные приложения отдельно от консоли LauncherPPK и глушить их вывод.
    if os.name == "nt" and expanded_target.lower().endswith(".lnk") and target_exists:
        try:
            shortcut_target, shortcut_args, shortcut_work_dir = _resolve_windows_shortcut(expanded_target)
            expanded_target = os.path.expandvars(shortcut_target).strip()
            if shortcut_args:
                launch_args = (shortcut_args + (" " + launch_args if launch_args else "")).strip()
            if shortcut_work_dir:
                work_dir = os.path.expandvars(shortcut_work_dir)
            elif os.path.isfile(expanded_target):
                work_dir = os.path.dirname(os.path.abspath(expanded_target)) or None
            target_exists = os.path.isfile(expanded_target)
        except Exception as exc:
            return False, f"Не удалось обработать ярлык Windows:\n{exc}"

    if os.name == "nt":
        # Локальные EXE запускаем отдельным отсоединённым процессом.
        # Это не позволяет консольному выводу сторонних приложений (например,
        # диагностическим сообщениям CPU-Z) попадать в консоль LauncherPPK.
        # Для runas оставляем ShellExecuteW, поскольку именно он вызывает UAC.
        if target_exists and expanded_target.lower().endswith(".exe") and not run_admin:
            try:
                creation_flags = getattr(subprocess, "DETACHED_PROCESS", 0x00000008)
                creation_flags |= getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200)
                command_line = expanded_target
                if launch_args:
                    command_line += " " + launch_args
                subprocess.Popen(
                    command_line,
                    executable=expanded_target,
                    cwd=work_dir,
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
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
                    if result_code == 2:
                        return False, f"Файл или команда не найдены:\n{expanded_target}"
                    if result_code == 5:
                        return False, "Отказано в доступе при запуске."
                    return False, f"Ошибка запуска Windows (код {result_code}):\n{expanded_target}"
                except Exception as elevated_exc:
                    return False, f"Ошибка запуска программы с повышением прав:\n{elevated_exc}"
            except Exception as exc:
                return False, f"Ошибка запуска программы:\n{exc}"

        verb = "runas" if run_admin else "open"
        try:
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
                if result_code == 2:
                    return False, f"Файл или команда не найдены:\n{expanded_target}"
                if result_code == 5:
                    return False, "Отказано в доступе при запуске."
                return False, f"Ошибка запуска Windows (код {result_code}):\n{expanded_target}"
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
