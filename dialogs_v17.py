# -*- coding: utf-8 -*-
"""
LauncherPPK v17 — модуль диалоговых окон (dialogs_v17.py), релиз 1.0.0-beta.2.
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
"""

import os
import tkinter as tk
import webbrowser
from tkinter import filedialog
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

from core_v17 import (
    APP_AUTHOR,
    APP_LICENSE,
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
    SERVICES,
    SERVICES_BY_ID,
    THEMES,
    derive_file_label,
    derive_url_label,
    get_app_icon_path,
    get_service_description,
    get_service_name,
    is_default_service_label,
    is_slot_target_available,
    make_file_slot,
    make_service_slot,
    make_url_slot,
    normalize_url,
    validate_launch_args,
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

        self.target_entry = tk.Entry(
            target_row,
            textvariable=self.target_var,
            font=FONT_UI,
            fg=t["fg"],
            bg=t["entry_bg"],
            disabledforeground=t["fg_muted"],
            disabledbackground=t["entry_disabled_bg"],
            insertbackground=t["fg"],
            relief="solid",
            bd=1,
        )
        self.target_entry.pack(side="left", fill="x", expand=True, ipady=3)

        self.browse_btn = tk.Button(
            target_row,
            text=self._tr("dlg.assign.browse", "Обзор..."),
            font=FONT_UI,
            fg=t["fg"],
            bg=t["btn_bg"],
            activebackground=t["btn_active"],
            activeforeground=t["fg"],
            relief="solid",
            bd=1,
            padx=10,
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

        self.label_entry = tk.Entry(
            self.win,
            textvariable=self.label_var,
            font=FONT_UI,
            fg=t["fg"],
            bg=t["entry_bg"],
            insertbackground=t["fg"],
            relief="solid",
            bd=1,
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
        tk.Label(
            self.win,
            text=self._tr("dlg.assign.args_caption", "Аргументы запуска (необязательно):"),
            font=FONT_UI,
            fg=t["fg"],
            bg=t["bg"],
            anchor="w",
        ).pack(fill="x", pady=(0, 3))

        self.args_var = tk.StringVar()
        self.args_entry = tk.Entry(
            self.win,
            textvariable=self.args_var,
            font=FONT_UI,
            fg=t["fg"],
            bg=t["entry_bg"],
            disabledforeground=t["fg_muted"],
            disabledbackground=t["entry_disabled_bg"],
            insertbackground=t["fg"],
            relief="solid",
            bd=1,
        )
        self.args_entry.pack(fill="x", pady=(0, 8), ipady=3)

        # 5. Запуск от имени администратора
        self.admin_var = tk.BooleanVar(value=False)
        self.admin_chk = tk.Checkbutton(
            self.win,
            text=self._tr("dlg.assign.run_admin", "Запуск от имени администратора"),
            variable=self.admin_var,
            font=FONT_UI,
            fg=t["fg"],
            bg=t["bg"],
            activebackground=t["bg"],
            activeforeground=t["fg"],
            selectcolor=t["entry_bg"],
            disabledforeground=t["fg_disabled"],
            anchor="w",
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

        self.cancel_btn = tk.Button(
            btn_bar,
            text=self._tr("dlg.assign.cancel", "Отмена"),
            font=FONT_UI,
            fg=t["fg"],
            bg=t["btn_bg"],
            activebackground=t["btn_active"],
            activeforeground=t["fg"],
            relief="solid",
            bd=1,
            width=11,
            command=self._on_cancel,
        )
        self.cancel_btn.pack(side="right")

        self.ok_btn = tk.Button(
            btn_bar,
            text=self._tr("dlg.assign.save", "Сохранить"),
            font=FONT_UI_BOLD,
            fg=t["accent_fg"],
            bg=t["accent"],
            activebackground=t["accent"],
            activeforeground=t["accent_fg"],
            relief="solid",
            bd=1,
            width=11,
            command=self._on_save,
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

    cancel_btn = tk.Button(
        btn_bar,
        text=tr_msg("dlg.cancel", "Отмена"),
        font=FONT_UI,
        fg=theme["fg"],
        bg=theme["btn_bg"],
        activebackground=theme["btn_active"],
        activeforeground=theme["fg"],
        relief="solid",
        bd=1,
        width=11,
        command=on_cancel,
    )
    cancel_btn.pack(side="right")

    confirm_btn = tk.Button(
        btn_bar,
        text=confirm_text,
        font=FONT_UI_BOLD,
        fg=theme["accent_fg"],
        bg=theme["accent"],
        activebackground=theme["accent"],
        activeforeground=theme["accent_fg"],
        relief="solid",
        bd=1,
        width=11,
        command=on_confirm,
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

    tk.Button(
        btn_bar,
        text=btn_text,
        font=FONT_UI_BOLD,
        fg=theme["accent_fg"],
        bg=theme["accent"],
        activebackground=theme["accent"],
        activeforeground=theme["accent_fg"],
        relief="solid",
        bd=1,
        width=11,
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
    закрывают окно. Ссылка на сайт кликабельна и открывается в браузере
    по умолчанию через webbrowser.open.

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
        text=f"{APP_NAME} v{APP_VERSION}",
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

    tk.Label(
        win,
        text=tr_about(
            "dlg.about.author",
            f"Автор: {APP_AUTHOR}",
        ).replace("{author}", APP_AUTHOR),
        font=FONT_UI,
        fg=theme["fg"],
        bg=theme["bg"],
        anchor="w",
    ).pack(fill="x")

    # Кликабельная ссылка на сайт / репозиторий
    site_lbl = tk.Label(
        win,
        text=tr_about(
            "dlg.about.site",
            f"Сайт: {APP_SITE}",
        ).replace("{site}", APP_SITE),
        font=FONT_UI,
        fg=theme["accent"],
        bg=theme["bg"],
        cursor="hand2",
        anchor="w",
    )
    site_lbl.pack(fill="x")
    site_lbl.bind(
        "<Button-1>",
        lambda _event: webbrowser.open(APP_SITE) or "break",
    )

    tk.Label(
        win,
        text=tr_about(
            "dlg.about.license",
            f"Лицензия: {APP_LICENSE}",
        ).replace("{license}", APP_LICENSE),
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

    tk.Button(
        btn_bar,
        text=tr_about("dlg.close", "Закрыть"),
        font=FONT_UI_BOLD,
        fg=theme["accent_fg"],
        bg=theme["accent"],
        activebackground=theme["accent"],
        activeforeground=theme["accent_fg"],
        relief="solid",
        bd=1,
        width=11,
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
