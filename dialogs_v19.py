# -*- coding: utf-8 -*-
"""
LauncherPPK v19 — модуль диалоговых окон (dialogs_v19.py), релиз 1.0.0.
Содержит:
- модальные диалоги с кнопкой «Отмена» строго крайней справа;
- кастомный выпадающий список выбора действия с защитой от координат (0, 0),
  открытием вверх у нижнего края экрана и послойным закрытием по Esc;
- диалог «Назначение кнопки» (25 встроенных служб Windows 10/11, URL,
  Обзор файла, редактируемое название кнопки, аргументы запуска,
  запуск от имени администратора);
- диалоги «Сброс назначения» и «Уменьшение сетки».
Сборка 15.002: все модальные диалоги переведены на систему локализации —
тексты берутся через активный LocalizationManager (параметр localization)
с безопасным fallback на эталонную русскую локализацию, когда менеджер
не передан; названия встроенных утилит локализованы (ключи service.*).
Сборка 15.004: финальная полировка ветки v15 (изменения интерфейса
отменены в сборке 15.006).
Сборка 15.005: внизу списка добавлен живой футер — локализованное
описание службы (get_service_description()) при наведении курсора на
пункт списка.
Сборка 15.006: финальная чистка UX — кнопка «?» и контейнер selector_row
удалены (справка «Об этой службе» доступна в контекстном меню ПКМ),
выпадающий список снова на всю ширину диалога; фон футера — btn_empty_bg
(контрастен popup_bg во всех темах, в том числе «Ночь»).
Сборка 15.007: живой футер показывает локализованные подсказки
(service_desc.url / service_desc.file) для пунктов «URL» и «Обзор» —
футер заполнен на всех 27 пунктах выпадающего списка.
v19: добавлен модальный темизированный диалог HotkeyDialog для захвата
глобальной горячей клавиши (в стиле игровых настроек управления): крупное
поле-рамка комбинации, мгновенный статус свободен/занят/недопустим,
кнопки «По умолчанию» и «Отключить», приостановка и гарантированное
возобновление активного хоткея на время проверки (on_suspend_hotkey /
on_resume_hotkey).
"""

import ctypes
import os
import tkinter as tk
import webbrowser
from tkinter import filedialog, ttk
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

from core_v19 import (
    APP_AUTHOR,
    APP_BUILD,
    APP_NAME,
    APP_RELEASE_DATE,
    APP_SITE,
    APP_VERSION,
    BUILTIN_LOCALIZATIONS,
    BUTTON_LABEL_WARN_LEN,
    DEFAULT_LANGUAGE,
    KIND_FILE,
    KIND_SERVICE,
    KIND_URL,
    LocalizationManager,
    MAX_BUTTON_LABEL_LEN,
    MOD_ALT,
    MOD_CONTROL,
    MOD_SHIFT,
    MOD_WIN,
    SERVICES,
    SERVICES_BY_ID,
    SUPPORT_URL,
    THEMES,
    derive_file_label,
    derive_url_label,
    format_hotkey,
    get_app_icon_path,
    get_service_description,
    get_service_name,
    is_default_service_label,
    is_slot_target_available,
    is_valid_hotkey,
    make_file_slot,
    make_service_slot,
    make_url_slot,
    normalize_url,
    test_hotkey_available,
    validate_launch_args,
    vk_to_key_name,
)

# Специальные идентификаторы пунктов в выпадающем списке
CHOICE_URL = "__url__"
CHOICE_FILE = "__file__"

FONT_UI = ("Segoe UI", 9)
FONT_UI_BOLD = ("Segoe UI", 9, "bold")
# Сборка 15.005: компактный шрифт футера описаний в выпадающем списке
FONT_UI_SMALL = ("Segoe UI", 8)

# Цвет предупреждающего счётчика символов и подсказки при длинном
# названии кнопки (тёмно-оранжевый/янтарный, читаем во всех трёх темах)
LABEL_WARN_FG = "#C2410C"


def _make_tr(localization: Optional[LocalizationManager]) -> Callable[[str, str], str]:
    """
    Сборка 15.002: возвращает безопасную функцию перевода tr(key, fallback).

    При переданном LocalizationManager переводится через tr() с fallback-
    цепочкой «активный язык → en → ru → сам ключ»; если ключ отсутствует
    (tr вернул сам ключ), используется русское значение по умолчанию.
    При localization=None всегда возвращается русское значение по умолчанию
    (эталонная локализация ru) — диалоги корректны без менеджера.
    """
    if localization is None:
        return lambda key, fallback: fallback
    ru_strings = BUILTIN_LOCALIZATIONS[DEFAULT_LANGUAGE]["strings"]

    def tr(key: str, fallback: str) -> str:
        text = localization.tr(key)
        if text != key:
            return text
        return str(ru_strings.get(key, fallback))

    return tr


def apply_window_icon(window: tk.Misc) -> None:
    """
    Применяет внешнюю иконку приложения (assets/launcher.ico) к окну.

    Для главного окна Tk используется iconbitmap(default=...), для Toplevel —
    iconbitmap(...). Если иконка недоступна или повреждена, ошибка молча
    игнорируется и окно остаётся со стандартной иконкой Tkinter.
    """
    icon_path = get_app_icon_path()
    if not icon_path:
        return
    try:
        if isinstance(window, tk.Tk):
            window.iconbitmap(default=icon_path)
        else:
            window.iconbitmap(icon_path)
    except Exception:
        pass


def center_on_parent(win: tk.Toplevel, parent: tk.Misc) -> None:
    """Центрирует диалог относительно родительского окна без мерцания в (0, 0)."""
    win.update_idletasks()
    w = win.winfo_reqwidth()
    h = win.winfo_reqheight()

    try:
        px = parent.winfo_rootx()
        py = parent.winfo_rooty()
        pw = parent.winfo_width()
        ph = parent.winfo_height()
        x = px + (pw - w) // 2
        y = py + (ph - h) // 2
    except Exception:
        sw = win.winfo_screenwidth()
        sh = win.winfo_screenheight()
        x = (sw - w) // 2
        y = (sh - h) // 2

    sw = win.winfo_screenwidth()
    sh = win.winfo_screenheight()
    x = max(8, min(x, sw - w - 8))
    y = max(8, min(y, sh - h - 40))
    win.geometry(f"{w}x{h}+{x}+{y}")


class CustomDropdownPopup:
    """
    Кастомный выпадающий список поверх модального диалога.
    - Создаётся скрытым (withdraw), позиционируется строго после update_idletasks();
    - Автоматически открывается вверх, если снизу экрана недостаточно места;
    - Закрывается по первому нажатию Esc, не закрывая родительский диалог.
    """

    def __init__(
        self,
        parent_dialog: tk.Toplevel,
        anchor_widget: tk.Widget,
        items: List[Dict[str, Any]],
        selected_key: str,
        theme: Dict[str, str],
        on_select: Callable[[str], None],
        on_close: Callable[[], None],
        localization: Optional[LocalizationManager] = None,
    ) -> None:
        self.parent = parent_dialog
        self.anchor = anchor_widget
        # Сборка 15.006: менеджер локализации для футера описаний
        self.localization = localization
        self.items = items
        self.selected_key = selected_key
        self.theme = theme
        self.on_select = on_select
        self.on_close = on_close
        self._closed = False

        self.popup = tk.Toplevel(parent_dialog)
        self.popup.withdraw()
        self.popup.overrideredirect(True)
        self.popup.configure(bg=theme["border"], padx=1, pady=1)

        inner = tk.Frame(self.popup, bg=theme["popup_bg"])
        inner.pack(fill="both", expand=True)

        # Сборка 15.006: горизонтальный разделитель (1 px) и компактный
        # футер живого описания службы внизу списка. Пакуются первыми
        # (side="bottom"), чтобы прокручиваемый список располагался
        # строго над футером. Фон футера — btn_empty_bg: он контрастно
        # отличается от popup_bg во всех трёх темах (в «Ночи» #252629
        # против #2B2D30), футер чётко отделяется от списка строк.
        footer_h = 48
        footer_bg = theme.get("btn_empty_bg", theme["popup_bg"])
        footer_sep = tk.Frame(inner, height=1, bg=theme["border"])
        footer_sep.pack(side="bottom", fill="x")
        self.footer_box = tk.Frame(inner, bg=footer_bg, height=footer_h)
        self.footer_box.pack(side="bottom", fill="x")
        self.footer_box.pack_propagate(False)
        self.footer_var = tk.StringVar(value="")
        # Сборка 15.006: цвет текста футера — fg для тёмного фона (чёткий
        # контраст в теме «Ночь»), fg_muted для светлых тем.
        try:
            _footer_r = int(footer_bg[1:3], 16)
            footer_fg = theme["fg"] if _footer_r < 128 else theme.get("fg_muted", theme["fg"])
        except (ValueError, IndexError):
            footer_fg = theme["fg"]
        self.footer_lbl = tk.Label(
            self.footer_box,
            textvariable=self.footer_var,
            font=FONT_UI_SMALL,
            fg=footer_fg,
            bg=footer_bg,
            anchor="nw",
            justify="left",
            padx=8,
            pady=5,
            wraplength=280,
        )
        self.footer_lbl.pack(fill="both", expand=True)

        # Прокручиваемая область: не более 12 строк и не более 45% экрана
        max_visible = min(len(items), 12)
        row_h = 25
        screen_h = parent_dialog.winfo_screenheight()
        max_by_screen = max(3, int(screen_h * 0.45) // row_h)
        max_visible = min(max_visible, max_by_screen)
        list_h = max_visible * row_h

        self.canvas = tk.Canvas(
            inner,
            height=list_h,
            bg=theme["popup_bg"],
            highlightthickness=0,
            bd=0,
        )
        self.scrollbar = tk.Scrollbar(
            inner,
            orient="vertical",
            command=self.canvas.yview,
        )
        self.canvas.configure(yscrollcommand=self.scrollbar.set)

        self.canvas.pack(side="left", fill="both", expand=True)
        if len(items) > max_visible:
            self.scrollbar.pack(side="right", fill="y")

        self.list_frame = tk.Frame(self.canvas, bg=theme["popup_bg"])
        self._win_id = self.canvas.create_window((0, 0), window=self.list_frame, anchor="nw")

        self.row_labels: List[Tuple[tk.Label, Dict[str, Any]]] = []
        for item in items:
            key = item["key"]
            text = item["text"]
            disabled = bool(item.get("disabled", False))
            is_sep_before = bool(item.get("sep_before", False))

            if is_sep_before:
                sep = tk.Frame(self.list_frame, height=1, bg=theme["border"])
                sep.pack(fill="x", padx=4, pady=2)

            fg_color = theme["fg_disabled"] if disabled else theme["fg"]
            bg_color = theme["popup_hover"] if (key == selected_key and not disabled) else theme["popup_bg"]

            lbl = tk.Label(
                self.list_frame,
                text="  " + text,
                anchor="w",
                font=FONT_UI_BOLD if key == selected_key else FONT_UI,
                fg=fg_color,
                bg=bg_color,
                height=1,
                pady=3,
                cursor="arrow" if disabled else "hand2",
            )
            lbl.pack(fill="x")
            self.row_labels.append((lbl, item))

            if not disabled:
                # Сборка 15.005: подсветка строки + живое обновление футера
                lbl.bind("<Enter>", lambda e, w=lbl, k=key: self._on_row_enter(w, k))
                lbl.bind(
                    "<Leave>",
                    lambda e, w=lbl, k=key: w.configure(
                        bg=self.theme["popup_hover"] if k == self.selected_key else self.theme["popup_bg"]
                    ),
                )
                lbl.bind("<Button-1>", lambda e, k=key: self._choose(k))

        self.list_frame.update_idletasks()
        self.popup.update_idletasks()

        # Расчёт ширины и высоты после layout
        # Сборка 15.006: ширина берётся по самому полю выпадающего списка
        # (оно снова на всю ширину диалога — контейнер selector_row и
        # кнопка «?» удалены).
        anchor_w = max(self.anchor.winfo_width(), 280)
        sb_w = self.scrollbar.winfo_reqwidth() if len(items) > max_visible else 0
        content_w = max(anchor_w - 2, self.list_frame.winfo_reqwidth() + sb_w)
        self.canvas.configure(width=content_w - sb_w)
        self.canvas.itemconfigure(self._win_id, width=content_w - sb_w)
        # Сборка 15.005: перенос строк футера по фактической ширине списка
        try:
            self.footer_lbl.configure(wraplength=max(content_w - 16, 120))
        except tk.TclError:
            pass
        self.list_frame.update_idletasks()
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))

        total_w = content_w + 2
        # Сборка 15.005: высота футера (48 px) и разделителя (1 px) учтена,
        # чтобы список вместе с футером не выходил за пределы экрана
        total_h = self.list_frame.winfo_reqheight() + 2 + 1 + footer_h
        if len(items) > max_visible:
            total_h = list_h + 2 + 1 + footer_h

        ax = self.anchor.winfo_rootx()
        ay = self.anchor.winfo_rooty()
        ah = self.anchor.winfo_height()
        sh = self.popup.winfo_screenheight()
        sw = self.popup.winfo_screenwidth()

        # Открываем вниз, либо вверх если у нижнего края экрана мало места
        if ay + ah + total_h <= sh - 24:
            py = ay + ah
        elif ay - total_h >= 8:
            py = ay - total_h
        else:
            py = max(8, sh - total_h - 24)

        px = max(8, min(ax, sw - total_w - 8))

        self.popup.geometry(f"{total_w}x{total_h}+{px}+{py}")
        self.popup.deiconify()
        self.popup.lift()
        self.popup.focus_set()

        # Привязки закрытия
        self.popup.bind("<Escape>", self._on_escape)
        self.popup.bind("<MouseWheel>", self._on_mousewheel)
        self.canvas.bind("<MouseWheel>", self._on_mousewheel)
        self._click_bind_id = self.parent.bind("<Button-1>", self._on_parent_click, add="+")
        self._conf_bind_id = self.parent.bind("<Configure>", self._on_parent_move, add="+")

        # Сборка 15.005: при открытии списка сразу показываем описание
        # текущего выделенного пункта в футере
        self._update_footer(self.selected_key)

    def _on_row_enter(self, widget: tk.Label, key: str) -> None:
        """Сборка 15.005: подсветка пункта списка и живое обновление футера."""
        widget.configure(bg=self.theme["popup_hover"])
        self._update_footer(key)

    def _update_footer(self, key: str) -> None:
        """Сборка 15.007: футер с локализованным описанием.

        Для встроенных системных служб (SERVICES_BY_ID) показывает
        get_service_description(service_id); для пунктов «URL» и
        «Обзор» — подсказки service_desc.url / service_desc.file.
        Футер заполнен на всех 27 пунктах списка.
        """
        if key == CHOICE_URL:
            self.footer_var.set(get_service_description("url", self.localization))
        elif key == CHOICE_FILE:
            self.footer_var.set(get_service_description("file", self.localization))
        elif key in SERVICES_BY_ID:
            self.footer_var.set(get_service_description(key, self.localization))
        else:
            self.footer_var.set("")

    def _on_mousewheel(self, event: tk.Event) -> str:
        delta = -1 if event.delta > 0 else 1
        self.canvas.yview_scroll(delta, "units")
        return "break"

    def _on_escape(self, event: Optional[tk.Event] = None) -> str:
        self.close()
        return "break"

    def _on_parent_click(self, event: tk.Event) -> None:
        if self._closed:
            return
        widget = event.widget
        if widget is self.anchor or str(widget).startswith(str(self.anchor)):
            return
        if str(widget).startswith(str(self.popup)):
            return
        self.close()

    def _on_parent_move(self, event: tk.Event) -> None:
        if not self._closed and event.widget is self.parent:
            self.close()

    def _choose(self, key: str) -> None:
        if self._closed:
            return
        self.close()
        self.on_select(key)

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        try:
            if hasattr(self, "_click_bind_id") and self._click_bind_id:
                self.parent.unbind("<Button-1>", self._click_bind_id)
            if hasattr(self, "_conf_bind_id") and self._conf_bind_id:
                self.parent.unbind("<Configure>", self._conf_bind_id)
        except Exception:
            pass
        try:
            self.popup.destroy()
        except Exception:
            pass
        self.on_close()


class AssignDialog:
    """
    Модальный диалог «Назначение кнопки» (v15).
    Поддерживает 25 служб Windows, ввод URL и выбор программы/файла через Обзор,
    а также редактирование названия кнопки, аргументов запуска и флага UAC.
    """

    def __init__(
        self,
        parent: tk.Misc,
        theme_key: str,
        assigned_service_ids: Set[str],
        initial_slot: Optional[Dict[str, Any]] = None,
        localization: Optional[LocalizationManager] = None,
    ) -> None:
        self.parent = parent
        self.theme = THEMES.get(theme_key, THEMES["windows"])
        self.assigned_service_ids = assigned_service_ids
        self.result: Optional[Dict[str, Any]] = None
        self.dropdown: Optional[CustomDropdownPopup] = None
        # Сборка 15.002: функция перевода диалога на активный язык
        # (при localization=None — эталонная русская локализация)
        self._tr = _make_tr(localization)
        # Сохранённый менеджер локализации — для локализованных названий
        # встроенных утилит (get_service_name) в выпадающем списке
        self._localization = localization

        self.selected_key: str = ""
        self._label_manually_edited: bool = False
        self._updating_fields: bool = False

        self.win = tk.Toplevel(parent)
        self.win.withdraw()
        self.win.title(self._tr("dlg.assign.title", "Назначение кнопки"))
        self.win.resizable(False, False)
        self.win.transient(parent)
        self.win.configure(bg=self.theme["bg"], padx=14, pady=12)
        apply_window_icon(self.win)

        self._build_ui()
        self._init_from_slot(initial_slot)
        # Первичная синхронизация счётчика символов с уже заполненным полем
        self._update_label_counter()

        self.win.protocol("WM_DELETE_WINDOW", self._on_cancel)
        self.win.bind("<Escape>", self._on_escape, add="+")
        self.win.bind("<Return>", self._on_return)

        center_on_parent(self.win, parent)
        self.win.deiconify()
        self.win.grab_set()
        self.win.focus_set()
        self.parent.wait_window(self.win)

    def _build_ui(self) -> None:
        t = self.theme

        # 1. Выбор типа / службы
        tk.Label(
            self.win,
            text=self._tr("dlg.assign.service_caption", "Действие или системная служба:"),
            font=FONT_UI_BOLD,
            fg=t["fg"],
            bg=t["bg"],
            anchor="w",
        ).pack(fill="x", pady=(0, 4))

        # Сборка 15.006: поле выпадающего списка снова на всю ширину
        # диалога — контейнер selector_row и кнопка «?» удалены.
        self.selector_frame = tk.Frame(
            self.win,
            bg=t["border"],
            padx=1,
            pady=1,
        )
        self.selector_frame.pack(fill="x", pady=(0, 10))

        self.selector_inner = tk.Frame(
            self.selector_frame,
            bg=t["entry_bg"],
            cursor="hand2",
        )
        self.selector_inner.pack(fill="x")

        self.selector_var = tk.StringVar(
            value=self._tr("dlg.assign.placeholder", "Выберите службу, URL или файл...")
        )
        self.selector_lbl = tk.Label(
            self.selector_inner,
            textvariable=self.selector_var,
            font=FONT_UI,
            fg=t["fg"],
            bg=t["entry_bg"],
            anchor="w",
            padx=8,
            pady=5,
            width=42,
            cursor="hand2",
        )
        self.selector_lbl.pack(side="left", fill="x", expand=True)

        self.arrow_lbl = tk.Label(
            self.selector_inner,
            text="▾",
            font=FONT_UI_BOLD,
            fg=t["fg"],
            bg=t["entry_bg"],
            padx=8,
            pady=5,
            cursor="hand2",
        )
        self.arrow_lbl.pack(side="right")

        for w in (self.selector_inner, self.selector_lbl, self.arrow_lbl):
            w.bind("<Button-1>", self._toggle_dropdown)

        # 2. Объект / Путь / URL
        self.target_caption_var = tk.StringVar(
            value=self._tr("dlg.assign.target_default", "Объект / Команда:")
        )
        tk.Label(
            self.win,
            textvariable=self.target_caption_var,
            font=FONT_UI,
            fg=t["fg"],
            bg=t["bg"],
            anchor="w",
        ).pack(fill="x", pady=(0, 3))

        target_row = tk.Frame(self.win, bg=t["bg"])
        target_row.pack(fill="x", pady=(0, 8))

        self.target_var = tk.StringVar()
        self.target_var.trace_add("write", self._on_target_changed)

        self.target_entry = ttk.Entry(
            target_row,
            textvariable=self.target_var,
            font=FONT_UI,
        )
        self.target_entry.pack(side="left", fill="x", expand=True, ipady=3)

        self.browse_btn = ttk.Button(
            target_row,
            text=self._tr("dlg.assign.browse", "Обзор..."),
            command=self._on_browse_file,
        )
        self.browse_btn.pack(side="right", padx=(6, 0), ipady=1)

        # 3. Название кнопки (заголовок + компактный счётчик символов справа)
        label_header = tk.Frame(self.win, bg=t["bg"])
        label_header.pack(fill="x", pady=(0, 3))

        tk.Label(
            label_header,
            text=self._tr("dlg.assign.label_caption", "Название кнопки:"),
            font=FONT_UI,
            fg=t["fg"],
            bg=t["bg"],
            anchor="w",
        ).pack(side="left")

        self.label_counter_var = tk.StringVar(value=f"0 / {MAX_BUTTON_LABEL_LEN}")
        self.label_counter_lbl = tk.Label(
            label_header,
            textvariable=self.label_counter_var,
            font=FONT_UI,
            fg=t["fg_muted"],
            bg=t["bg"],
        )
        self.label_counter_lbl.pack(side="right")

        self.label_var = tk.StringVar()
        self.label_var.trace_add("write", self._on_label_changed)

        # Жёсткое ограничение длины названия кнопки (MAX_BUTTON_LABEL_LEN)
        # и счётчик символов — единым обработчиком trace_add("write", ...):
        # в отличие от validate="key", это ограничение не сбрасывается
        # при программном изменении поля через .set() (например, при выборе
        # службы из списка) и работает при любом способе ввода и вставки.
        self._label_limit_guard = False
        self.label_var.trace_add("write", self._on_label_var_write)

        self.label_entry = ttk.Entry(
            self.win,
            textvariable=self.label_var,
            font=FONT_UI,
        )
        self.label_entry.pack(fill="x", pady=(0, 2), ipady=3)

        # Строка-подсказка о возможном сокращении названия на кнопке.
        # Виджет присутствует всегда (пустой текст сохраняет высоту),
        # поэтому раскладка диалога не «прыгает» при вводе.
        self.label_warn_var = tk.StringVar(value="")
        tk.Label(
            self.win,
            textvariable=self.label_warn_var,
            font=FONT_UI,
            fg=LABEL_WARN_FG,
            bg=t["bg"],
            anchor="w",
        ).pack(fill="x", pady=(0, 8))

        # 4. Аргументы запуска
        self.args_caption_lbl = tk.Label(
            self.win,
            text=self._tr("dlg.assign.args_caption", "Аргументы запуска (необязательно):"),
            font=FONT_UI,
            fg=t["fg"],
            bg=t["bg"],
            anchor="w",
        )
        self.args_caption_lbl.pack(fill="x", pady=(0, 3))

        self.args_var = tk.StringVar()
        self.args_entry = ttk.Entry(
            self.win,
            textvariable=self.args_var,
            font=FONT_UI,
        )
        self.args_entry.pack(fill="x", pady=(0, 8), ipady=3)

        # 5. Запуск от имени администратора
        self.admin_var = tk.BooleanVar(value=False)
        self.admin_chk = ttk.Checkbutton(
            self.win,
            text=self._tr("dlg.assign.run_admin", "Запуск от имени администратора"),
            variable=self.admin_var,
        )
        self.admin_chk.pack(fill="x", pady=(0, 6))

        # Сообщение об ошибке валидации
        self.error_var = tk.StringVar(value="")
        self.error_lbl = tk.Label(
            self.win,
            textvariable=self.error_var,
            font=FONT_UI,
            fg="#C62828",
            bg=t["bg"],
            anchor="w",
        )
        self.error_lbl.pack(fill="x", pady=(0, 8))

        # 6. Кнопки («Отмена» строго самая правая)
        btn_bar = tk.Frame(self.win, bg=t["bg"])
        btn_bar.pack(fill="x", pady=(2, 0))

        self.cancel_btn = ttk.Button(
            btn_bar,
            text=self._tr("dlg.assign.cancel", "Отмена"),
            width=11,
            command=self._on_cancel,
        )
        self.cancel_btn.pack(side="right")

        self.ok_btn = ttk.Button(
            btn_bar,
            text=self._tr("dlg.assign.save", "Сохранить"),
            width=11,
            command=self._on_save,
            style="Accent.TButton",
        )
        self.ok_btn.pack(side="right", padx=(0, 8))

    def _build_dropdown_items(self) -> List[Dict[str, Any]]:
        items: List[Dict[str, Any]] = []

        # Сначала показываем свободные службы.
        free_services = [
            svc for svc in SERVICES
            if svc["id"] not in self.assigned_service_ids
        ]
        used_services = [
            svc for svc in SERVICES
            if svc["id"] in self.assigned_service_ids
        ]

        for svc in free_services:
            items.append(
                {
                    "key": svc["id"],
                    "text": get_service_name(svc["id"], self._localization),
                    "disabled": False,
                    "sep_before": False,
                }
            )

        # Пользовательские варианты располагаются сразу после свободных служб.
        items.append(
            {
                "key": CHOICE_URL,
                "text": self._tr("dlg.assign.url_item", "URL (веб-ссылка)..."),
                "disabled": False,
                "sep_before": True,
            }
        )
        items.append(
            {
                "key": CHOICE_FILE,
                "text": self._tr("dlg.assign.file_item", "Обзор (программа или файл)..."),
                "disabled": False,
                "sep_before": False,
            }
        )

        # Уже назначенные службы остаются видимыми, но недоступными для выбора.
        # Отделяем их от пользовательских вариантов второй линией.
        for index, svc in enumerate(used_services):
            items.append(
                {
                    "key": svc["id"],
                    "text": self._tr(
                        "dlg.assign.already_assigned",
                        svc["name"] + " (уже назначено)",
                    ).replace("{name}", get_service_name(svc["id"], self._localization)),
                    "disabled": True,
                    "sep_before": index == 0,
                }
            )
        return items

    def _init_from_slot(self, slot: Optional[Dict[str, Any]]) -> None:
        if slot and isinstance(slot, dict):
            kind = slot.get("kind", "")
            if kind == KIND_SERVICE and slot.get("service_id") in SERVICES_BY_ID:
                sid = slot["service_id"]
                self._apply_choice(sid, preserve_existing=True)
                self._updating_fields = True
                # Сборка 15.002: если сохранённое название пусто или совпадает
                # с одним из встроенных переводов утилиты, поле показывает
                # локализованное имя на активном языке, а флаг ручного
                # редактирования не устанавливается — при сохранении такое
                # имя не блокирует автоматический перевод.
                saved_label = str(slot.get("label", "")).strip()
                default_label = not saved_label or is_default_service_label(sid, saved_label)
                if default_label:
                    saved_label = get_service_name(sid, self._localization)
                self.label_var.set(saved_label)
                self.args_var.set(slot.get("args", ""))
                self.admin_var.set(bool(slot.get("admin", False)))
                self._updating_fields = False
                self._label_manually_edited = not default_label
                return
            if kind == KIND_URL:
                self._apply_choice(CHOICE_URL, preserve_existing=True)
                self._updating_fields = True
                self.target_var.set(slot.get("target", ""))
                self.label_var.set(slot.get("label", ""))
                self._updating_fields = False
                self._label_manually_edited = True
                return
            if kind == KIND_FILE:
                self._apply_choice(CHOICE_FILE, preserve_existing=True)
                self._updating_fields = True
                self.target_var.set(slot.get("target", ""))
                self.label_var.set(slot.get("label", ""))
                self.args_var.set(slot.get("args", ""))
                self.admin_var.set(bool(slot.get("admin", False)))
                self._updating_fields = False
                self._label_manually_edited = True
                return

        # По умолчанию выбираем первую свободную службу Windows
        first_free = next(
            (s["id"] for s in SERVICES if s["id"] not in self.assigned_service_ids),
            CHOICE_URL,
        )
        self._apply_choice(first_free, preserve_existing=False)

    def _toggle_dropdown(self, event: Optional[tk.Event] = None) -> str:
        if self.dropdown is not None:
            self.dropdown.close()
            return "break"

        items = self._build_dropdown_items()
        self.dropdown = CustomDropdownPopup(
            parent_dialog=self.win,
            anchor_widget=self.selector_frame,
            items=items,
            selected_key=self.selected_key,
            theme=self.theme,
            on_select=self._on_dropdown_selected,
            on_close=self._on_dropdown_closed,
            # Сборка 15.006: локализация для футера описаний служб
            localization=self._localization,
        )
        return "break"

    def _on_dropdown_closed(self) -> None:
        self.dropdown = None
        try:
            self.win.focus_set()
        except Exception:
            pass

    def _on_dropdown_selected(self, key: str) -> None:
        self.error_var.set("")
        if key == CHOICE_FILE:
            self._apply_choice(CHOICE_FILE, preserve_existing=False)
            self._on_browse_file()
        else:
            self._apply_choice(key, preserve_existing=False)

    def _set_exec_options_visible(self, visible: bool) -> None:
        """
        Скрывает/показывает блок «Аргументы запуска» и чекбокс
        «Запуск от имени администратора». При выборе URL блок скрыт,
        при выборе файла или службы — показан. Виджеты возвращаются
        через before=self.error_lbl, чтобы сохранить исходный порядок.
        Высота окна подстраивается автоматически (geometry("")).
        """
        if visible:
            if not self.args_caption_lbl.winfo_manager():
                self.args_caption_lbl.pack(
                    fill="x", pady=(0, 3), before=self.error_lbl
                )
            if not self.args_entry.winfo_manager():
                self.args_entry.pack(
                    fill="x", pady=(0, 8), ipady=3, before=self.error_lbl
                )
            if not self.admin_chk.winfo_manager():
                self.admin_chk.pack(
                    fill="x", pady=(0, 6), before=self.error_lbl
                )
        else:
            self.args_caption_lbl.pack_forget()
            self.args_entry.pack_forget()
            self.admin_chk.pack_forget()
        self.win.geometry("")

    def _apply_choice(self, key: str, preserve_existing: bool = False) -> None:
        self.selected_key = key
        self._updating_fields = True

        if key == CHOICE_URL:
            self.selector_var.set(self._tr("dlg.assign.url", "URL (веб-ссылка)"))
            self.target_caption_var.set(
                self._tr("dlg.assign.url_caption", "Адрес веб-сайта (URL):")
            )
            self.target_entry.configure(state="normal")
            self.browse_btn.configure(state="disabled")
            self.args_entry.configure(state="disabled")
            self.admin_chk.configure(state="disabled")
            self._set_exec_options_visible(False)
            if not preserve_existing:
                self.target_var.set("https://")
                self.label_var.set("")
                self.args_var.set("")
                self.admin_var.set(False)
                self._label_manually_edited = False
            self._updating_fields = False
            self.target_entry.focus_set()
            self.target_entry.icursor("end")
            return

        if key == CHOICE_FILE:
            self.selector_var.set(
                self._tr("dlg.assign.file_plain", "Обзор (программа или файл)")
            )
            self.target_caption_var.set(
                self._tr("dlg.assign.file_caption", "Путь к программе или файлу:")
            )
            self.target_entry.configure(state="normal")
            self.browse_btn.configure(state="normal")
            self.args_entry.configure(state="normal")
            self.admin_chk.configure(state="normal")
            self._set_exec_options_visible(True)
            if not preserve_existing:
                self.target_var.set("")
                self.label_var.set("")
                self.args_var.set("")
                self.admin_var.set(False)
                self._label_manually_edited = False
            self._updating_fields = False
            return

        svc = SERVICES_BY_ID.get(key)
        if svc:
            self.selector_var.set(get_service_name(key, self._localization))
            self.target_caption_var.set(
                self._tr("dlg.assign.service_cmd_caption", "Системная команда Windows:")
            )
            self.target_entry.configure(state="normal")
            self.target_var.set(svc["cmd"])
            self.target_entry.configure(state="disabled")
            self.browse_btn.configure(state="disabled")
            self.args_entry.configure(state="normal")
            self.admin_chk.configure(state="normal")
            self._set_exec_options_visible(True)
            if not preserve_existing:
                self.label_var.set(get_service_name(key, self._localization))
                self.args_var.set(svc["args"])
                self.admin_var.set(bool(svc["admin"]))
                self._label_manually_edited = False

        self._updating_fields = False

    def _on_browse_file(self) -> None:
        chosen = filedialog.askopenfilename(
            parent=self.win,
            title=self._tr("dlg.assign.file_dialog_title", "Выберите программу или файл"),
            filetypes=[
                (
                    self._tr("dlg.assign.filetype_programs", "Программы и скрипты"),
                    "*.exe;*.bat;*.cmd;*.msc;*.lnk;*.ps1",
                ),
                (self._tr("dlg.assign.filetype_all", "Все файлы"), "*.*"),
            ],
        )
        if chosen:
            norm_path = os.path.normpath(chosen)
            self._updating_fields = True
            self.target_var.set(norm_path)
            if not self._label_manually_edited or not self.label_var.get().strip():
                self.label_var.set(derive_file_label(norm_path))
                self._label_manually_edited = False
            self._updating_fields = False
            self.error_var.set("")

    def _on_target_changed(self, *_: Any) -> None:
        if self._updating_fields or self._label_manually_edited:
            return
        raw = self.target_var.get().strip()
        self._updating_fields = True
        if self.selected_key == CHOICE_URL:
            cleaned = raw.replace("https://", "").replace("http://", "").strip()
            self.label_var.set(derive_url_label(raw) if cleaned else "")
        elif self.selected_key == CHOICE_FILE:
            self.label_var.set(derive_file_label(raw) if raw else "")
        self._updating_fields = False

    def _on_label_changed(self, *_: Any) -> None:
        if self._updating_fields:
            return
        self._label_manually_edited = bool(self.label_var.get().strip())

    def _on_label_var_write(self, *_: Any) -> None:
        """
        Единый обработчик изменения поля «Название кнопки».

        1) Жёстко обрезает значение до MAX_BUTTON_LABEL_LEN символов при
           любом способе изменения (ввод, вставка, программный .set()).
           Флаг _label_limit_guard защищает от рекурсии при собственном .set().
        2) Обновляет счётчик символов и подсказку уже по финальному
           (обрезанному) значению.
        """
        if self._label_limit_guard:
            return
        value = self.label_var.get()
        if len(value) > MAX_BUTTON_LABEL_LEN:
            self._label_limit_guard = True
            try:
                self.label_var.set(value[:MAX_BUTTON_LABEL_LEN])
            finally:
                self._label_limit_guard = False
        self._update_label_counter()

    def _update_label_counter(self, *_: Any) -> None:
        """
        Обновляет счётчик символов «{len} / 48» и подсказку о сокращении.

        При длине более BUTTON_LABEL_WARN_LEN счётчик выделяется
        предупреждающим цветом и показывается подсказка о многоточии
        на кнопке. Вызывается при любом изменении поля, включая
        программные .set() (не зависит от _updating_fields).
        """
        length = len(self.label_var.get())
        self.label_counter_var.set(f"{length} / {MAX_BUTTON_LABEL_LEN}")
        if length > BUTTON_LABEL_WARN_LEN:
            self.label_counter_lbl.configure(fg=LABEL_WARN_FG)
            self.label_warn_var.set(
                self._tr("dlg.label_warn", "Длинное название будет сокращено на кнопке")
            )
        else:
            self.label_counter_lbl.configure(fg=self.theme["fg_muted"])
            self.label_warn_var.set("")

    def _on_escape(self, event: Optional[tk.Event] = None) -> str:
        # Послойная обработка Esc: сначала закрываем открытый список, затем сам диалог
        if self.dropdown is not None:
            self.dropdown.close()
            return "break"
        self._on_cancel()
        return "break"

    def _on_return(self, event: Optional[tk.Event] = None) -> str:
        if self.dropdown is not None:
            return "break"
        self._on_save()
        return "break"

    def _on_save(self) -> None:
        # Страховочная обрезка: название не длиннее MAX_BUTTON_LABEL_LEN
        label_text = self.label_var.get().strip()[:MAX_BUTTON_LABEL_LEN]

        if self.selected_key == CHOICE_URL:
            raw_url = self.target_var.get().strip()
            if not raw_url or raw_url in ("http://", "https://"):
                self.error_var.set(
                    self._tr("err.url_required", "Укажите адрес веб-сайта (URL).")
                )
                self.target_entry.focus_set()
                return
            url = normalize_url(raw_url)
            self.result = make_url_slot(url, label=label_text or None)
            self._close_dialog()
            return

        if self.selected_key == CHOICE_FILE:
            filepath = self.target_var.get().strip().strip('"')
            if not filepath:
                self.error_var.set(
                    self._tr(
                        "err.file_required",
                        "Выберите программу или файл через «Обзор...».",
                    )
                )
                self.target_entry.focus_set()
                return
            # Сборка 12.003: не сохраняем заведомо нерабочее назначение —
            # проверяем существование локального пути (с поддержкой поиска
            # системных команд через shutil.which в is_slot_target_available)
            if not is_slot_target_available(make_file_slot(filepath)):
                # Сборка 12.004: темизированное окно «Файл не найден» вместо
                # системного окна предупреждения Tkinter; Esc закрывает только его,
                # AssignDialog остаётся открытым.
                # Сборка 15.002: текст берётся из локализации (плейсхолдер
                # "{path}" подставляется через .format); русская резервная
                # копия использует позиционный плейсхолдер {0}.
                file_not_found_title = self._tr("dlg.file_not_found.title", "Файл не найден")
                file_not_found_tpl = self._tr(
                    "dlg.file_not_found.msg",
                    "Указанный файл или программа не найдены:\n{0}\n\n"
                    "Выберите существующий файл через кнопку «Обзор…» или "
                    "исправьте путь.",
                )
                try:
                    file_not_found_msg = file_not_found_tpl.format(filepath)
                except (KeyError, IndexError):
                    file_not_found_msg = file_not_found_tpl
                show_warning_dialog(
                    self.win,
                    file_not_found_title,
                    file_not_found_msg,
                    self.theme,
                )
                self.target_entry.focus_set()
                return
            # Сборка 12.005: аргументы запуска проверяем перед сохранением
            args_ok, err_msg = self._validate_args_or_warn()
            if not args_ok:
                return
            self.result = make_file_slot(
                filepath=filepath,
                label=label_text or None,
                args=self.args_var.get().strip(),
                admin=bool(self.admin_var.get()),
            )
            self._close_dialog()
            return

        if self.selected_key in SERVICES_BY_ID:
            if self.selected_key in self.assigned_service_ids:
                self.error_var.set(
                    self._tr(
                        "err.service_assigned",
                        "Эта служба уже назначена на другую кнопку.",
                    )
                )
                return
            # Сборка 12.005: аргументы запуска проверяем перед сохранением
            args_ok, err_msg = self._validate_args_or_warn()
            if not args_ok:
                return
            # Сборка 15.002: если название кнопки совпадает с одним из
            # встроенных переводов утилиты (service.* на ru/en), label не
            # сохраняем — плитка всегда показывает локализованное имя на
            # активном языке; произвольное имя пользователя сохраняется
            # как кастомное и переводом не перезаписывается.
            svc_label = label_text or None
            if label_text and is_default_service_label(self.selected_key, label_text):
                svc_label = None
            self.result = make_service_slot(
                service_id=self.selected_key,
                label=svc_label,
                args=self.args_var.get().strip(),
                admin=bool(self.admin_var.get()),
            )
            self._close_dialog()
            return

        self.error_var.set(
            self._tr("err.choose_action", "Выберите действие из списка.")
        )

    def _validate_args_or_warn(self) -> Tuple[bool, str]:
        """
        Сборка 12.005: проверяет строку аргументов запуска (validate_launch_args
        из core_v17). При ошибке показывает темизированное окно «Некорректные
        аргументы», возвращает фокус в поле аргументов и не даёт закрыть диалог.
        Правила модальных окон сохраняются: Esc закрывает только окно
        предупреждения, AssignDialog остаётся открытым.
        """
        raw_args = self.args_var.get().strip()
        args_ok, err_msg = validate_launch_args(raw_args)
        if not args_ok:
            # Сборка 15.002: локализованный заголовок и текст ошибки
            # (validate_launch_args возвращает русские сообщения — при
            # доступном ключе локализации используется перевод)
            warn_title = self._tr("dlg.bad_args.title", "Некорректные аргументы")
            warn_msg = err_msg
            if '"' in raw_args and raw_args.count('"') % 2 != 0:
                warn_msg = self._tr(
                    "err.args_quote",
                    'В аргументах запуска обнаружена незакрытая двойная кавычка (").',
                )
            elif any(ch in raw_args for ch in ("\r", "\n", "\x00")):
                warn_msg = self._tr(
                    "err.args_chars",
                    "Аргументы запуска содержат недопустимые символы переноса строки.",
                )
            show_warning_dialog(
                self.win,
                warn_title,
                warn_msg,
                self.theme,
            )
            self.args_entry.focus_set()
        return args_ok, err_msg

    def _on_cancel(self) -> None:
        self.result = None
        self._close_dialog()

    def _close_dialog(self) -> None:
        if self.dropdown is not None:
            self.dropdown.close()
        try:
            self.win.grab_release()
        except Exception:
            pass
        try:
            self.win.destroy()
        except Exception:
            pass


def ask_confirm_dialog(
    parent: tk.Misc,
    title: str,
    message: str,
    confirm_text: str,
    theme_key: str,
    localization: Optional[LocalizationManager] = None,
) -> bool:
    """
    Универсальный модальный диалог подтверждения («Сброс назначения», «Уменьшение сетки»).
    Кнопка «Отмена» всегда располагается самой правой, Esc эквивалентен «Отмена».

    Сборка 15.002: активный менеджер локализации localization переводит кнопку
    «Отмена» через tr("dlg.cancel") (при None — по-русски). Текст кнопки
    подтверждения передаётся вызывающей стороной уже локализованным.
    """
    theme = THEMES.get(theme_key, THEMES["windows"])
    tr_msg = _make_tr(localization)
    answer = {"ok": False}

    win = tk.Toplevel(parent)
    win.withdraw()
    win.title(title)
    win.resizable(False, False)
    win.transient(parent)
    win.configure(bg=theme["bg"], padx=16, pady=14)
    apply_window_icon(win)

    tk.Label(
        win,
        text=message,
        font=FONT_UI,
        fg=theme["fg"],
        bg=theme["bg"],
        justify="left",
        wraplength=340,
        anchor="w",
    ).pack(fill="x", pady=(0, 14))

    btn_bar = tk.Frame(win, bg=theme["bg"])
    btn_bar.pack(fill="x")

    def on_cancel(event: Optional[tk.Event] = None) -> str:
        answer["ok"] = False
        try:
            win.grab_release()
        except Exception:
            pass
        win.destroy()
        return "break"

    def on_confirm(event: Optional[tk.Event] = None) -> str:
        answer["ok"] = True
        try:
            win.grab_release()
        except Exception:
            pass
        win.destroy()
        return "break"

    cancel_btn = ttk.Button(
        btn_bar,
        text=tr_msg("dlg.cancel", "Отмена"),
        width=11,
        command=on_cancel,
    )
    cancel_btn.pack(side="right")

    confirm_btn = ttk.Button(
        btn_bar,
        text=confirm_text,
        width=11,
        command=on_confirm,
        style="Accent.TButton",
    )
    confirm_btn.pack(side="right", padx=(0, 8))

    win.protocol("WM_DELETE_WINDOW", on_cancel)
    win.bind("<Escape>", on_cancel)
    win.bind("<Return>", on_confirm)

    center_on_parent(win, parent)
    win.deiconify()
    win.grab_set()
    win.focus_set()
    parent.wait_window(win)
    return answer["ok"]


def show_message_dialog(
    parent: tk.Misc,
    title: str,
    message: str,
    theme: Dict[str, str],
    kind: str = "warning",
    localization: Optional[LocalizationManager] = None,
) -> None:
    """
    Универсальный темизированный информационный диалог с одной кнопкой.

    Сборка 12.007: обобщение show_warning_dialog() для замены ВСЕХ системных
    системных диалогов Tkinter (showinfo / showerror / showwarning). Полностью
    оформляется в цветах переданной темы («Стандартная Windows», «День»,
    «Ночь»): фон окна — theme["bg"], панель сообщения — theme["panel_bg"]
    в рамке theme["border"], кнопка — акцентная theme["accent"]. Иконка
    приложения — через apply_window_icon, окно центрируется над родительским
    (center_on_parent) и модально (grab_set()). Закрывается по кнопке
    («Закрыть» при kind="warning" и «ОК» при kind="info"), клавишам Esc и
    Enter и крестику; после закрытия фокус возвращается в родительское окно.

    Аргументы:
        parent — родительское окно;
        title  — заголовок диалога;
        message — текст сообщения (переносы строк сохраняются);
        theme  — словарь темы оформления из core_v17.THEMES;
        kind   — тип сообщения: "warning" (кнопка «Закрыть», по умолчанию)
                 или "info" (кнопка «ОК»).
        localization — сборка 15.002: активный менеджер локализации для
                 перевода кнопки «Закрыть» / «ОК» (при None — по-русски).
    """
    tr_msg = _make_tr(localization)
    if kind == "info":
        btn_text = tr_msg("dlg.ok", "ОК")
    else:
        btn_text = tr_msg("dlg.close", "Закрыть")
    win = tk.Toplevel(parent)
    win.withdraw()
    win.title(title)
    win.resizable(False, False)
    win.transient(parent)
    win.configure(bg=theme["bg"], padx=16, pady=14)
    apply_window_icon(win)

    # Панель сообщения в рамке цвета темы
    panel = tk.Frame(win, bg=theme["border"], padx=1, pady=1)
    panel.pack(fill="x", pady=(0, 12))
    inner = tk.Frame(panel, bg=theme["panel_bg"], padx=12, pady=10)
    inner.pack(fill="x")

    tk.Label(
        inner,
        text=message,
        font=FONT_UI,
        fg=theme["fg"],
        bg=theme["panel_bg"],
        justify="left",
        wraplength=320,
        anchor="w",
    ).pack(fill="x")

    btn_bar = tk.Frame(win, bg=theme["bg"])
    btn_bar.pack(fill="x")

    def on_close(event: Optional[tk.Event] = None) -> str:
        try:
            win.grab_release()
        except Exception:
            pass
        win.destroy()
        return "break"

    ttk.Button(
        btn_bar,
        text=btn_text,
        width=11,
        command=on_close,
        style="Accent.TButton",
    ).pack(side="right")

    win.protocol("WM_DELETE_WINDOW", on_close)
    win.bind("<Escape>", on_close)
    win.bind("<Return>", on_close)

    center_on_parent(win, parent)
    win.deiconify()
    win.grab_set()
    win.focus_set()
    parent.wait_window(win)

    # Возврат фокуса в родительское окно после закрытия
    try:
        parent.focus_set()
    except Exception:
        pass


def show_warning_dialog(
    parent: tk.Misc,
    title: str,
    message: str,
    theme: Dict[str, str],
    localization: Optional[LocalizationManager] = None,
) -> None:
    """
    Темизированный диалог-предупреждение с одной кнопкой «Закрыть».

    Сборка 12.007: оставлен как алиас show_message_dialog(..., kind="warning")
    для обратной совместимости с кодом, использующим старое имя функции.
    """
    show_message_dialog(parent, title, message, theme, kind="warning", localization=localization)


def show_about_dialog(
    parent: tk.Misc,
    theme_key: str,
    localization: Optional[LocalizationManager] = None,
) -> None:
    """
    Модальный диалог «О программе».

    Кнопка «Закрыть» всегда располагается самой правой; Esc, Enter и крестик
    закрывают окно. Ссылки на сайт и поддержку автора (Boosty) кликабельны
    и открываются в браузере по умолчанию через webbrowser.open.

    Сборка 15.002: все тексты диалога переводятся через активный
    LocalizationManager (при localization=None — эталонная русская
    локализация).
    """
    theme = THEMES.get(theme_key, THEMES["windows"])
    tr_about = _make_tr(localization)

    win = tk.Toplevel(parent)
    win.withdraw()
    win.title(tr_about("dlg.about.title", "О программе"))
    win.resizable(False, False)
    win.transient(parent)
    win.configure(bg=theme["bg"], padx=18, pady=14)
    apply_window_icon(win)

    # Заголовок и крупная строка с названием и версией
    tk.Label(
        win,
        text=f"{APP_NAME} v{APP_VERSION} (build {APP_BUILD})",
        font=("Segoe UI", 13, "bold"),
        fg=theme["fg"],
        bg=theme["bg"],
        anchor="w",
    ).pack(fill="x", pady=(0, 4))

    tk.Label(
        win,
        text=tr_about(
            "dlg.about.release",
            f"Дата выпуска: {APP_RELEASE_DATE}",
        ).replace("{date}", APP_RELEASE_DATE),
        font=FONT_UI,
        fg=theme["fg_muted"],
        bg=theme["bg"],
        anchor="w",
    ).pack(fill="x", pady=(0, 10))

    # Краткое описание приложения
    tk.Label(
        win,
        text=tr_about(
            "dlg.about.description",
            "Настольный лаунчер для Windows 10 для быстрого запуска "
            "системных утилит, программ, файлов и веб-ссылок.",
        ),
        font=FONT_UI,
        fg=theme["fg"],
        bg=theme["bg"],
        justify="left",
        wraplength=380,
        anchor="w",
    ).pack(fill="x", pady=(0, 10))

    # Блок автора и ссылок — две компактные строки:
    # «Автор: … — GitHub» и кликабельная ссылка поддержки Boosty
    links_frame = tk.Frame(win, bg=theme["bg"])
    links_frame.pack(fill="x")

    tk.Label(
        links_frame,
        text=tr_about(
            "about.author",
            f"Автор: {APP_AUTHOR}",
        ).replace("{author}", APP_AUTHOR) + " — ",
        font=FONT_UI,
        fg=theme["fg"],
        bg=theme["bg"],
    ).pack(side="left")

    github_lbl = tk.Label(
        links_frame,
        text="GitHub",
        font=FONT_UI,
        fg=theme.get("icon_accent", theme["accent"]),
        bg=theme["bg"],
        cursor="hand2",
    )
    github_lbl.pack(side="left")

    support_lbl = tk.Label(
        win,
        text=tr_about("about.support", "Поддержать автора — Boosty"),
        font=FONT_UI,
        fg=theme.get("icon_accent", theme["accent"]),
        bg=theme["bg"],
        cursor="hand2",
        anchor="w",
    )
    support_lbl.pack(fill="x")

    # Открытие ссылок в браузере по умолчанию
    github_lbl.bind(
        "<Button-1>",
        lambda _event: webbrowser.open(APP_SITE) or "break",
    )
    support_lbl.bind(
        "<Button-1>",
        lambda _event: webbrowser.open(SUPPORT_URL) or "break",
    )

    # Подчёркивание ссылок при наведении курсора
    hover_font = FONT_UI[:2] + ("underline",)
    for link in (github_lbl, support_lbl):
        link.bind("<Enter>", lambda _e, lbl=link: lbl.configure(font=hover_font))
        link.bind("<Leave>", lambda _e, lbl=link: lbl.configure(font=FONT_UI))

    tk.Label(
        win,
        text=tr_about("about.license", "Лицензия: Условия лицензии уточняются"),
        font=FONT_UI,
        fg=theme["fg"],
        bg=theme["bg"],
        anchor="w",
    ).pack(fill="x", pady=(0, 12))

    # Кнопки («Закрыть» строго самая правая)
    btn_bar = tk.Frame(win, bg=theme["bg"])
    btn_bar.pack(fill="x")

    def on_close(event: Optional[tk.Event] = None) -> str:
        try:
            win.grab_release()
        except Exception:
            pass
        win.destroy()
        return "break"

    ttk.Button(
        btn_bar,
        text=tr_about("dlg.close", "Закрыть"),
        width=11,
        style="Accent.TButton",
        command=on_close,
    ).pack(side="right")

    win.protocol("WM_DELETE_WINDOW", on_close)
    win.bind("<Escape>", on_close)
    win.bind("<Return>", on_close)

    center_on_parent(win, parent)
    win.deiconify()
    win.grab_set()
    win.focus_set()
    parent.wait_window(win)


# ============================================================================
# v19: Модальный темизированный диалог захвата глобальной горячей клавиши
# ============================================================================

# Значения по умолчанию «Ctrl+Alt+Z» — совпадают с hotkey_modifiers /
# hotkey_vk из core_v19.default_config() (3 = MOD_ALT | MOD_CONTROL;
# 90 = виртуальный код клавиши «Z»).
DEFAULT_HOTKEY_MODIFIERS = MOD_CONTROL | MOD_ALT
DEFAULT_HOTKEY_VK = 0x5A  # клавиша «Z»

# Виртуальные коды клавиш, которые могут выступать только в роли
# модификаторов (Shift / Ctrl / Alt слева и справа, клавиши Win).
_MODIFIER_VKS = frozenset(
    (0x10, 0x11, 0x12, 0xA0, 0xA1, 0xA2, 0xA3, 0xA4, 0xA5, 0x5B, 0x5C)
)

# Крупный полужирный шрифт акцентного поля захвата горячей клавиши
FONT_CAPTURE = ("Segoe UI", 13, "bold")


class HotkeyDialog(tk.Toplevel):
    """
    Модальный темизированный диалог захвата глобальной горячей клавиши (v19).

    Стиль — «игровые настройки управления»: крупное акцентное поле-рамка
    отображает текущую комбинацию (например, Ctrl+Alt+Z или «Отключена»),
    под полем — строка мгновенного статуса:
      * свободная комбинация — цвет успеха theme["accent"];
      * занятая комбинация — цвет ошибки theme["fg_error"];
      * недопустимая комбинация (только модификаторы, одиночная буква) —
        предупреждающий цвет LABEL_WARN_FG;
      * отключённый режим и подсказки — приглушённый theme["fg_muted"].

    Перехват нажатий: на Windows event.keycode в Tkinter равен виртуальному
    коду клавиши WinAPI (VK_*), одинаково в русской и английской раскладках.
    Активные модификаторы определяются через GetAsyncKeyState
    (VK_CONTROL 0x11, VK_MENU 0x12, VK_SHIFT 0x10, VK_LWIN 0x5B, VK_RWIN
    0x5C) и дополняются битами event.state — это гарантирует точное
    распознавание даже при нажатии Alt или Win.

    Esc без модификаторов закрывает диалог как «Отмена»; нажатие самой
    клавиши-модификатора показывает промежуточный набор зажатых модификаторов
    со статусом hotkey.status_invalid и блокирует «Сохранить».

    Для валидной комбинации выполняется проверка занятости
    test_hotkey_available() с предварительным вызовом on_suspend_hotkey()
    и обязательным on_resume_hotkey() в finally — активный глобальный
    хоткей никогда не остаётся приостановленным (в том числе при закрытии
    окна по крестику или Esc).

    Атрибут результата:
        self.result — dict {"enabled": bool, "modifiers": int, "vk": int,
        "label": str} при нажатии «Сохранить» и None при отмене.
    """

    def __init__(
        self,
        parent: tk.Misc,
        theme_name: str,
        loc: Optional[LocalizationManager],
        enabled: bool,
        modifiers: int,
        vk: int,
        on_suspend_hotkey: Optional[Callable[[], None]] = None,
        on_resume_hotkey: Optional[Callable[[], None]] = None,
    ) -> None:
        super().__init__(parent)
        self.parent = parent
        self.theme = THEMES.get(theme_name, THEMES["windows"])
        # Сборка 15.002-паттерн: безопасный перевод с fallback на эталонную
        # русскую локализацию (при loc=None — всегда по-русски).
        self._tr = _make_tr(loc)
        self.on_suspend_hotkey = on_suspend_hotkey
        self.on_resume_hotkey = on_resume_hotkey
        self.result: Optional[Dict[str, Any]] = None
        # Ожидающее к сохранению сочетание
        # {"modifiers": int, "vk": int, "label": str} либо None
        # (режим «Отключить» / ещё ничего не нажато).
        self._pending: Optional[Dict[str, Any]] = None
        self._can_save = False

        try:
            self._modifiers = int(modifiers)
        except (TypeError, ValueError):
            self._modifiers = 0
        try:
            self._vk = int(vk)
        except (TypeError, ValueError):
            self._vk = 0

        self.withdraw()
        self.title(self._tr("hotkey.title", "Горячая клавиша вызова"))
        self.resizable(False, False)
        self.transient(parent)
        self.configure(bg=self.theme["bg"], padx=16, pady=14)
        apply_window_icon(self)

        self._build_ui()

        # Первичная проверка текущего состояния: при открытии окна сразу
        # виден актуальный статус (свободен / занят / отключён).
        if enabled and self._modifiers > 0 and self._vk > 0:
            self._check_combo(self._modifiers, self._vk)
        elif enabled:
            # Включено, но передана некорректная комбинация — ждём нажатия.
            self.capture_var.set(self._tr("hotkey.none", "Отключена"))
            self._set_status(
                "hotkey.status_invalid",
                LABEL_WARN_FG,
                "Добавьте Ctrl, Alt, Win или выберите F1–F12",
            )
        else:
            self._show_disabled_state()

        self.protocol("WM_DELETE_WINDOW", self._on_cancel)
        self.bind("<KeyPress>", self._on_key_press)
        self.bind("<Escape>", lambda _e: (self._on_cancel(), "break")[1])
        self.bind("<Return>", self._on_return)

        center_on_parent(self, parent)
        self.deiconify()
        self.grab_set()
        self.focus_set()
        # Блокирующий модальный цикл до закрытия окна (как у AssignDialog).
        self.wait_window(self)

    # ------------------------------------------------------------------
    # Сборка интерфейса
    # ------------------------------------------------------------------

    def _build_ui(self) -> None:
        t = self.theme

        # Заголовок диалога
        tk.Label(
            self,
            text=self._tr("hotkey.title", "Горячая клавиша вызова"),
            font=("Segoe UI", 12, "bold"),
            fg=t["fg"],
            bg=t["bg"],
            anchor="w",
        ).pack(fill="x", pady=(0, 4))

        # Пояснение
        tk.Label(
            self,
            text=self._tr("hotkey.prompt", "Нажмите желаемую комбинацию клавиш:"),
            font=FONT_UI,
            fg=t["fg_muted"],
            bg=t["bg"],
            anchor="w",
        ).pack(fill="x", pady=(0, 10))

        # Крупное акцентное поле-рамка захвата горячей клавиши
        self.capture_var = tk.StringVar(value="")
        self.capture_lbl = tk.Label(
            self,
            textvariable=self.capture_var,
            font=FONT_CAPTURE,
            fg=t["fg"],
            bg=t["entry_bg"],
            relief="solid",
            bd=2,
            highlightthickness=1,
            highlightbackground=t["border"],
            width=22,
            padx=12,
            pady=10,
        )
        self.capture_lbl.pack(fill="x", pady=(0, 6))

        # Строка мгновенного статуса под полем захвата
        self.status_var = tk.StringVar(value="")
        self.status_lbl = tk.Label(
            self,
            textvariable=self.status_var,
            font=FONT_UI,
            fg=t["fg_muted"],
            bg=t["bg"],
            anchor="w",
        )
        self.status_lbl.pack(fill="x", pady=(0, 6))

        # Мелкая подсказка с правилами допустимых комбинаций
        tk.Label(
            self,
            text=self._tr(
                "hotkey.hint_rules",
                "Допустимы сочетания с Ctrl, Alt, Shift, Win "
                "или одиночные F1–F12, Pause.",
            ),
            font=FONT_UI_SMALL,
            fg=t["fg_muted"],
            bg=t["bg"],
            justify="left",
            anchor="w",
            wraplength=300,
        ).pack(fill="x", pady=(0, 12))

        # Двухрядная сетка кнопок равной ширины (uniform — общая
        # ширина колонок 0 и 1). «Отмена» строго в крайней правой ячейке.
        btn_grid = tk.Frame(self, bg=t["bg"])
        btn_grid.pack(fill="x")

        btn_grid.columnconfigure(0, weight=1, uniform="hk_btn")
        btn_grid.columnconfigure(1, weight=1, uniform="hk_btn")

        # Верхний ряд: вспомогательные действия (обычный стиль TButton,
        # растянуты по ширине ячеек sticky="ew").
        ttk.Button(
            btn_grid,
            text=self._tr("hotkey.btn_default", "Назначить (Ctrl+Alt+Z)"),
            command=self._on_default,
        ).grid(row=0, column=0, sticky="ew", padx=(0, 4))

        ttk.Button(
            btn_grid,
            text=self._tr("hotkey.btn_clear", "Отключить"),
            command=self._on_clear,
        ).grid(row=0, column=1, sticky="ew", padx=(4, 0))

        # Тонкий разделитель между вспомогательным и основным рядами.
        ttk.Separator(
            btn_grid,
            orient="horizontal",
        ).grid(row=1, column=0, columnspan=2, sticky="ew", pady=(10, 10))

        # Нижний ряд: основные кнопки («Отмена» строго самая правая).
        self.save_btn = ttk.Button(
            btn_grid,
            text=self._tr("dlg.assign.save", "Сохранить"),
            command=self._on_save,
            style="Accent.TButton",
        )
        self.save_btn.grid(row=2, column=0, sticky="ew", padx=(0, 4))

        self.cancel_btn = ttk.Button(
            btn_grid,
            text=self._tr("dlg.assign.cancel", "Отмена"),
            command=self._on_cancel,
        )
        self.cancel_btn.grid(row=2, column=1, sticky="ew", padx=(4, 0))

    # ------------------------------------------------------------------
    # Служебные методы состояния
    # ------------------------------------------------------------------

    def _set_status(self, key: str, color: str, fallback: str = "") -> None:
        """Устанавливает текст статуса (ключ локализации) и его цвет."""
        self.status_var.set(self._tr(key, fallback or key))
        self.status_lbl.configure(fg=color)

    def _set_save_enabled(self, enabled: bool) -> None:
        """Включает / блокирует кнопку «Сохранить»."""
        self._can_save = bool(enabled)
        self.save_btn.configure(state="normal" if enabled else "disabled")

    def _show_disabled_state(self) -> None:
        """Переводит диалог в отключённое состояние («Отключить» / старт)."""
        self._pending = None
        self.capture_var.set(self._tr("hotkey.none", "Отключена"))
        self._set_status(
            "hotkey.status_disabled",
            self.theme["fg_muted"],
            "Глобальный вызов по клавише будет отключён",
        )
        self._set_save_enabled(True)

    def _suspend_and_restore(self, action: Callable[[], Any]) -> Any:
        """
        Выполняет action() с приостановкой глобальной горячей клавиши.

        До вызова action() вызывает on_suspend_hotkey(), после —
        on_resume_hotkey() даже при исключении (блок finally), чтобы
        активный хоткей никогда не оставался приостановленным.
        """
        suspended = False
        if self.on_suspend_hotkey is not None:
            try:
                self.on_suspend_hotkey()
                suspended = True
            except Exception:
                suspended = False
        try:
            return action()
        finally:
            if suspended and self.on_resume_hotkey is not None:
                try:
                    self.on_resume_hotkey()
                except Exception:
                    pass

    def _check_combo(self, modifiers: int, vk: int) -> None:
        """
        Проверяет комбинацию и обновляет поле захвата, статус и «Сохранить».

        Свободная комбинация — статус hotkey.status_free (цвет успеха) и
        активная кнопка «Сохранить»; занятая — hotkey.status_busy (цвет
        ошибки) и заблокированная «Сохранить». Проверка занятости
        выполняется с приостановкой активного хоткея.
        """
        label = format_hotkey(modifiers, vk)
        self._pending = {"modifiers": modifiers, "vk": vk, "label": label}
        self.capture_var.set(label)
        available = self._suspend_and_restore(
            lambda: test_hotkey_available(modifiers, vk)
        )
        if available:
            self._set_status(
                "hotkey.status_free",
                self.theme["accent"],
                "✓ Комбинация свободна",
            )
            self._set_save_enabled(True)
        else:
            self._set_status(
                "hotkey.status_busy",
                self.theme["fg_error"],
                "⚠ Комбинация занята системой или другой программой",
            )
            self._set_save_enabled(False)

    @staticmethod
    def _pressed_modifiers(event: tk.Event) -> int:
        """
        Считывает зажатые модификаторы: WinAPI GetAsyncKeyState + event.state.

        GetAsyncKeyState надёжно определяет физически удерживаемые клавиши
        даже при нажатии Alt (когда Tkinter не передаёт KeyPress) и Win;
        биты event.state (0x0004 Ctrl, 0x0008 / 0x20000 Alt, 0x0001 Shift)
        дополняют картину. Возвращает битовую маску MOD_* из core_v19.
        """
        mods = 0
        try:
            user32 = ctypes.windll.user32
            if user32.GetAsyncKeyState(0x11) & 0x8000:  # VK_CONTROL
                mods |= MOD_CONTROL
            if user32.GetAsyncKeyState(0x12) & 0x8000:  # VK_MENU (Alt)
                mods |= MOD_ALT
            if user32.GetAsyncKeyState(0x10) & 0x8000:  # VK_SHIFT
                mods |= MOD_SHIFT
            if (user32.GetAsyncKeyState(0x5B) & 0x8000) or (
                user32.GetAsyncKeyState(0x5C) & 0x8000
            ):  # VK_LWIN / VK_RWIN
                mods |= MOD_WIN
        except Exception:
            pass
        # Дополнение битами event.state Tkinter
        try:
            state = int(getattr(event, "state", 0) or 0)
        except (TypeError, ValueError):
            state = 0
        if state & 0x0004:
            mods |= MOD_CONTROL
        if state & 0x0008 or state & 0x20000:
            mods |= MOD_ALT
        if state & 0x0001:
            mods |= MOD_SHIFT
        return mods

    # ------------------------------------------------------------------
    # Обработчики событий
    # ------------------------------------------------------------------

    def _on_key_press(self, event: tk.Event) -> str:
        """Перехват нажатия клавиши: захват комбинации горячей клавиши."""
        try:
            vk = int(getattr(event, "keycode", 0) or 0)
        except (TypeError, ValueError):
            return "break"
        modifiers = self._pressed_modifiers(event)

        # Esc без модификаторов — закрыть диалог как «Отмена»
        if vk == 0x1B and modifiers == 0:
            self._on_cancel()
            return "break"

        # Нажата сама клавиша-модификатор: промежуточный набор зажатых
        # модификаторов (например, Ctrl+Alt+...) и блокировка «Сохранить».
        if vk in _MODIFIER_VKS:
            self._pending = None
            self.capture_var.set(format_hotkey(modifiers, 0) or "…")
            self._set_status(
                "hotkey.status_invalid",
                LABEL_WARN_FG,
                "Добавьте Ctrl, Alt, Win или выберите F1–F12",
            )
            self._set_save_enabled(False)
            return "break"

        # Основная клавиша: проверка допустимости комбинации
        if not is_valid_hotkey(modifiers, vk):
            self._pending = None
            self.capture_var.set(format_hotkey(modifiers, vk))
            self._set_status(
                "hotkey.status_invalid",
                LABEL_WARN_FG,
                "Добавьте Ctrl, Alt, Win или выберите F1–F12",
            )
            self._set_save_enabled(False)
            return "break"

        self._check_combo(modifiers, vk)
        return "break"

    def _on_default(self) -> None:
        """Кнопка «По умолчанию»: Ctrl+Alt+Z с немедленной проверкой."""
        self._check_combo(DEFAULT_HOTKEY_MODIFIERS, DEFAULT_HOTKEY_VK)

    def _on_clear(self) -> None:
        """Кнопка «Отключить»: отключённое состояние, «Сохранить» активна."""
        self._show_disabled_state()

    def _on_save(self) -> None:
        """Кнопка «Сохранить»: формирует self.result и закрывает диалог."""
        if self._pending is not None:
            self.result = {
                "enabled": True,
                "modifiers": self._pending["modifiers"],
                "vk": self._pending["vk"],
                "label": self._pending["label"],
            }
        else:
            # Режим «Отключить»: сохранение отключённого состояния
            self.result = {
                "enabled": False,
                "modifiers": 0,
                "vk": 0,
                "label": self._tr("hotkey.none", "Отключена"),
            }
        self._close()

    def _on_return(self, _event: tk.Event) -> str:
        """Enter сохраняет комбинацию, если кнопка «Сохранить» активна."""
        if self._can_save:
            self._on_save()
        return "break"

    def _on_cancel(self, _event: Optional[tk.Event] = None) -> None:
        """Кнопка «Отмена» / Esc / крестик: результат остаётся None."""
        self._close()

    def _close(self) -> None:
        """
        Гарантированно закрывает диалог.

        Активный глобальный хоткей не может остаться приостановленным:
        каждая пара on_suspend_hotkey / on_resume_hotkey замыкается в
        finally метода _suspend_and_restore, здесь дополнительно снимается
        модальный захват окна и оно уничтожается.
        """
        try:
            self.grab_release()
        except Exception:
            pass
        try:
            self.destroy()
        except Exception:
            pass
