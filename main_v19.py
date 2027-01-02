# -*- coding: utf-8 -*-
"""
LauncherPPK v19 — главный модуль приложения (main_v19.py), релиз 1.0.0.
Реализует главное окно с фиксированной сеткой (от 2x2 до 5x5),
верхнюю панель «Опции ▾» (размер сетки, тема оформления, выход),
прямоугольные кнопки 188x38 px с программными иконками 18x18 px,
запуск назначенных действий по ЛКМ и редактирование/сброс по ПКМ.
Сборка 13.003: перетаскивание занятых кнопок сетки зажатой ЛКМ
(Drag-and-Drop) с перестановкой слотов через reorder_slots().
Сборка 13.004: периодическая бегущая строка подсказок из UI_HINTS
в верхней панели главного окна (с автопаузой при сворачивании/трее).
Сборка 13.005: защита от запуска второго экземпляра (Single Instance)
с активацией и выводом на передний план уже запущенного окна.
Сборка 14.001: ядро локализации — загрузка localization.json при старте
и темизированный диалог восстановления стандартной локализации при
повреждении файла (перевод виджетов подключается в сборках 14.002–14.003).
Сборка 14.002: перевод главного интерфейса на систему локализации —
кнопка меню «Настройки ▾» (Settings ▾), подменю «Язык» с мгновенным
переключением языка без перезапуска, локализованные меню, плитки,
контекстное меню, трей и уведомления (main.tr()).
Сборка 14.003: перевод всех модальных диалогов (dialogs_v14) на
систему локализации, локализованные подсказки бегущей строки
(get_ui_hint_texts) и локализованные названия встроенных системных
утилит Windows на плитках сетки.
Сборка 15.002: работа с core_v15 и dialogs_v15 — 25 встроенных
системных служб Windows; пункт «Об этой службе» (ctx.about_service)
в контекстном меню ПКМ плитки для слотов типа KIND_SERVICE.
Сборка 16.001: переключение на core_v17 и dialogs_v17 — разделённые
пути для портативного EXE (APP_DIR для config.json/localization.json
и export/import, get_resource_dir() для assets/launcher.ico).
"""

import os
import random
import sys
import time
import tkinter as tk
import webbrowser
from tkinter import filedialog
from tkinter import font as tkfont
from typing import Any, Dict, List, Optional, Set, Tuple

from core_v19 import (
    APP_DIR,
    APP_BUILD,
    APP_TITLE,
    APP_VERSION,
    BUILTIN_LOCALIZATIONS,
    BUTTON_HEIGHT,
    BUTTON_WIDTH,
    DEFAULT_LANGUAGE,
    ICON_SIZE,
    KIND_EMPTY,
    KIND_FILE,
    KIND_SERVICE,
    KIND_URL,
    LocalizationManager,
    MAX_GRID,
    MAX_LANGUAGES,
    MIN_GRID,
    SUPPORT_URL,
    THEMES,
    UI_HINTS,
    SystemTrayIcon,
    acquire_single_instance,
    apply_ttk_theme,
    build_icon,
    build_uac_shield_icon,
    export_config_to_file,
    check_activate_event,
    close_activate_event,
    create_activate_event,
    detect_system_language,
    extract_native_icon,
    format_hotkey,
    get_assigned_service_ids,
    get_running_process_names,
    get_running_script_tokens,
    get_running_service_ids,
    get_service_description,
    get_service_name,
    get_slot_icon_key,
    get_ui_hint_texts,
    GlobalHotkeyListener,
    import_config_from_file,
    launch_slot,
    load_config,
    is_default_service_label,
    is_script_window_running,
    is_slot_target_available,
    is_unc_path,
    check_unc_path_available,
    make_empty_slot,
    release_single_instance,
    reorder_slots,
    resize_slots,
    resolve_slot_process_names,
    resolve_slot_script_tokens,
    restore_default_localization,
    save_config,
    set_windows_autostart,
    signal_existing_instance,
    validate_window_position,
)
from dialogs_v19 import AssignDialog, HotkeyDialog, apply_window_icon, ask_confirm_dialog, show_about_dialog, show_message_dialog, show_warning_dialog

FONT_TOP = ("Segoe UI", 9)
FONT_BTN = ("Segoe UI", 9)
FONT_BTN_EMPTY = ("Segoe UI", 9)

# Геометрия кнопок сетки (сборка 11.002):
# ширина рассчитывается динамически по текстам кнопок в диапазоне
# от BTN_MIN_WIDTH до BTN_MAX_WIDTH пикселей.
BTN_MIN_WIDTH = 155
BTN_MAX_WIDTH = 215
BTN_TWO_LINE_EXTRA = 5  # запас высоты кнопки при переносе названия на 2 строки

# Сборка 13.003: порог смещения мыши (px), после которого нажатие на
# занятую кнопку сетки превращается в перетаскивание (Drag-and-Drop).
DRAG_THRESHOLD = 8

# Сборка 13.004: бегущая строка подсказок в верхней панели.
HINT_AREA_HEIGHT = 20       # высота области подсказок (px)
HINT_FIRST_DELAY_MS = 3500  # пауза перед первым показом после запуска (мс)
HINT_INTERVAL_MS = 25000    # пауза между подсказками (мс)
HINT_SCROLL_STEP_PX = 1     # шаг прокрутки за тик (px)
HINT_SCROLL_MS = 25         # период анимации (мс)
HINT_SKIP_DELAY_MS = 300    # пауза перед следующей подсказкой после клика (мс)

# Текстовый префикс предупреждения о недоступном пути (сборка 12.002):
# используем текстовый префикс «[!] », а не отдельную иконку, чтобы не
# ломать высоту строки Segoe UI на 2-строчных кнопках.
WARN_PREFIX = "[!] "

# Горизонтальные отступы кнопки: левый край, иконка 18x18, зазор, правый край
ICON_LEFT_PAD = 10
ICON_TEXT_GAP = 8
BTN_RIGHT_PAD = 8
BUTTON_CONTENT_OVERHEAD = ICON_LEFT_PAD + ICON_SIZE + ICON_TEXT_GAP + BTN_RIGHT_PAD


def _raw_slot_label(slot: Dict[str, Any], loc: Optional[Any] = None) -> str:
    """
    Возвращает исходный текст кнопки сетки (с пометкой «[Адм.]», если требуется).

    Сборка 14.002: при передаче менеджера локализации loc подписи «Назначить»,
    «Без названия» и пометка «[Адм.]» переводятся через tr(); при loc=None
    используются русские значения по умолчанию (резервные пути отрисовки).
    Сборка 14.003: для слота встроенной службы без пользовательского названия
    отображается локализованное имя системной утилиты (ключ service.*).
    """
    def _t(key: str, fallback: str) -> str:
        if loc is None:
            return fallback
        text = loc.tr(key)
        return text if text != key else fallback

    if not isinstance(slot, dict) or slot.get("kind", KIND_EMPTY) == KIND_EMPTY:
        return _t("tile.assign", "Назначить")
    raw_label = str(slot.get("label", "")).strip()
    # Сборка 14.003: для слота встроенной службы, если сохранённое название
    # пусто или совпадает с одним из встроенных переводов утилиты (service.*
    # на ru/en, с отсечённым суффиксом «[Адм.]»/«[Admin]»), плитка
    # отрисовывается локализованным именем на активном языке; произвольное
    # пользовательское название сохраняется без изменений.
    if (
        slot.get("kind") == "service"
        and str(slot.get("service_id", ""))
        and (
            not raw_label
            or is_default_service_label(str(slot["service_id"]), raw_label)
        )
    ):
        raw_label = get_service_name(str(slot["service_id"]), loc)
    elif not raw_label:
        raw_label = _t("tile.no_name", "Без названия")
    return raw_label


def _ellipsize_text(text: str, font_obj: tkfont.Font, avail_width: int) -> str:
    """Обрезает текст с многоточием «…», чтобы он гарантированно помещался по ширине."""
    if font_obj.measure(text) <= avail_width:
        return text
    ellipsis = "…"
    # Двоичный поиск максимальной длины префикса, помещающейся вместе с «…»
    lo, hi = 0, len(text)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if font_obj.measure(text[:mid] + ellipsis) <= avail_width:
            lo = mid
        else:
            hi = mid - 1
    if lo > 0:
        return text[:lo].rstrip() + ellipsis
    return ellipsis


def _layout_button_label(
    text: str,
    font_obj: tkfont.Font,
    avail_width: int,
) -> Tuple[str, bool]:
    """
    Готовит текст кнопки к отрисовке.

    Возвращает (текст_для_отрисовки, признак_двух_строк):
    - одна строка, если название целиком помещается;
    - две строки с переносом по словам, если в одну не помещается:
      выбирается такое разбиение, при котором обе строки целиком
      помещаются в доступную ширину (наиболее сбалансированное);
    - если текст не умещается даже в две строки, первая строка формируется
      жадно из слов без обрезки, а многоточием «…» помечается ТОЛЬКО вторая
      строка — многоточие в конце первой строки не появляется никогда.
    """
    if font_obj.measure(text) <= avail_width:
        return text, False

    words = text.split()
    if len(words) >= 2:
        # 1. Ищем разбиение, при котором ОБЕ строки целиком помещаются
        #    в доступную ширину. Из подходящих выбираем наиболее
        #    сбалансированное по длине (меньшая максимальная строка,
        #    при равенстве — меньшая разница длин).
        best: Optional[Tuple[Tuple[int, int], str, str]] = None
        for i in range(1, len(words)):
            first = " ".join(words[:i])
            second = " ".join(words[i:])
            w1 = font_obj.measure(first)
            w2 = font_obj.measure(second)
            if w1 > avail_width or w2 > avail_width:
                continue
            key = (max(w1, w2), abs(w1 - w2))
            if best is None or key < best[0]:
                best = (key, first, second)
        if best is not None:
            _, first, second = best
            return f"{first}\n{second}", True

        # 2. Текст не умещается в две строки целиком. Формируем первую
        #    строку жадно: добавляем слова слева направо, пока они
        #    помещаются в доступную ширину БЕЗ многоточия. Многоточие
        #    применяется только ко второй строке (остатку слов).
        first_words: List[str] = []
        while len(first_words) < len(words) - 1:
            candidate = " ".join(first_words + [words[len(first_words)]])
            if font_obj.measure(candidate) <= avail_width:
                first_words.append(words[len(first_words)])
            else:
                break
        if first_words:
            first = " ".join(first_words)
            remainder = " ".join(words[len(first_words):])
            second = _ellipsize_text(remainder, font_obj, avail_width)
            return f"{first}\n{second}", True

        # 3. Даже первое слово длиннее ширины кнопки: обрезаем его
        #    с многоточием на первой строке, остаток переносим на вторую.
        first = _ellipsize_text(words[0], font_obj, avail_width)
        second = _ellipsize_text(" ".join(words[1:]), font_obj, avail_width)
        return f"{first}\n{second}", True

    # Одно сверхдлинное слово — одна строка с обрезкой
    return _ellipsize_text(text, font_obj, avail_width), False


# Модульный кэш 9x9-иконок индикатора (ключ: (state, bg_hex)),
# чтобы не перерисовывать PhotoImage при каждом обновлении плитки.
_LED_ICON_CACHE: Dict[Tuple[str, str], tk.PhotoImage] = {}
# Ссылка на Tk-интерпретатор, для которого построен кэш: при пересоздании
# корневого окна (например, в автотестах) кэш сбрасывается, иначе в новом
# интерпретаторе использовались бы «мёртвые» PhotoImage из старого.
_LED_ICON_ROOT: Optional[tk.Tk] = None


def _build_led_icon(state: str, bg_hex: str) -> tk.PhotoImage:
    """Программно отрисованный круглый светодиод 9x9 px с антиалиасингом.

    state: "on" — горящий фирменный голубой (палитра VS Code),
           "off" — выключенная тёмная стеклянная линза.
    bg_hex: цвет фона кнопки — пиксели вне круга заполняются им, а на границе
            круга смешиваются с ним (идеально гладкий край без «лесенок»).
    Световой блик смещён на 1 пиксель к центру-led: пиксель (4,4),
    мягкое рассеивание правее и ниже центра: пиксели (5,4), (4,5).
    """
    global _LED_ICON_ROOT
    current_root = tk._default_root
    if _LED_ICON_ROOT is not current_root:
        _LED_ICON_CACHE.clear()
        _LED_ICON_ROOT = current_root

    key = (state, bg_hex)
    cached = _LED_ICON_CACHE.get(key)
    if cached is not None:
        return cached

    img = tk.PhotoImage(width=9, height=9)
    cx, cy = 4.0, 4.0
    r = 3.5  # диаметр ~7 px — чёткий, идеально ровный круг

    hex_part = bg_hex.lstrip("#")
    bg_r = int(hex_part[0:2], 16)
    bg_g = int(hex_part[2:4], 16)
    bg_b = int(hex_part[4:6], 16)

    # Оптимизация: цвета пикселей собираются в 9 строк формата "{c1 c2 ...}"
    # и записываются одним вызовом img.put (вместо 81 отдельного вызова).
    rows: List[str] = []
    for y in range(9):
        row_colors: List[str] = []
        for x in range(9):
            d = ((x - cx) ** 2 + (y - cy) ** 2) ** 0.5
            if d > r + 0.6:
                # Прозрачный фон под текущее состояние кнопки.
                row_colors.append(bg_hex)
                continue

            # Цвет тела светодиода.
            if state == "on":
                if d > r - 0.8:
                    fr, fg, fb = 0, 122, 204       # край чуть темнее (#007ACC)
                elif d < 1.8:
                    fr, fg, fb = 77, 184, 255      # центр ярче (#4DB8FF)
                else:
                    fr, fg, fb = 31, 156, 240      # основной (#1F9CF0)
                if (x, y) == (4, 4):
                    fr, fg, fb = 255, 255, 255     # блик (#FFFFFF)
                elif (x, y) in ((5, 4), (4, 5)):
                    fr, fg, fb = 184, 226, 255     # мягкое свечение (#B8E2FF)
            else:
                if d > r - 0.8:
                    fr, fg, fb = 70, 76, 86        # тонкий ободок (#464C56)
                else:
                    fr, fg, fb = 26, 29, 34        # тёмный корпус (#1A1D22)
                if (x, y) == (4, 4):
                    fr, fg, fb = 208, 215, 226     # блик (#D0D7E2)
                elif (x, y) in ((5, 4), (4, 5)):
                    fr, fg, fb = 110, 119, 133     # мягкое свечение (#6E7785)

            # Антиалиасинг на границе круга: смешиваем цвет тела с фоном.
            if d > r - 0.4:
                alpha = max(0.0, min(1.0, (r + 0.6) - d))
                fr = int(round(fr * alpha + bg_r * (1.0 - alpha)))
                fg = int(round(fg * alpha + bg_g * (1.0 - alpha)))
                fb = int(round(fb * alpha + bg_b * (1.0 - alpha)))

            r_ = max(0, min(255, fr))
            g_ = max(0, min(255, fg))
            b_ = max(0, min(255, fb))
            row_colors.append(f"#{r_:02x}{g_:02x}{b_:02x}")
        rows.append("{" + " ".join(row_colors) + "}")

    img.put(" ".join(rows))

    _LED_ICON_CACHE[key] = img
    return img


class GridTile:
    """
    Прямоугольная кнопка сетки фиксированного размера (188x38 px внутри рамки 1 px)
    с программной иконкой 18x18 px слева и подписью.
    """

    def __init__(
        self,
        parent: tk.Widget,
        index: int,
        on_left_click: Any,
        on_right_click: Any,
        on_press: Optional[Any] = None,
        on_motion: Optional[Any] = None,
        on_release: Optional[Any] = None,
        on_hover: Optional[Any] = None,
    ) -> None:
        self.index = index
        self.on_left_click = on_left_click
        self.on_right_click = on_right_click
        # Сборка 13.003: необязательные коллбэки перетаскивания (Drag-and-Drop)
        self.on_press = on_press
        self.on_motion = on_motion
        self.on_release = on_release
        # Hover Hint Bar: коллбэк наведения (index при входе, None при выходе)
        self.on_hover = on_hover
        self._hovered = False
        self._bg_normal = "#FFFFFF"
        self._bg_hover = "#E5F1FB"
        self._bg_active = "#CCE4F7"
        self._icon_ref: Optional[tk.PhotoImage] = None
        self._admin_icon_ref: Optional[tk.PhotoImage] = None

        # Внешняя рамка 1 px
        self.border_frame = tk.Frame(parent, padx=1, pady=1)

        # Внутренняя область строго BUTTON_WIDTH x BUTTON_HEIGHT (188x38 px)
        self.inner = tk.Frame(
            self.border_frame,
            width=BUTTON_WIDTH,
            height=BUTTON_HEIGHT,
            cursor="hand2",
        )
        self.inner.pack_propagate(False)
        self.inner.pack()

        self.icon_lbl = tk.Label(self.inner, bd=0, cursor="hand2")
        self.icon_lbl.pack(side="left", padx=(10, 8), pady=(4, 0))

        self.text_lbl = tk.Label(
            self.inner,
            anchor="w",
            justify="left",
            bd=0,
            cursor="hand2",
        )
        self.text_lbl.pack(side="left", fill="both", expand=True, padx=(0, 8))

        # Иконка щита UAC: создаётся без упаковки и показывается
        # только у слотов с признаком admin=True (см. render())
        self.admin_lbl = tk.Label(self.inner, bd=0, cursor="hand2")

        # Сборка 20: компактный круглый индикатор запущенного процесса (9x9 px).
        # Не пакуется через pack() — показывается через place() только при
        # активном состоянии ("off"/"on"), чтобы не сдвигать иконку, текст и щит UAC.
        # Состояние индикатора: "hidden" (скрыт), "off" (тёмная линза), "on" (голубой).
        # Отрисовка — программный попиксельный PhotoImage со сглаживанием (_build_led_icon).
        self._dot_state: str = "hidden"
        self._dot_off_fill = "#9E9E9E"
        self._dot_off_outline = "#868686"
        self.running_dot = tk.Label(self.inner, bd=0, cursor="hand2")
        self._dot_img_ref: Optional[tk.PhotoImage] = None
        self._current_bg: str = "#FFFFFF"

        for widget in (self.inner, self.icon_lbl, self.text_lbl, self.admin_lbl, self.running_dot):
            widget.bind("<Enter>", self._on_enter)
            widget.bind("<Leave>", self._on_leave)
            widget.bind("<ButtonPress-1>", self._on_press)
            widget.bind("<B1-Motion>", self._on_motion)
            widget.bind("<ButtonRelease-1>", self._on_release)
            widget.bind("<Button-3>", self._on_rclick)

        # Hover Hint Bar: привязка наведения ко ВСЕМ виджетам плитки,
        # включая внешнюю рамку, — подсказка не мигает при переходе
        # курсора с рамки плитки на её текст или иконку
        self._hover_widgets = (
            self.border_frame,
            self.inner,
            self.icon_lbl,
            self.text_lbl,
            self.admin_lbl,
            self.running_dot,
        )
        for widget in self._hover_widgets:
            widget.bind("<Enter>", self._on_hover_enter, add="+")
            widget.bind("<Leave>", self._on_hover_leave, add="+")

    def render(
        self,
        slot: Dict[str, Any],
        theme: Dict[str, str],
        icon_img: tk.PhotoImage,
        layout: Optional[Dict[str, Any]] = None,
        unavailable: bool = False,
        localization: Optional[Any] = None,
        admin_icon: Optional[tk.PhotoImage] = None,
        indicator_state: str = "hidden",
    ) -> None:
        """
        Обновляет внешний вид плитки под текущий слот и тему.

        Параметры layout (если передан) задают единые для всей сетки
        ширину/высоту кнопки, доступную ширину текста и уже подготовленный
        текст подписи (вплоть до переноса на две строки).

        Признак unavailable (сборка 12.002) окрашивает иконку и текст
        кнопки в theme["fg_error"], сохраняя шрифт и геометрию без изменений.
        """
        self._icon_ref = icon_img
        self._admin_icon_ref = admin_icon
        is_empty = not isinstance(slot, dict) or slot.get("kind", KIND_EMPTY) == KIND_EMPTY

        self._bg_normal = theme["btn_empty_bg"] if is_empty else theme["btn_bg"]
        self._bg_hover = theme["btn_hover"]
        self._bg_active = theme["btn_active"]

        if unavailable:
            # Недоступный путь: цвет ошибки во всех темах
            fg_color = theme["fg_error"]
        else:
            fg_color = theme["fg_muted"] if is_empty else theme["fg"]
        font_use = FONT_BTN_EMPTY if is_empty else FONT_BTN

        if layout is not None:
            display_text = str(layout.get("text", ""))
            self.inner.configure(
                width=int(layout.get("width", BUTTON_WIDTH)),
                height=int(layout.get("height", BUTTON_HEIGHT)),
            )
            self.text_lbl.configure(wraplength=int(layout.get("text_avail", BUTTON_WIDTH)))
        else:
            # Резервный вариант без расчёта макета сетки
            # (сборка 14.003: передаётся менеджер локализации для
            # локализованных имён встроенных служб)
            display_text = self._truncate_label(_raw_slot_label(slot, localization))

        self.border_frame.configure(bg=theme["border"])
        self.icon_lbl.configure(image=self._icon_ref, bg=self._bg_normal)
        self.text_lbl.configure(text=display_text, fg=fg_color, font=font_use, bg=self._bg_normal)

        # Иконка щита UAC показывается только у административных слотов
        is_admin = bool(isinstance(slot, dict) and slot.get("admin")) and (admin_icon is not None)
        if is_admin:
            self.admin_lbl.configure(image=self._admin_icon_ref, bg=self._bg_normal)
            if not self.admin_lbl.winfo_manager():
                self.admin_lbl.pack(side="right", padx=(0, 8), pady=(0, 3))
            # Небольшой зазор 4 px между текстом и щитом
            self.text_lbl.pack_configure(padx=(0, 4))
        else:
            if self.admin_lbl.winfo_manager():
                self.admin_lbl.pack_forget()
            self.admin_lbl.configure(image="")
            self.text_lbl.pack_configure(padx=(0, 8))

        self._apply_bg(self._bg_hover if self._hovered else self._bg_normal)

        # Подбор цвета выключенного светодиода по яркости фона кнопки:
        # на тёмных темах точка светлее, на светлых — крупнее темнее.
        try:
            bg_hex = str(theme["btn_bg"]).lstrip("#")
            _r = int(bg_hex[0:2], 16)
            _g = int(bg_hex[2:4], 16)
            _b = int(bg_hex[4:6], 16)
            if (_r * 299 + _g * 587 + _b * 114) / 1000 < 128:
                self._dot_off_fill, self._dot_off_outline = "#4A4A4A", "#5E5E5E"
            else:
                self._dot_off_fill, self._dot_off_outline = "#9E9E9E", "#868686"
        except Exception:
            self._dot_off_fill, self._dot_off_outline = "#9E9E9E", "#868686"

        self.set_indicator_state(indicator_state)

    def _refresh_dot_image(self) -> None:
        """Перерисовывает 9x9-иконку светодиода под текущее состояние и фон.

        Ничего не делает, пока индикатор скрыт: PhotoImage создаётся лениво,
        только когда плитка реально показывает светодиод.
        """
        if self._dot_state == "hidden":
            return
        img = _build_led_icon(self._dot_state, self._current_bg)
        self._dot_img_ref = img
        self.running_dot.configure(image=img, bg=self._current_bg)

    def set_indicator_state(self, state: str) -> None:
        """Сборка 20: задаёт состояние индикатора плитки ("hidden"/"off"/"on").

        Индикатор размещается через place() поверх внутреннего кадра, поэтому
        не сдвигает иконку, текст и щит UAC. "hidden" — индикатор полностью
        скрыт, "off" — выключенная тёмная стеклянная линза, "on" — горящий
        фирменный голубой (VS Code) светодиод с попиксельным сглаживанием.
        """
        if state == "hidden":
            self.running_dot.place_forget()
            self._dot_state = "hidden"
            self.running_dot.configure(image="")
            self._dot_img_ref = None
            return
        self._dot_state = state
        self._refresh_dot_image()
        if not self.running_dot.winfo_manager():
            self.running_dot.place(relx=1.0, rely=0.0, anchor="ne", x=-4, y=4)

    @staticmethod
    def _truncate_label(text: str, max_chars: int = 23) -> str:
        if len(text) <= max_chars:
            return text
        return text[: max_chars - 1].rstrip() + "…"

    def _apply_bg(self, color: str) -> None:
        self.inner.configure(bg=color)
        self.icon_lbl.configure(bg=color)
        self.text_lbl.configure(bg=color)
        self.admin_lbl.configure(bg=color)
        self._current_bg = color
        self.running_dot.configure(bg=color)
        # Сглаженные края светодиода смешаны с фоном кнопки — перерисовываем
        # иконку, чтобы круг идеально сливался с обычным фоном, hover и нажатием.
        self._refresh_dot_image()

    def _on_enter(self, _event: tk.Event) -> None:
        self._hovered = True
        self._apply_bg(self._bg_hover)

    def _on_leave(self, _event: tk.Event) -> None:
        self._hovered = False
        self._apply_bg(self._bg_normal)

    def _on_hover_enter(self, _event: tk.Event) -> None:
        # Hover Hint Bar: вход курсора в пределы плитки — показываем подсказку
        if self.on_hover is not None:
            self.on_hover(self.index)

    def _on_hover_leave(self, event: tk.Event) -> None:
        # Hover Hint Bar: подсказку очищаем, только если курсор действительно
        # покинул пределы плитки (переход между дочерними виджетами игнорируем)
        if self.on_hover is None:
            return
        try:
            under = self.border_frame.winfo_containing(event.x_root, event.y_root)
        except tk.TclError:
            under = None
        if under not in self._hover_widgets:
            self.on_hover(None)

    def _on_press(self, event: tk.Event) -> None:
        self._apply_bg(self._bg_active)
        if self.on_press is not None:
            self.on_press(self, event)

    def _on_motion(self, event: tk.Event) -> None:
        # Сборка 13.003: движение с зажатой ЛКМ обрабатывает LauncherApp
        if self.on_motion is not None:
            self.on_motion(self, event)

    def _on_release(self, event: tk.Event) -> None:
        # Проверяем, что курсор остался в пределах плитки при отпускании ЛКМ
        w = self.inner.winfo_width()
        h = self.inner.winfo_height()
        rx = self.inner.winfo_pointerx() - self.inner.winfo_rootx()
        ry = self.inner.winfo_pointery() - self.inner.winfo_rooty()
        inside = (0 <= rx <= w) and (0 <= ry <= h)
        self._hovered = inside
        self._apply_bg(self._bg_hover if inside else self._bg_normal)
        if self.on_release is not None:
            # Сборка 13.003: решение «запуск или сброс перетаскивания»
            # принимает LauncherApp
            self.on_release(self, event, inside)
        elif inside:
            self.on_left_click(self.index)

    def _on_rclick(self, event: tk.Event) -> None:
        self.on_right_click(self.index, event.x_root, event.y_root)


class LauncherApp:
    """Главное окно приложения LauncherPPK (ветка v14)."""

    def __init__(
        self,
        root: tk.Tk,
        instance_mutex: Any = None,
        activate_event: Any = None,
        localization: Optional[LocalizationManager] = None,
    ) -> None:
        self.root = root
        self.root.withdraw()
        self.root.title(f"{APP_TITLE} {APP_VERSION} (build {APP_BUILD})")
        self.root.resizable(False, False)
        apply_window_icon(self.root)

        # Сборка 13.005: Single Instance — хэндл мьютекса и именованного
        # события активации (неблокируемо опрашивается таймером root.after
        # в главном потоке Tkinter)
        self._instance_mutex = instance_mutex
        self._activate_event = activate_event
        self._activate_poll_id: Optional[str] = None

        # v19: слушатель глобальной горячей клавиши вызова/сворачивания
        # лаунчера (RegisterHotKey через ctypes, core_v19). Создаётся ниже —
        # после загрузки конфигурации, здесь только инициализация состояния.
        self._hotkey_listener: Optional[GlobalHotkeyListener] = None
        self._hotkey_check_after_id: Optional[str] = None
        # v19: отмена отложенной проверки хоткея при уничтоении root —
        # иначе после root.destroy() (который удаляет Tcl-команды callback'а)
        # ожидающий таймер after() срабатывает и даёт в.stderr сообщение
        # «invalid command name» (проявляется в автотестах).
        self.root.bind("<Destroy>", self._on_root_destroy, add="+")

        self.config: Dict[str, Any] = load_config()
        # Сборка 12.006: диагностическое предупреждение load_config() (если
        # config.json был повреждён или содержал некорректные параметры).
        # Служебный ключ "_load_warning" удаляется из конфигурации и далее
        # показывается пользователю отдельным диалогом.
        self._pending_load_warning: Optional[str] = self.config.pop("_load_warning", None)
        # Сборка 14.001: ядро локализации. Активный язык берётся из
        # config.json ("language"); сам localization.json загружается
        # в main() до создания главного окна.
        self.localization: LocalizationManager = (
            localization if localization is not None else LocalizationManager()
        )
        # Сборка 14.004: первый запуск — если в загруженном config.json нет
        # валидного языка, язык интерфейса определяется по языковым
        # настройкам ОС (detect_system_language()) и сразу сохраняется в конфиг.
        raw_language = self.config.get("language")
        if not isinstance(raw_language, str) or not raw_language.strip():
            self.config["language"] = detect_system_language()
            save_config(self.config)
        self.localization.set_language(str(self.config["language"]))
        self.icon_cache: Dict[str, tk.PhotoImage] = {}
        # Иконка щита UAC для слотов с признаком admin=True
        self._uac_shield_icon = build_uac_shield_icon(self.root)
        # Нормализованные пути файлов, для которых не удалось извлечь
        # родную иконку Windows (чтобы не повторять дорогие попытки)
        self._failed_native_icons: set = set()
        self.tiles: List[GridTile] = []
        # Шрифт-измеритель для расчёта ширины кнопок по текстам подписей
        self._label_font = tkfont.Font(font=FONT_BTN)

        # Сборка 13.004: состояние бегущей строки подсказок в верхней панели
        self._hint_font = tkfont.Font(font=FONT_TOP)
        self._hint_item: Optional[int] = None        # id текстового элемента канваса
        self._hint_after_id: Optional[str] = None    # таймер ожидания показа
        self._hint_scroll_id: Optional[str] = None   # таймер тика анимации
        self._hint_x = 0.0                           # центр текста по X в канвасе
        self._hint_text_width = 0                    # ширина текста в px
        self._hint_last_index = -1                   # индекс последней подсказки

        # Сборка 13.003: состояние перетаскивания занятых кнопок (Drag-and-Drop)
        self._drag_pending = False   # ЛКМ нажата на занятой кнопке, перенос ещё не начат
        self._drag_active = False    # перетаскивание активно (смещение >= порога)
        self._drag_source: Optional[int] = None    # индекс исходной ячейки
        self._drag_target: Optional[int] = None    # индекс целевой ячейки под курсором
        self._drag_start: Tuple[int, int] = (0, 0)  # экранные координаты нажатия
        self._drag_plate: Optional[tk.Toplevel] = None  # плавающая мини-плашка
        self._drag_highlight_idx: Optional[int] = None  # подсвеченная целевая ячейка

        # Иконка системного трея. Коллбэки вызываются из фонового Win32-потока,
        # поэтому перенаправляем их в главный цикл Tkinter через root.after.
        self.tray = SystemTrayIcon(
            on_restore=lambda: self.root.after(0, self._tray_restore),
            on_exit=lambda: self.root.after(0, self._quit_app),
        )
        # Сборка 14.002: локализованные надписи меню трея на активном языке
        self.tray.set_menu_labels(
            self.tr("tray.open"), self.tr("tray.exit")
        )

        # Сборка 20: состояние индикаторов запущенных процессов на плитках.
        # Атрибуты создаются до _apply_theme(), который вызывает _refresh_tiles()
        # и, в свою очередь, _update_running_indicators().
        self._proc_poll_id: Optional[str] = None
        # ID отложенного вызова _update_running_indicators (after 15 мс),
        # чтобы окно появлялось мгновенно без опроса процессов в mainloop.
        self._indicator_after_id: Optional[str] = None
        # Сборка 20: состояние индикаторов плиток ("hidden"/"off"/"on")
        # и кэш признаков недоступных слотов из _compute_grid_metrics().
        self._tile_indicator_states: Dict[int, str] = {}
        self._last_unavailable_flags: List[bool] = []
        # Антидребезг: время последнего запуска по индексу плитки.
        self._last_tile_launch_ts: Dict[int, float] = {}

        self._build_layout()
        self._rebuild_grid()
        self._apply_theme()

        # Сборка 20: первый опрос запущенных процессов и запуск планировщика
        self._update_running_indicators()
        self._schedule_process_poll()

        # Первоначальная подгонка окна под текущую сетку (сброс старого размера)
        self._fit_window_to_grid()

        # Восстановление позиции окна после формирования сетки
        self._apply_saved_position_or_center()

        # Аргумент запуска «--minimized»: старт свёрнутым или сразу в трей
        if "--minimized" in sys.argv[1:]:
            if bool(self.config.get("minimize_to_tray", False)):
                self.tray.show()
            else:
                self.root.deiconify()
                self.root.iconify()
        else:
            self.root.deiconify()

        # Сборка 12.006: показ диагностического предупреждения конфигурации
        # после построения главного окна. Если приложение стартует сразу в
        # трее (окно не показывается), предупреждение откладывается до
        # первого разворачивания окна (_tray_restore).
        if (
            self._pending_load_warning
            and not ("--minimized" in sys.argv[1:]
                     and bool(self.config.get("minimize_to_tray", False)))
        ):
            self.root.after(150, self._show_load_warning_dialog)

        # Крестик закрытия и кнопка сворачивания окна
        self.root.protocol("WM_DELETE_WINDOW", self._on_close_window)
        self.root.bind("<Unmap>", self._on_unmap)
        # Сборка 13.004: восстановление окна — возобновление бегущей строки
        self.root.bind("<Map>", self._on_map)

        # Сборка 13.003: безопасная отмена перетаскивания — Esc, потеря
        # фокуса окна и нажатие на кнопку «Опции ▾»
        self.root.bind("<Escape>", self._on_escape_press)
        self.root.bind("<FocusOut>", lambda _e: self._cancel_drag())
        self.options_btn.bind("<ButtonPress-1>", lambda _e: self._cancel_drag())

        # Сборка 13.005: опрос именованного события активации от второй копии
        self._start_activate_event_polling()

        # v19: запуск слушателя глобальной горячей клавиши из конфигурации
        self._start_hotkey_listener()

    @property
    def theme_key(self) -> str:
        key = self.config.get("theme", "windows")
        return key if key in THEMES else "windows"

    @property
    def theme(self) -> Dict[str, str]:
        return THEMES[self.theme_key]

    def tr(self, key: str, **kwargs: Any) -> str:
        """Переводит ключ локализации активным языком (сборка 14.002)."""
        return self.localization.tr(key, **kwargs)

    def _build_layout(self) -> None:
        # Верхняя панель с кнопкой «Опции ▾»
        self.top_bar = tk.Frame(self.root, padx=8, pady=4)
        self.top_bar.pack(fill="x")

        # Сборка 13.004: выравнивание буквы «О» по левому краю крайней левой
        # кнопки сетки. Внешний padx кнопки остаётся 0 (кнопка стоит на 8 px —
        # левом паддинге top_bar), рамка bd=1 добавляет 1 px, поэтому внутренний
        # padx=5 даёт 8 + 1 + 5 = 14 px от левого края окна — ровно линию
        # grid_frame padx=10 + ячейка padx=4. Зона клика сохраняется: ширина
        # кнопки равна ширине текста + 2×5 px паддинга + рамка.
        # Сборка 14.002: надпись кнопки меню — ключ локализации
        # («Настройки ▾» в ru / «Settings ▾» в en). Ширина кнопки
        # пересчитывается автоматически; при смене языка обновляется в
        # _apply_language() вместе с отступами области подсказок.
        self.options_btn = tk.Menubutton(
            self.top_bar,
            text=f"{self.tr('menu.settings')} ▾",
            font=FONT_TOP,
            relief="flat",
            bd=1,
            padx=5,
            pady=2,
            cursor="hand2",
        )
        self.options_btn.pack(side="left")

        self.options_menu = tk.Menu(
            self.options_btn, tearoff=0, font=FONT_TOP,
            postcommand=self._update_hotkey_menu_label,
        )
        self.options_btn.configure(menu=self.options_menu)

        # Переменные состояния пунктов меню (создаются один раз и
        # переживают перестроение меню при смене языка)
        self.grid_var = tk.StringVar(value=f"{self.config['rows']}x{self.config['cols']}")
        self.theme_var = tk.StringVar(value=self.theme_key)
        # Сборка 14.002: активный язык интерфейса (радиокнопки подменю «Язык»)
        self.language_var = tk.StringVar(value=self.localization.current)
        self.minimize_to_tray_var = tk.BooleanVar(
            value=bool(self.config.get("minimize_to_tray", False))
        )
        self.remember_window_pos_var = tk.BooleanVar(
            value=bool(self.config.get("remember_window_pos", False))
        )
        self.start_with_windows_var = tk.BooleanVar(
            value=bool(self.config.get("start_with_windows", False))
        )
        self.start_minimized_var = tk.BooleanVar(
            value=bool(self.config.get("start_minimized", False))
        )

        # Сборка 14.002: сборка меню «Настройки ▾» и всех подменю вынесена
        # в _build_options_menu() — меню перестраивается на активном языке
        # при каждой смене языка без перезапуска приложения
        self._build_options_menu()

        # Сборка 13.004: область бегущей строки подсказок справа от «Опции ▾».
        # Нулевая запрошенная ширина (width=0, bd=0, highlightthickness=0)
        # гарантирует, что канвас не увеличивает winfo_reqwidth() и не ломает
        # автоподгонку окна под сетку через wm_geometry("").
        # Правый отступ padx=(0, 6) выравнивает правую границу подсказок с
        # правым краем крайней правой кнопки сетки (grid_frame padx=10 +
        # ячейка padx=4 = 14 от края окна; top_bar уже даёт 8, не хватает 6).
        self.hint_canvas = tk.Canvas(
            self.top_bar,
            height=HINT_AREA_HEIGHT,
            width=0,
            highlightthickness=0,
            bd=0,
            cursor="hand2",
        )
        self.hint_canvas.pack(side="left", fill="x", expand=True, padx=(0, 6))
        self.hint_canvas.bind("<Button-1>", self._on_hint_click)

        # Разделитель под верхней панелью
        self.top_sep = tk.Frame(self.root, height=1)
        self.top_sep.pack(fill="x")

        # Hover Hint Bar: нижний статус-бар подсказок по наведению на плитку.
        # bottom_bar упакован первым, поэтому при side="bottom" он оказывается
        # ближе всего к нижнему краю окна, а разделитель bottom_sep ложится
        # прямо над ним — симметрично top_sep под верхней панелью.
        # pack_propagate(False) фиксирует высоту панели ровно в 38 px, чтобы
        # она не прыгала между 1 и 2 строками текста подсказки.
        self.bottom_bar = tk.Frame(self.root, height=38)
        self.bottom_bar.pack(side="bottom", fill="x")
        self.bottom_bar.pack_propagate(False)
        self.bottom_sep = tk.Frame(self.root, height=1)
        self.bottom_sep.pack(side="bottom", fill="x")

        # Label подсказки: fill="both" + expand=True при anchor="w" и pady=0
        # дают точную вертикальную центровку текста (1 и 2 строки) — верхний
        # отступ над первой строкой равен нижнему отступу под последней.
        self.bottom_hint_label = tk.Label(
            self.bottom_bar,
            text="",
            anchor="w",
            justify="left",
            font=FONT_TOP,
        )
        self.bottom_hint_label.pack(side="left", fill="both", expand=True, padx=10, pady=0)

        # Контейнер сетки кнопок
        self.grid_frame = tk.Frame(self.root, padx=10, pady=10)
        self.grid_frame.pack()

        # Контекстное меню ПКМ для назначенной кнопки
        self.context_menu = tk.Menu(self.root, tearoff=0, font=FONT_TOP)
    def _build_options_menu(self) -> None:
        """
        Перестраивает меню «Настройки ▾» и все подменю на активном языке.

        Сборка 14.002: метод вызывается при создании окна и при каждой смене
        языка (мгновенное переключение без перезапуска). Состояния пунктов
        (grid_var / theme_var / language_var / BooleanVar-флаги «Windows»)
        сохраняются между перестроениями; подменю создаются заново, поэтому
        цвета тем применяются в _apply_theme() после перестроения.
        """
        self.options_menu.delete(0, "end")

        # Подменю «Размер сетки»
        self.grid_menu = tk.Menu(self.options_menu, tearoff=0, font=FONT_TOP)
        for size in range(MIN_GRID, MAX_GRID + 1):
            self.grid_menu.add_radiobutton(
                label=self.tr("grid.size", rows=size, cols=size),
                variable=self.grid_var,
                value=f"{size}x{size}",
                command=lambda r=size, c=size: self._on_change_grid(r, c),
            )

        # Подменю «Тема оформления»
        self.theme_menu = tk.Menu(self.options_menu, tearoff=0, font=FONT_TOP)
        for t_key in THEMES:
            self.theme_menu.add_radiobutton(
                label=self.tr("theme." + t_key),
                variable=self.theme_var,
                value=t_key,
                command=lambda k=t_key: self._on_change_theme(k),
            )

        # Подменю «Windows»: трей, позиция окна и автозапуск.
        # postcommand обновляет подпись пункта «Горячая клавиша...»
        # перед каждым открытием подменю.
        self.windows_menu = tk.Menu(
            self.options_menu, tearoff=0, font=FONT_TOP,
            postcommand=self._update_hotkey_menu_label,
        )
        self.windows_menu.add_checkbutton(
            label=self.tr("windows.minimize_to_tray"),
            variable=self.minimize_to_tray_var,
            command=self._on_toggle_minimize_to_tray,
        )
        self.windows_menu.add_checkbutton(
            label=self.tr("windows.remember_pos"),
            variable=self.remember_window_pos_var,
            command=self._on_toggle_remember_window_pos,
        )
        self.windows_menu.add_separator()
        self.windows_menu.add_checkbutton(
            label=self.tr("windows.start_with_windows"),
            variable=self.start_with_windows_var,
            command=self._on_toggle_start_with_windows,
        )
        self.windows_menu.add_checkbutton(
            label=self.tr("windows.start_minimized"),
            variable=self.start_minimized_var,
            command=self._on_toggle_start_minimized,
        )
        # Индекс пункта «Запускать свёрнутым» для изменения его состояния
        self._minimized_item_index = self.windows_menu.index("end")
        # Восстановление активности пункта после перестроения меню
        self.windows_menu.entryconfigure(
            self._minimized_item_index,
            state="normal" if self.start_with_windows_var.get() else "disabled",
        )
        # v19: пункт глобальной горячей клавиши — последним пунктом
        # подменю «Windows» после разделителя. Текст обновляется
        # динамически через postcommand подменю (_update_hotkey_menu_label).
        # Индекс пункта запоминается при перестроении меню
        # (tk.Menu не умеет читать -label через entrycget).
        self.windows_menu.add_separator()
        self._hotkey_menu_index = self.windows_menu.index("end")
        self.windows_menu.add_command(
            label=self.tr("menu.hotkey"),
            command=self._on_hotkey_menu,
        )

        # Подменю «Язык» (сборка 14.002): радиокнопки всех валидных языков
        # из localization.json (не более MAX_LANGUAGES); активный язык
        # отмечается штатной радиокнопкой Tkinter через language_var.
        self.language_menu = tk.Menu(self.options_menu, tearoff=0, font=FONT_TOP)
        for code in self.localization.available_languages()[:MAX_LANGUAGES]:
            self.language_menu.add_radiobutton(
                label=self.localization.get_language_name(code),
                variable=self.language_var,
                value=code,
                command=lambda k=code: self._on_change_language(k),
            )
        # Сборка 14.004: после списка языков — разделитель и пункт
        # «Добавить свой…» (памятка о добавлении языков через localization.json).
        self.language_menu.add_separator()
        self.language_menu.add_command(
            label=self.tr("menu.language_add_custom"),
            command=self._on_add_custom_language,
        )

        self.options_menu.add_cascade(label=self.tr("menu.grid_size"), menu=self.grid_menu)
        self.options_menu.add_cascade(label=self.tr("menu.theme"), menu=self.theme_menu)
        self.options_menu.add_cascade(label=self.tr("menu.windows"), menu=self.windows_menu)
        self.options_menu.add_cascade(label=self.tr("menu.language"), menu=self.language_menu)
        self.options_menu.add_separator()
        self.options_menu.add_command(label=self.tr("menu.export"), command=self._on_export_config)
        self.options_menu.add_command(label=self.tr("menu.import"), command=self._on_import_config)
        self.options_menu.add_separator()
        self.options_menu.add_command(label=self.tr("menu.about"), command=self._on_about)
        # Разделитель и пункт «Поддержать автора» (Boosty), отделённые
        # разделителями и от верхних пунктов, и от пункта «Выход».
        # v19: пункт глобальной горячей клавиши перенесён в подменю
        # «Windows» (см. выше), в корне меню его больше нет.
        self.options_menu.add_separator()
        self.options_menu.add_command(
            label=self.tr("menu.support"),
            command=self._open_support,
        )
        self.options_menu.add_separator()
        self.options_menu.add_command(label=self.tr("menu.exit"), command=self._quit_app)

        # v19: актуализация метки пункта «Горячая клавиша...» сразу после
        # перестроения меню (при создании окна и смене языка)
        self._update_hotkey_menu_label()

    def _update_hotkey_menu_label(self) -> None:
        """
        v19: обновляет текст пункта «Горячая клавиша...» в подменю «Windows».

        Вызывается как postcommand подменю windows_menu перед каждым его
        открытием, а также после перестроения меню (_build_options_menu()).
        Формат: «Горячая клавиша... (Ctrl+Alt+Z)» либо
        «Горячая клавиша... (Отключена)», если режим выключен.
        Индекс пункта сохраняется в _build_options_menu() (tk.Menu не умеет
        читать -label через entrycget).
        """
        idx = getattr(self, "_hotkey_menu_index", None)
        if idx is None:
            return
        try:
            label = f"{self.tr('menu.hotkey')} ({self._hotkey_label()})"
            self.windows_menu.entryconfigure(idx, label=label)
        except tk.TclError:
            pass

    def _on_change_language(self, lang_code: str) -> None:
        """
        Переключение языка интерфейса (сборка 14.002).

        Устанавливает язык в LocalizationManager (с fallback-цепочкой
        «активный → en → ru»), сохраняет его в config.json и мгновенно
        обновляет весь видимый интерфейс без перезапуска приложения.
        """
        actual = self.localization.set_language(lang_code)
        self.language_var.set(actual)
        self.config["language"] = actual
        save_config(self.config)
        self._apply_language()

    def _on_add_custom_language(self) -> None:
        """
        Сборка 14.004: памятка о добавлении своего языка.

        Открывает темизированный диалог с подсказкой про файл
        localization.json в папке программы. Кнопка «Закрыть» (ключ
        «dlg.close») — самая правая; закрытие по Esc/Enter и крестику
        обеспечивает сам show_message_dialog().
        """
        show_message_dialog(
            self.root,
            self.tr("dlg.custom_lang.title"),
            self.tr("dlg.custom_lang.message"),
            THEMES[self.theme_key],
            kind="warning",
            localization=self.localization,
        )

    def _apply_language(self, refit_window: bool = True) -> None:
        """
        Мгновенное обновление всего интерфейса на активном языке (14.002).

        Перестраивает меню «Настройки ▾», обновляет надпись кнопки меню
        («Настройки ▾» / «Settings ▾»), локализованные подписи меню трея и
        плитки сетки: единая ширина кнопок (155–215 px через Font.measure)
        пересчитывается уже под подписи нового языка. При refit_window окно
        подгоняется под новую сетку и новую ширину верхней панели — область
        бегущей строки подсказок автоматически масштабируется
        (pack fill="x", expand=True), поэтому текст подсказок не наезжает
        на кнопку меню ни на одном языке.
        Сборка 14.003: сбрасывается индекс последней подсказки и при
        активном тексте мгновенно показывается подсказка нового языка —
        ширина текста и стартовый отступ пересчитываются под новый текст.
        """
        self.options_btn.configure(text=f"{self.tr('menu.settings')} ▾")
        self._build_options_menu()
        # Темизация заново перестроенных подменю + перерисовка плиток
        self._apply_theme()
        self.tray.set_menu_labels(self.tr("tray.open"), self.tr("tray.exit"))
        # Сборка 14.003: мгновенное переключение бегущей строки подсказок
        self._hint_last_index = -1
        if self._hint_item is not None:
            self._clear_hint_text()
            if self._hint_scroll_id is not None:
                self.root.after_cancel(self._hint_scroll_id)
                self._hint_scroll_id = None
            if self._hints_visible():
                self._show_next_hint()
        if refit_window:
            self._fit_window_to_grid()

    def _get_icon(self, icon_key: str, color: str) -> tk.PhotoImage:
        cache_id = f"{icon_key}:{color}"
        img = self.icon_cache.get(cache_id)
        if img is None:
            img = build_icon(self.root, icon_key, color)
            self.icon_cache[cache_id] = img
        return img

    def _get_slot_icon(self, slot: Dict[str, Any], fallback_color: str) -> tk.PhotoImage:
        """
        Возвращает иконку для слота: для файловых слотов (KIND_FILE)
        пытается извлечь родную иконку Windows из файла или ярлыка
        через extract_native_icon() с кэшированием по нормализованному
        пути в icon_cache (ключ "native:<путь>"). Пути, для которых
        извлечение не удалось, запоминаются в _failed_native_icons,
        чтобы не повторять дорогие попытки. В остальных случаях возвращает
        стандартную программную иконку (_get_icon).
        """
        if isinstance(slot, dict) and slot.get("kind") == KIND_FILE:
            raw_target = str(slot.get("target", "")).strip()
            if raw_target:
                norm_target = os.path.expandvars(raw_target).strip().lower()
                native_key = f"native:{norm_target}"
                if native_key in self.icon_cache:
                    return self.icon_cache[native_key]
                if norm_target not in self._failed_native_icons:
                    native_img = extract_native_icon(self.root, raw_target, ICON_SIZE)
                    if native_img is not None:
                        self.icon_cache[native_key] = native_img
                        return native_img
                    self._failed_native_icons.add(norm_target)
        return self._get_icon(get_slot_icon_key(slot), fallback_color)

    def _rebuild_grid(self) -> None:
        for child in self.grid_frame.winfo_children():
            child.destroy()
        self.tiles.clear()

        rows = int(self.config["rows"])
        cols = int(self.config["cols"])

        # Сброс конфигурации всех колонок и строк до максимального размера сетки,
        # чтобы удалённые колонки не резервировали ширину при уменьшении сетки
        for c in range(MAX_GRID):
            self.grid_frame.grid_columnconfigure(c, weight=0, uniform="", minsize=0)
        for r in range(MAX_GRID):
            self.grid_frame.grid_rowconfigure(r, weight=0, uniform="", minsize=0)

        for r in range(rows):
            for c in range(cols):
                idx = r * cols + c
                tile = GridTile(
                    parent=self.grid_frame,
                    index=idx,
                    on_left_click=self._on_tile_left_click,
                    on_right_click=self._on_tile_right_click,
                    on_press=self._on_tile_press,
                    on_motion=self._on_tile_motion,
                    on_release=self._on_tile_release,
                    on_hover=self._on_tile_hover,
                )
                tile.border_frame.grid(row=r, column=c, padx=4, pady=4)
                self.tiles.append(tile)

        # Одинаковая ширина всех колонок текущей сетки (uniform columns)
        for c in range(cols):
            self.grid_frame.grid_columnconfigure(c, uniform=1)

    def _compute_grid_metrics(self) -> Dict[str, Any]:
        """
        Рассчитывает единую ширину/высоту кнопок и подготовленные тексты
        подписей для текущей сетки по фактическим текстам кнопок.

        Тексты подписей готовятся через _layout_button_label() с учётом
        новой логики переноса: при разбиении на две строки многоточие
        «…» добавляется только ко второй строке, первая строка всегда
        выводится целиком (кроме случая, когда одно слово длиннее кнопки).
        Ширина кнопок рассчитывается так же, как прежде, — по самым длинным
        исходным подписям в диапазоне BTN_MIN_WIDTH..BTN_MAX_WIDTH, а
        итоговый text_avail передаётся в новую логику переноса.
        """
        font_obj = self._label_font
        slots = self.config["slots"]

        # Признак недоступности пути для каждого слота (сборка 12.002):
        # проверяется только тип KIND_FILE; для недоступных слотов к
        # подписи добавляется текстовый префикс WARN_PREFIX.
        unavailable: List[bool] = [
            isinstance(s, dict) and s.get("kind") == KIND_FILE
            and not is_slot_target_available(s)
            for s in slots
        ]
        raw_labels = [
            (WARN_PREFIX + _raw_slot_label(s, self.localization)
             if bad
             else _raw_slot_label(s, self.localization))
            for s, bad in zip(slots, unavailable)
        ]

        # Признак административного запуска для каждого слота:
        # под щит UAC резервируется фиксированная ширина UAC_RESERVE px
        UAC_RESERVE = 20
        admin_flags = [
            bool(isinstance(s, dict) and s.get("admin"))
            for s in slots
        ]

        max_text_w = 0
        for text, is_adm in zip(raw_labels, admin_flags):
            effective_w = font_obj.measure(text) + (UAC_RESERVE if is_adm else 0)
            if effective_w > max_text_w:
                max_text_w = effective_w

        button_w = min(
            max(max_text_w + BUTTON_CONTENT_OVERHEAD, BTN_MIN_WIDTH),
            BTN_MAX_WIDTH,
        )
        text_avail = button_w - BUTTON_CONTENT_OVERHEAD

        texts: List[str] = []
        has_two_lines = False
        for text, is_adm in zip(raw_labels, admin_flags):
            slot_avail = max(text_avail - (UAC_RESERVE if is_adm else 0), 24)
            laid_out, two_lines = _layout_button_label(text, font_obj, slot_avail)
            texts.append(laid_out)
            has_two_lines = has_two_lines or two_lines

        button_h = BUTTON_HEIGHT + (BTN_TWO_LINE_EXTRA if has_two_lines else 0)
        return {
            "width": button_w,
            "height": button_h,
            "text_avail": text_avail,
            "texts": texts,
            "unavailable": unavailable,
        }

    def _fit_window_to_grid(self) -> None:
        """
        Подгоняет размер окна под текущую сетку и не даёт ему выйти
        за границы монитора. Позиция окна сохраняется.
        """
        # Сбрасываем зафиксированный размер окна, чтобы Tkinter пересчитал
        # требуемые размеры на основе текущего содержимого сетки
        self.root.wm_geometry("")
        self.root.update_idletasks()
        try:
            state = self.root.state()
        except tk.TclError:
            state = "normal"
        w = self.root.winfo_reqwidth()
        # winfo_reqheight() уже включает фиксированную высоту bottom_bar
        # (38 px) и bottom_sep (1 px), поэтому запас прибавлять не нужно
        h = self.root.winfo_reqheight()
        if state != "normal":
            # Окно скрыто или свёрнуто — обновляем только размер
            self.root.geometry(f"{w}x{h}")
            return
        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        x = min(int(self.root.winfo_x()), max(0, sw - w - 8))
        y = min(int(self.root.winfo_y()), max(0, sh - h - 40))
        self.root.geometry(f"{w}x{h}+{max(0, x)}+{max(0, y)}")

    def _apply_theme(self) -> None:
        t = self.theme
        apply_ttk_theme(self.root, self.theme_key)
        self.root.configure(bg=t["bg"])
        self.top_bar.configure(bg=t["panel_bg"])
        self.top_sep.configure(bg=t["border"])
        self.grid_frame.configure(bg=t["bg"])

        # Hover Hint Bar: фон панели — как у верхней панели, разделитель —
        # цвет границы темы, текст подсказки приглушённым цветом
        self.bottom_sep.configure(bg=t["border"])
        self.bottom_bar.configure(bg=t["panel_bg"])
        self.bottom_hint_label.configure(bg=t["panel_bg"], fg=t["fg_muted"])

        self.options_btn.configure(
            bg=t["panel_bg"],
            fg=t["fg"],
            activebackground=t["btn_hover"],
            activeforeground=t["fg"],
        )

        # Сборка 13.004: бегущая строка — фон как у верхней панели,
        # текст приглушённым (вторичным) цветом активной темы
        self.hint_canvas.configure(bg=t["panel_bg"])
        if self._hint_item is not None:
            self.hint_canvas.itemconfigure(self._hint_item, fill=t["fg_muted"])

        for menu in (
            self.options_menu,
            self.grid_menu,
            self.theme_menu,
            self.windows_menu,
            self.language_menu,
            self.context_menu,
        ):
            menu.configure(
                bg=t["popup_bg"],
                fg=t["fg"],
                activebackground=t["popup_hover"],
                activeforeground=t["fg"],
                selectcolor=t["accent"],
            )

        self._refresh_tiles()

    def _refresh_tiles(self) -> None:
        t = self.theme
        slots = self.config["slots"]
        metrics = self._compute_grid_metrics()
        texts = metrics["texts"]
        unavailable_flags = metrics["unavailable"]
        # Сборка 20: кэш признаков недоступности для _update_running_indicators().
        self._last_unavailable_flags = list(unavailable_flags)
        for idx, tile in enumerate(self.tiles):
            slot = slots[idx] if idx < len(slots) else make_empty_slot()
            is_empty = not isinstance(slot, dict) or slot.get("kind", KIND_EMPTY) == KIND_EMPTY
            unavailable = bool(unavailable_flags[idx]) if idx < len(unavailable_flags) else False
            if unavailable:
                icon_color = t["fg_error"]
            else:
                icon_color = t["fg_muted"] if is_empty else t.get("icon_accent", t["accent"])
            icon_img = self._get_slot_icon(slot, icon_color)
            layout = {
                "width": metrics["width"],
                "height": metrics["height"],
                "text_avail": metrics["text_avail"],
                "text": texts[idx] if idx < len(texts) else "",
            }
            tile.render(slot, t, icon_img, layout, unavailable=unavailable,
                        localization=self.localization,
                        admin_icon=self._uac_shield_icon,
                        indicator_state=self._tile_indicator_states.get(idx, "hidden"))
        self._update_running_indicators()

    # ==================== Индикаторы запущенных процессов (сборка 20) ====================

    def _update_running_indicators(self) -> None:
        """Обновляет точки-индикаторы запущенных процессов на плитках.

        Для KIND_FILE сравнивает процессы слота
        (core_v19.resolve_slot_process_names) со снимком запущенных
        процессов Windows (core_v19.get_running_process_names); для скриптов
        .bat / .cmd (и ярлыков .lnk на них) — по заголовкам открытых
        консольных окон (core_v19.get_running_script_tokens /
        is_script_window_running); для KIND_SERVICE — со множеством активных служб
        (core_v19.get_running_service_ids). Состояния: "hidden" (скрыт),
        "off" (серый), "on" (голубой). Плитки обновляются только при
        изменении состояния.
        """
        running_procs = get_running_process_names()
        running_services = get_running_service_ids(running_procs)
        console_titles = get_running_script_tokens()
        slots = self.config["slots"]
        flags = self._last_unavailable_flags
        for idx, tile in enumerate(self.tiles):
            slot = slots[idx] if idx < len(slots) else make_empty_slot()
            kind = slot.get("kind", KIND_EMPTY) if isinstance(slot, dict) else KIND_EMPTY
            unavail = bool(flags[idx]) if idx < len(flags) else False
            if unavail or kind not in (KIND_FILE, KIND_SERVICE):
                state = "hidden"
            elif kind == KIND_FILE:
                procs = resolve_slot_process_names(slot)
                script_tokens = resolve_slot_script_tokens(slot)
                if not procs and not script_tokens:
                    state = "hidden"
                else:
                    is_run = bool(procs & running_procs) or (
                        bool(script_tokens)
                        and is_script_window_running(script_tokens, console_titles)
                    )
                    state = "on" if is_run else "off"
            else:
                # KIND_SERVICE: «поиск» не имеет собственного окна — скрыт.
                sid = str(slot.get("service_id", ""))
                state = "hidden" if sid == "search" else ("on" if sid in running_services else "off")
            if self._tile_indicator_states.get(idx) != state:
                self._tile_indicator_states[idx] = state
                tile.set_indicator_state(state)

    def _schedule_update_running_indicators(self) -> None:
        """Планирует отложенное (через 15 мс) обновление индикаторов процессов.

        Повторные вызовы до срабатывания таймера игнорируются (один ID),
        чтобы не дублировать опрос процессов при серии событий <Map>.
        """
        if self._indicator_after_id is not None:
            return

        def _run() -> None:
            self._indicator_after_id = None
            self._update_running_indicators()

        self._indicator_after_id = self.root.after(15, _run)

    def _schedule_process_poll(self) -> None:
        """Планирует следующий опрос запущенных процессов (раз в 1500 мс)."""
        self._proc_poll_id = self.root.after(1500, self._poll_running_processes)

    def _poll_running_processes(self) -> None:
        """Неблокирующий опрос: обновляет индикаторы только у видимого окна.

        Для свёрнутого или скрытого (в трее) окна опрос процессов пропускается,
        чтобы не тратить CPU; планировщик запускается в любом случае.
        """
        self._proc_poll_id = None
        try:
            visible = bool(self.root.winfo_viewable())
            state = self.root.state()
        except tk.TclError:
            visible = False
            state = "withdrawn"
        if visible and state not in ("iconic", "withdrawn"):
            self._update_running_indicators()
        self._schedule_process_poll()

    def _on_tile_hover(self, index: Optional[int]) -> None:
        """
        Hover Hint Bar: показывает в нижнем статус-баре подсказку по плитке,
        на которую наведён курсор (index), или очищает её (index is None).

        Пустая ячейка — подсказка «hint.hover.empty»; встроенная служба —
        локализованное описание тем же хелпером get_service_description(),
        что и живой футер AssignDialog; программа/файл или URL — целевой
        путь запуска. Перенос текста в 2 строки для узкой сетки 2x2 задаётся
        wraplength прямо при configure (без привязки <Configure> к bottom_bar).
        """
        if index is None:
            self.bottom_hint_label.configure(text="")
            return

        slots = self.config["slots"]
        slot = slots[index] if 0 <= index < len(slots) else None
        kind = slot.get("kind", KIND_EMPTY) if isinstance(slot, dict) else KIND_EMPTY

        if kind == KIND_SERVICE:
            hint_text = get_service_description(
                str(slot.get("service_id", "")), self.localization
            )
        elif kind in (KIND_FILE, KIND_URL):
            # Показываем сам путь/адрес запуска (аргументы без лишнего шума)
            hint_text = str(slot.get("target", "")).strip()
        else:
            hint_text = self.tr("hint.hover.empty")

        # Доступная ширина: фактический размер панели, а если она ещё не
        # отрисована (ширина 1) — размер окна; минус 20 px — горизонтальный запас
        w = self.bottom_bar.winfo_width()
        if w <= 1:
            w = self.root.winfo_width()
        wrap = max(140, w - 20)
        self.bottom_hint_label.configure(text=hint_text, wraplength=wrap)

    def _center_main_window(self) -> None:
        self.root.update_idletasks()
        w = self.root.winfo_reqwidth()
        h = self.root.winfo_reqheight()
        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        x = max(12, (sw - w) // 2)
        y = max(12, (sh - h) // 2)
        self.root.geometry(f"{w}x{h}+{x}+{y}")

    # ==================== Позиция окна ====================

    def _apply_saved_position_or_center(self) -> None:
        """Восстанавливает сохранённую позицию окна либо центрирует его на экране."""
        self.root.update_idletasks()
        win_w = self.root.winfo_reqwidth()
        win_h = self.root.winfo_reqheight()
        if bool(self.config.get("remember_window_pos", False)):
            pos = validate_window_position(
                self.config.get("window_x"),
                self.config.get("window_y"),
                win_w,
                win_h,
            )
            if pos is not None:
                x, y = pos
                self.root.geometry(f"+{x}+{y}")
                return
        # Позиция не сохранялась или ушла за пределы экрана — центрируем
        self._center_main_window()

    def _save_window_pos(self) -> None:
        """Сохраняет текущие координаты окна в конфиг, если это разрешено.

        Позиция обновляется только для видимого окна в нормальном состоянии:
        у свёрнутого и скрытого окна winfo_x/winfo_y возвращают служебные значения.
        """
        if not bool(self.config.get("remember_window_pos", False)):
            return
        try:
            if self.root.state() != "normal":
                return
        except tk.TclError:
            return
        self.config["window_x"] = int(self.root.winfo_x())
        self.config["window_y"] = int(self.root.winfo_y())
        save_config(self.config)

    # ==================== Закрытие, сворачивание и системный трей ====================

    def _on_close_window(self) -> None:
        """Обработка крестика: сворачивание в трей либо полный выход."""
        self._save_window_pos()
        if bool(self.config.get("minimize_to_tray", False)):
            self.root.withdraw()
            self.tray.show()
        else:
            self._quit_app()

    def _on_unmap(self, event: Optional[tk.Event] = None) -> None:
        """Сворачивание в трей при нажатии стандартной кнопки сворачивания."""
        # Оптимизация: игнорируем события дочерних виджетов (130+ плиток),
        # обрабатываем только Unmap корневого окна.
        if event is not None and event.widget is not self.root:
            return
        # Сборка 13.004: при сворачивании/скрытии окна отменяем таймеры
        # подсказок для экономии CPU, но НЕ удаляем текущий текст —
        # при восстановлении прокрутка возобновится с текущей позиции
        self._pause_hints()
        if not bool(self.config.get("minimize_to_tray", False)):
            return
        try:
            if self.root.state() != "iconic":
                return
        except tk.TclError:
            return
        self._save_window_pos()
        self.root.withdraw()
        self.tray.show()

    def _show_load_warning_dialog(self) -> None:
        """Сборка 12.006: показывает диагностическое предупреждение конфигурации."""
        warning = self._pending_load_warning
        if not warning:
            return
        self._pending_load_warning = None
        show_warning_dialog(
            self.root,
            self.tr("cfg.diag.title"),
            warning,
            THEMES[self.theme_key],
            localization=self.localization,
        )

    def _tray_restore(self) -> None:
        """Восстановление окна из трея (вызывается в главном потоке Tkinter)."""
        self.root.deiconify()
        self.root.state("normal")
        self.root.lift()
        self.root.focus_force()
        # Убираем иконку из трея, чтобы не дублировать окно на панели задач
        self.tray.hide()
        # Сборка 20: обновление точек запущенных процессов при показе окна
        # откладывается на 15 мс, чтобы окно появлялось мгновенно.
        self._schedule_update_running_indicators()
        # Сборка 13.004: возобновление бегущей строки подсказок
        # (дублирующая привязка <Map> защищена от повторного планирования)
        self._resume_or_restart_hints()
        # Сборка 12.006: отложенное предупреждение конфигурации показывается
        # при первом разворачивании окна из трея
        if self._pending_load_warning:
            self.root.after(150, self._show_load_warning_dialog)

    def _quit_app(self) -> None:
        """Полный выход: сохранить позицию, уничтожить иконку трея, закрыть окно."""
        # Сборка 13.004: гарантированная отмена всех таймеров подсказок
        self._stop_hints()
        # Сборка 20: отмена таймера опроса запущенных процессов
        if self._proc_poll_id is not None:
            try:
                self.root.after_cancel(self._proc_poll_id)
            except Exception:
                pass
            self._proc_poll_id = None
        self._save_window_pos()
        # Сборка 13.005: остановка опроса события активации и освобождение
        # ресурсов Single Instance (событие + мьютекс)
        self._teardown_single_instance()
        # v19: остановка слушателя глобальной горячей клавиши — строго до
        # закрытия root (снятие регистрации RegisterHotKey)
        self._stop_hotkey_listener()
        self.tray.destroy()
        self.root.destroy()

    # ==================== Single Instance (сборка 13.005) ====================

    def _start_activate_event_polling(self) -> None:
        """Запускает периодический опрос именованного события активации.

        Сигнал от второй копии передаётся событием ядра Windows
        (Single Instance, сборка 13.005). Неблокирующая проверка
        (WaitForSingleObject с таймаутом 0 мс) выполняется раз в 200 мс
        штатным таймером root.after() в главном потоке Tkinter — внешние
        коллбэки из системных оконных процедур полностью исключены.
        """
        if self._activate_event is None:
            return
        self._activate_poll_id = self.root.after(200, self._poll_activate_event)

    def _poll_activate_event(self) -> None:
        """Неблокирующе опрашивает событие активации и планирует следующий опрос.

        При signaled-состоянии события выводит окно на передний план через
        _bring_to_front(); опрос продолжается в любом случае, пока таймер
        не отменён при выходе из приложения (_teardown_single_instance).
        """
        self._activate_poll_id = None
        if check_activate_event(self._activate_event):
            self._bring_to_front()
        self._activate_poll_id = self.root.after(200, self._poll_activate_event)

    def _bring_to_front(self) -> None:
        """Выводит главное окно на передний план по сигналу второй копии (главный поток Tk)."""
        try:
            state = self.root.state()
            visible = self.root.winfo_viewable()
        except tk.TclError:
            return
        # Окно скрыто в трее или свёрнуто — восстанавливаем существующим механизмом
        if state in ("iconic", "withdrawn") or not visible:
            self._tray_restore()
        self.root.lift()
        # Кратковременный TOPMOST: Windows гарантированно покажет окно пользователю
        self.root.attributes("-topmost", True)
        self.root.after(50, lambda: self.root.attributes("-topmost", False))
        self.root.focus_force()

    def _teardown_single_instance(self) -> None:
        """Отменяет опрос события, закрывает событие и освобождает мьютекс Single Instance."""
        if self._activate_poll_id is not None:
            try:
                self.root.after_cancel(self._activate_poll_id)
            except Exception:
                pass
            self._activate_poll_id = None
        close_activate_event(self._activate_event)
        self._activate_event = None
        release_single_instance(self._instance_mutex)
        self._instance_mutex = None

    # ==================== Глобальная горячая клавиша (v19) ====================

    def _hotkey_combo(self) -> Tuple[int, int]:
        """Возвращает (модификаторы, vk) глобальной клавиши из конфигурации."""
        # Значения по умолчанию — как в core_v19.default_config()
        # (для старого config.json без ключей hotkey_*):
        # MOD_ALT (1) | MOD_CONTROL (2) = 3, VK Z = 0x5A = 90.
        try:
            modifiers = int(self.config.get("hotkey_modifiers", 3) or 3)
        except (TypeError, ValueError):
            modifiers = 3
        try:
            vk = int(self.config.get("hotkey_vk", 90) or 90)
        except (TypeError, ValueError):
            vk = 90
        return modifiers, vk

    def _hotkey_label(self) -> str:
        """
        Текстовая метка текущей комбинации для меню и статус-бара.

        При отключённой хоткее — локализованная «Отключена» (hotkey.none);
        иначе — строка сочетания вида «Ctrl+Alt+Z» (core_v19.format_hotkey).
        """
        # Значение по умолчанию — True (как в core_v19.default_config()).
        if not bool(self.config.get("hotkey_enabled", True)):
            return self.tr("hotkey.none")
        modifiers, vk = self._hotkey_combo()
        label = format_hotkey(modifiers, vk)
        return label if label else self.tr("hotkey.none")

    def _start_hotkey_listener(self) -> None:
        """
        Запускает слушатель глобальной горячей клавиши из конфигурации.

        Создаёт новый GlobalHotkeyListener при hotkey_enabled=True и валидной
        комбинации (hotkey_modifiers / hotkey_vk). Ошибку регистрации
        (last_error — комбинация занята) проверяет отложенно через
        _check_hotkey_startup_error() после отрисовки интерфейса.
        """
        self._stop_hotkey_listener()
        if not bool(self.config.get("hotkey_enabled", True)):
            return
        modifiers, vk = self._hotkey_combo()
        if modifiers <= 0 or vk <= 0:
            return
        self._hotkey_listener = GlobalHotkeyListener(
            self.root,
            self._on_global_hotkey,
            modifiers,
            vk,
        )
        self._hotkey_listener.start()
        # Регистрация в потоке асинхронная — статус проверяем отложенно.
        # Id after сохраняем для отмены при остановке слушателя
        # (иначе callback может сработать после root.destroy()).
        self._hotkey_check_after_id = self.root.after(
            150, self._check_hotkey_startup_error
        )

    def _stop_hotkey_listener(self) -> None:
        """Останавливает и сбрасывает слушатель (при выходе из приложения)."""
        if getattr(self, "_hotkey_check_after_id", None) is not None:
            try:
                self.root.after_cancel(self._hotkey_check_after_id)
            except Exception:
                pass
            self._hotkey_check_after_id = None
        if self._hotkey_listener is not None:
            self._hotkey_listener.stop()
            self._hotkey_listener = None

    def _suspend_hotkey(self) -> None:
        """Приостанавливает глобальную клавишу (колбэк HotkeyDialog до проверки)."""
        if self._hotkey_listener is not None:
            self._hotkey_listener.stop()

    def _resume_hotkey(self) -> None:
        """
        Возобновляет глобальную клавишу (колбэк HotkeyDialog после проверки).

        Перезапускает слушатель из текущего состояния конфигурации: если
        хоткей был приостановлен и включён — регистрация возвращается.
        """
        if bool(self.config.get("hotkey_enabled", True)):
            self._start_hotkey_listener()

    def _on_root_destroy(self, _event: tk.Event) -> None:
        """Отменяет отложенную проверку хоткея при уничтожении root."""
        if getattr(self, "_hotkey_check_after_id", None) is not None:
            try:
                self.root.after_cancel(self._hotkey_check_after_id)
            except Exception:
                pass
            self._hotkey_check_after_id = None

    def _check_hotkey_startup_error(self) -> None:
        """
        Показывает предупреждение в нижнем статус-баре, если слушатель не
        смог зарегистрировать комбинацию (занята другой программой).

        Вызывается отложенно через root.after(): если окно уже закрыто
        (например, в автотестах), обращение к виджетам пропускается, а
        ошибки удалённых Tcl-команд подавляются — иначе в stderr появлялось
        сообщение «invalid command name».
        """
        if not self.root.winfo_exists():
            return
        try:
            listener = self._hotkey_listener
            if listener is None or not listener.last_error:
                return
            label = self._hotkey_label()
            self._set_hover_hint(self.tr("hotkey.startup_busy", hotkey=label))
        except tk.TclError:
            pass

    def _set_hover_hint(self, text: str) -> None:
        """Устанавливает текст в нижний статус-бар подсказок (Hover Hint Bar)."""
        w = self.bottom_bar.winfo_width()
        if w <= 1:
            w = self.root.winfo_width()
        wrap = max(140, w - 20)
        self.bottom_hint_label.configure(text=text, wraplength=wrap)

    def _on_global_hotkey(self) -> None:
        """
        Обработчик срабатывания глобальной горячей клавиши (главный поток Tk).

        Окно скрыто/свёрнуто/не в фокусе — восстановить и вывести на передний
        план существующим механизмом (_tray_restore + кратковременный TOPMOST,
        как у Single Instance). Окно уже активно — свернуть в трей (если
        включён режим трея) либо минимизировать.
        """
        try:
            focused = self.root.focus_displayof() is not None
            state = self.root.state()
            visible = self.root.winfo_viewable()
        except tk.TclError:
            return

        if state in ("iconic", "withdrawn") or not visible or not focused:
            self._bring_to_front()
            return

        # Окно открыто и в фокусе — сворачиваем
        if bool(self.config.get("minimize_to_tray", False)):
            self._save_window_pos()
            self.root.withdraw()
            self.tray.show()
        else:
            self.root.iconify()

    def _on_hotkey_menu(self) -> None:
        """
        Пункт меню «Горячая клавиша...»: открывает HotkeyDialog с текущими
        параметрами и колбэками приостановки/возобновления слушателя.

        При «Сохранить» (dlg.result is not None) обновляет конфиг, сохраняет
        его, перезапускает слушатель с новой комбинацией и показывает статус
        в нижнем баре подсказок.
        """
        modifiers, vk = self._hotkey_combo()
        dlg = HotkeyDialog(
            self.root,
            self.theme_key,
            self.localization,
            bool(self.config.get("hotkey_enabled", True)),
            modifiers,
            vk,
            on_suspend_hotkey=self._suspend_hotkey,
            on_resume_hotkey=self._resume_hotkey,
        )
        result = dlg.result
        if result is None:
            return
        self.config["hotkey_enabled"] = bool(result.get("enabled", False))
        self.config["hotkey_modifiers"] = int(result.get("modifiers", 0))
        self.config["hotkey_vk"] = int(result.get("vk", 0))
        self.config["hotkey_label"] = str(result.get("label", ""))
        save_config(self.config)
        if self.config["hotkey_enabled"]:
            self._start_hotkey_listener()
            self._set_hover_hint(
                self.tr("hotkey.saved", hotkey=self.config["hotkey_label"])
            )
        else:
            self._stop_hotkey_listener()
            self._set_hover_hint(self.tr("hotkey.status_disabled"))

    # ==================== Бегущая строка подсказок (сборка 13.004) ====================

    def _hints_visible(self) -> bool:
        """Проверяет, что окно видимое и не свёрнуто (таймеры могут работать)."""
        try:
            if not self.root.winfo_ismapped():
                return False
            if self.root.state() != "normal":
                return False
        except tk.TclError:
            return False
        return True

    def _resume_hints(self, delay_ms: Optional[int] = None) -> None:
        """Запускает/возобновляет показ подсказок, если окно видимое.

        Повторное планирование исключается: если таймер ожидания уже
        установлен, новый не создаётся. При первой показе задержка
        HINT_FIRST_DELAY_MS, далее — HINT_INTERVAL_MS.
        """
        if self._hint_after_id is not None:
            return
        if not self._hints_visible():
            return
        if delay_ms is None:
            delay_ms = (
                HINT_FIRST_DELAY_MS if self._hint_last_index < 0 else HINT_INTERVAL_MS
            )
        self._hint_after_id = self.root.after(delay_ms, self._show_next_hint)

    def _stop_hints(self) -> None:
        """Отменяет все таймеры подсказок и очищает текст (выход, клик по подсказке)."""
        if self._hint_after_id is not None:
            self.root.after_cancel(self._hint_after_id)
            self._hint_after_id = None
        if self._hint_scroll_id is not None:
            self.root.after_cancel(self._hint_scroll_id)
            self._hint_scroll_id = None
        self._clear_hint_text()

    def _pause_hints(self) -> None:
        """Отменяет таймеры подсказок, НЕ удаляя текст с канваса (пауза при сворачивании).

        Текст остаётся видимым на холсте — при восстановлении окна прокрутка
        возобновится с текущей позиции через _scroll_hint().
        """
        if self._hint_after_id is not None:
            self.root.after_cancel(self._hint_after_id)
            self._hint_after_id = None
        if self._hint_scroll_id is not None:
            self.root.after_cancel(self._hint_scroll_id)
            self._hint_scroll_id = None

    def _resume_or_restart_hints(self) -> None:
        """Возобновляет прокрутку подсказки или планирует показ следующей.

        Если на канвасе есть недоехавший текст (_hint_item is not None) —
        просто запускает _scroll_hint() с текущей позиции. Если текста нет
        (была пауза между подсказками) — вызывает _resume_hints() для
        планирования показа следующей.
        """
        if self._hint_item is not None and self._hint_scroll_id is None:
            # Есть активный текст, но таймер прокрутки отменён (пауза) —
            # возобновляем плавную прокрутку с текущей позиции
            self._scroll_hint()
        else:
            # Текста нет (была пауза) или прокрутка уже идёт —
            # штатное планирование через _resume_hints()
            self._resume_hints()

    def _clear_hint_text(self) -> None:
        """Удаляет текстовый элемент подсказки с канваса."""
        if self._hint_item is not None:
            try:
                self.hint_canvas.delete(self._hint_item)
            except tk.TclError:
                pass
            self._hint_item = None

    def _show_next_hint(self) -> None:
        """Выбирает случайную подсказку и запускает плавный проезд справа налево.

        Индекс подсказки не совпадает с только что показанной.
        Сборка 14.003: подсказки берутся из локализованного списка
        get_ui_hint_texts(self.localization) — при смене языка бегущая
        строка сразу переключается на подсказки выбранного языка, а
        ширина текста и стартовый отступ пересчитываются под новый текст.
        """
        # Багозащита: отменяем все активные таймеры подсказок и очищаем холст,
        # чтобы на нём физически не могло остаться замершего старого текста
        # (особенно при смене размера сетки — 2×2 → 4×4).
        if self._hint_after_id is not None:
            self.root.after_cancel(self._hint_after_id)
            self._hint_after_id = None
        if self._hint_scroll_id is not None:
            self.root.after_cancel(self._hint_scroll_id)
            self._hint_scroll_id = None
        self.hint_canvas.delete("all")
        self._hint_item = None

        # Сборка 14.003: локализованные подсказки на активном языке
        hints = get_ui_hint_texts(self.localization)
        if not self._hints_visible() or not hints:
            return
        candidates = [i for i in range(len(hints)) if i != self._hint_last_index]
        idx = random.choice(candidates)
        self._hint_last_index = idx
        text = hints[idx]
        t = self.theme
        area_w = self.hint_canvas.winfo_width()
        if area_w <= 1:
            # Окно ещё не отрисовано — резервная ширина для старта
            area_w = 200
        text_w = self._hint_font.measure(text)
        self._hint_text_width = text_w
        # Центр текста стартует полностью за правым краем области
        self._hint_x = float(area_w + text_w / 2 + 8)
        self._hint_item = self.hint_canvas.create_text(
            self._hint_x,
            HINT_AREA_HEIGHT // 2,
            text=text,
            anchor="center",
            font=FONT_TOP,
            fill=t["fg_muted"],
        )
        self._scroll_hint()

    def _scroll_hint(self) -> None:
        """Тик анимации: сдвиг текста на 1 px; после полного ухода за левый
        край текст очищается и планируется следующий цикл подсказок."""
        if self._hint_item is None:
            return
        if not self._hints_visible():
            # Окно свёрнуто/скрыто — отменяем таймеры без удаления текста,
            # при восстановлении прокрутка продолжится с текущей позиции
            self._pause_hints()
            return
        self._hint_x -= HINT_SCROLL_STEP_PX
        self.hint_canvas.move(self._hint_item, -HINT_SCROLL_STEP_PX, 0)
        if self._hint_x + self._hint_text_width / 2 < 0:
            # Подсказка полностью ушла за левый край — пауза до следующего цикла
            self._clear_hint_text()
            self._hint_after_id = self.root.after(HINT_INTERVAL_MS, self._show_next_hint)
        else:
            self._hint_scroll_id = self.root.after(HINT_SCROLL_MS, self._scroll_hint)

    def _on_hint_click(self, _event: tk.Event) -> None:
        """ЛКМ по области подсказки: скрыть текущую и досрочно показать следующую."""
        self._stop_hints()
        if self._hints_visible():
            self._hint_after_id = self.root.after(
                HINT_SKIP_DELAY_MS, self._show_next_hint
            )

    def _on_map(self, event: Optional[tk.Event] = None) -> None:
        """Восстановление окна (из свёрнутого состояния или из трея):
        возобновление прокрутки подсказки или планирование следующей."""
        # Оптимизация: игнорируем события дочерних виджетов (130+ плиток),
        # обрабатываем только Map корневого окна.
        if event is not None and event.widget is not self.root:
            return
        self._resume_or_restart_hints()
        # Сборка 20: обновление точек запущенных процессов при показе окна
        # откладывается на 15 мс, чтобы окно появлялось мгновенно.
        self._schedule_update_running_indicators()

    # ==================== Чекбоксы подменю «Windows» ====================

    def _on_toggle_minimize_to_tray(self) -> None:
        """Переключение «Сворачивать и закрывать в трей»."""
        self.config["minimize_to_tray"] = bool(self.minimize_to_tray_var.get())
        save_config(self.config)

    def _on_toggle_remember_window_pos(self) -> None:
        """Переключение «Запоминать положение окна» с немедленным сохранением координат."""
        enabled = bool(self.remember_window_pos_var.get())
        self.config["remember_window_pos"] = enabled
        if enabled:
            self.root.update_idletasks()
            try:
                if self.root.state() == "normal":
                    self.config["window_x"] = int(self.root.winfo_x())
                    self.config["window_y"] = int(self.root.winfo_y())
            except tk.TclError:
                pass
        save_config(self.config)

    def _on_toggle_start_with_windows(self) -> None:
        """Переключение «Запускать с Windows» с записью в реестр и откатом при ошибке."""
        enabled = bool(self.start_with_windows_var.get())
        minimized = bool(self.start_minimized_var.get()) if enabled else False
        ok, err = set_windows_autostart(enabled, minimized)
        if not ok:
            # Откат чекбокса: реестр не изменялся
            self.start_with_windows_var.set(not enabled)
            # Сборка 12.007: темизированный диалог вместо системного messagebox
            show_message_dialog(
                self.root,
                APP_TITLE,
                err or self.tr("msg.autostart_failed"),
                THEMES[self.theme_key],
                kind="warning",
                localization=self.localization,
            )
            return
        self.config["start_with_windows"] = enabled
        if not enabled:
            # Свёрнутый запуск возможен только вместе с автозапуском
            self.start_minimized_var.set(False)
            self.config["start_minimized"] = False
            self.windows_menu.entryconfigure(
                self._minimized_item_index, state="disabled"
            )
        else:
            self.windows_menu.entryconfigure(
                self._minimized_item_index, state="normal"
            )
        save_config(self.config)

    def _on_toggle_start_minimized(self) -> None:
        """Переключение «Запускать свёрнутым» с записью в реестр и откатом при ошибке."""
        minimized = bool(self.start_minimized_var.get())
        ok, err = set_windows_autostart(True, minimized)
        if not ok:
            self.start_minimized_var.set(not minimized)
            # Сборка 12.007: темизированный диалог вместо системного messagebox
            show_message_dialog(
                self.root,
                APP_TITLE,
                err or self.tr("msg.autostart_failed"),
                THEMES[self.theme_key],
                kind="warning",
                localization=self.localization,
            )
            return
        self.config["start_minimized"] = minimized
        save_config(self.config)

    def _on_change_theme(self, new_theme: str) -> None:
        if new_theme not in THEMES or new_theme == self.theme_key:
            return
        self.config["theme"] = new_theme
        self.theme_var.set(new_theme)
        save_config(self.config)
        self._apply_theme()

    def _on_change_grid(self, new_rows: int, new_cols: int) -> None:
        old_rows = int(self.config["rows"])
        old_cols = int(self.config["cols"])
        if new_rows == old_rows and new_cols == old_cols:
            return

        new_slots, dropped_count = resize_slots(
            self.config["slots"], old_rows, old_cols, new_rows, new_cols
        )

        if dropped_count > 0:
            ok = ask_confirm_dialog(
                parent=self.root,
                title=self.tr("grid.shrink.title"),
                message=self.tr("grid.shrink.msg", rows=new_rows, cols=new_cols),
                confirm_text=self.tr("grid.shrink.confirm"),
                theme_key=self.theme_key,
                localization=self.localization,
            )
            if not ok:
                self.grid_var.set(f"{old_rows}x{old_cols}")
                return

        self.config["rows"] = new_rows
        self.config["cols"] = new_cols
        self.config["slots"] = new_slots
        self.grid_var.set(f"{new_rows}x{new_cols}")
        save_config(self.config)

        self._rebuild_grid()
        self._apply_theme()
        self._fit_window_to_grid()

    # ==================== Экспорт / импорт настроек и «О программе» ====================

    def _on_export_config(self) -> None:
        """Экспорт текущей конфигурации в JSON-файл (резервная копия)."""
        target = filedialog.asksaveasfilename(
            parent=self.root,
            title=self.tr("dlg.export.title"),
            defaultextension=".json",
            initialfile="LauncherPPK_backup.json",
            initialdir=str(APP_DIR),
            filetypes=[
                (self.tr("dlg.filetype_json"), "*.json"),
                (self.tr("dlg.filetype_all"), "*.*"),
            ],
        )
        if not target:
            return
        ok, err = export_config_to_file(target, self.config)
        if not ok:
            # Сборка 12.007: темизированный диалог вместо системного messagebox
            show_message_dialog(
                self.root,
                APP_TITLE,
                err or self.tr("dlg.export.failed"),
                THEMES[self.theme_key],
                kind="warning",
                localization=self.localization,
            )
            return
        # Сборка 12.007: информационное окно в цветах текущей темы
        show_message_dialog(
            self.root,
            APP_TITLE,
            self.tr("dlg.export.success", path=target),
            THEMES[self.theme_key],
            kind="info",
            localization=self.localization,
        )

    def _on_import_config(self) -> None:
        """Импорт конфигурации из JSON-файла с полной синхронизацией интерфейса."""
        source = filedialog.askopenfilename(
            parent=self.root,
            title=self.tr("dlg.import.title"),
            initialdir=str(APP_DIR),
            filetypes=[
                (self.tr("dlg.filetype_json"), "*.json"),
                (self.tr("dlg.filetype_all"), "*.*"),
            ],
        )
        if not source:
            return
        imported_cfg, err = import_config_from_file(source)
        if imported_cfg is None:
            # Текущие настройки не изменяются
            # Сборка 12.007: темизированный диалог вместо системного messagebox
            show_message_dialog(
                self.root,
                APP_TITLE,
                err or self.tr("dlg.import.failed"),
                THEMES[self.theme_key],
                kind="warning",
                localization=self.localization,
            )
            return

        old_rows = int(self.config["rows"])
        old_cols = int(self.config["cols"])

        self.config = imported_cfg
        save_config(self.config)

        # Синхронизация автозапуска Windows с импортированными настройками
        enabled = bool(self.config.get("start_with_windows", False))
        minimized = bool(self.config.get("start_minimized", False))
        ok, reg_err = set_windows_autostart(enabled, minimized)
        if not ok:
            # Сборка 12.007: темизированный диалог вместо системного messagebox
            show_message_dialog(
                self.root,
                APP_TITLE,
                self.tr("msg.import_autostart_failed",
                        details=reg_err or self.tr("msg.unknown_error")),
                THEMES[self.theme_key],
                kind="warning",
                localization=self.localization,
            )

        # Обновление чекбоксов подменю «Windows» и состояния «Запускать свёрнутым»
        self.minimize_to_tray_var.set(bool(self.config.get("minimize_to_tray", False)))
        self.remember_window_pos_var.set(bool(self.config.get("remember_window_pos", False)))
        self.start_with_windows_var.set(enabled)
        self.start_minimized_var.set(minimized)
        self.windows_menu.entryconfigure(
            self._minimized_item_index,
            state="normal" if enabled else "disabled",
        )

        # Сборка 14.002: язык интерфейса из импортированного конфига.
        # Если импортирован валидный язык, применяем его; иначе оставляем
        # текущий (set_language() сохраняет активный язык при невалидном коде).
        imported_language = imported_cfg.get("language")
        if isinstance(imported_language, str) and imported_language.strip():
            before = self.localization.current
            self.localization.set_language(imported_language)
            if self.localization.current != before:
                self.language_var.set(self.localization.current)
                self._apply_language(refit_window=False)

        # Обновление пункта размера сетки, сетки, темы и позиции окна
        self.grid_var.set(f"{self.config['rows']}x{self.config['cols']}")
        self.theme_var.set(self.theme_key)
        self._rebuild_grid()
        self._apply_theme()

        # Сборка 12.007: полный пересчёт геометрии окна после импорта.
        # Сбрасываем зафиксированную геометрию, чтобы Tkinter пересчитал
        # размер окна под импортированную сетку (иначе кнопки обрезались
        # при импорте конфигурации с другим размером сетки).
        grid_changed = (old_rows, old_cols) != (
            int(self.config["rows"]), int(self.config["cols"])
        )
        self.root.wm_geometry("")
        self.root.update_idletasks()

        saved_pos_ok = (
            grid_changed
            and bool(self.config.get("remember_window_pos", False))
            and self.config.get("window_x") is not None
            and self.config.get("window_y") is not None
        )
        if saved_pos_ok:
            # Применяем сохранённую позицию с учётом НОВОГО размера окна:
            # validate_window_position() прижмёт координаты к границам экрана,
            # если окно после расширения сетки вылезает за правый/нижний край.
            win_w = self.root.winfo_reqwidth()
            win_h = self.root.winfo_reqheight()
            pos = validate_window_position(
                self.config.get("window_x"),
                self.config.get("window_y"),
                win_w,
                win_h,
            )
            if pos is not None:
                x, y = pos
                self.root.geometry(f"{win_w}x{win_h}+{x}+{y}")
            else:
                self._fit_window_to_grid()
        else:
            # Размер сетки не менялся либо позиция не сохраняется —
            # штатная подгонка окна под сетку
            self._fit_window_to_grid()

    def _on_about(self) -> None:
        """Открывает модальное окно «О программе»."""
        show_about_dialog(self.root, self.theme_key, localization=self.localization)

    def _open_support(self) -> None:
        """Открывает страницу поддержки автора (Boosty) в браузере по умолчанию."""
        webbrowser.open(SUPPORT_URL)

    def _on_tile_left_click(self, index: int) -> None:
        slots = self.config["slots"]
        if index >= len(slots):
            return
        slot = slots[index]

        if not isinstance(slot, dict) or slot.get("kind", KIND_EMPTY) == KIND_EMPTY:
            self._open_assign_dialog(index, initial_slot=None)
            return

        # Антидребезг: игнорируем случайный двойной клик по плитке.
        # Для URL-слотов порог выше — браузер может открываться медленно.
        cooldown = 1.5 if slot.get("kind") == KIND_URL else 0.7
        now = time.monotonic()
        if now - self._last_tile_launch_ts.get(index, 0.0) < cooldown:
            return

        # Сборка 12.002: недоступный локальный путь — не запускаем, а
        # предлагаем исправить назначение через диалог подтверждения.
        if slot.get("kind") == KIND_FILE and not is_slot_target_available(slot):
            target = str(slot.get("target", "")).strip().strip('"').strip("'")
            go_edit = ask_confirm_dialog(
                parent=self.root,
                title=self.tr("dlg.path_unavailable.title"),
                message=self.tr("dlg.path_unavailable.msg", path=target),
                confirm_text=self.tr("dlg.edit"),
                theme_key=self.theme_key,
                localization=self.localization,
            )
            if go_edit:
                self._open_assign_dialog(index, initial_slot=slot)
            # После закрытия диалога обновляем плитки на случай,
            # если пользователь изменил назначение
            self._refresh_tiles()
            return

        # Сборка 12.005: сетевой UNC-путь — неблокирующая проверка доступности
        # с тайм-аутом 1.5 сек; курсор "watch" показывает, что UI занят проверкой,
        # при недоступном ресурсе предлагаем исправить назначение.
        raw_target = str(slot.get("target", ""))
        if slot.get("kind") == KIND_FILE and is_unc_path(raw_target):
            self.root.config(cursor="watch")
            self.root.update_idletasks()
            status = check_unc_path_available(raw_target, timeout=1.5)
            self.root.config(cursor="")
            if status is False or status is None:
                target = raw_target.strip().strip('"').strip("'")
                if status is False:
                    message = self.tr("dlg.net_unavailable.msg", path=target)
                else:
                    message = self.tr("dlg.net_timeout.msg", path=target)
                go_edit = ask_confirm_dialog(
                    parent=self.root,
                    title=self.tr("dlg.net_unavailable.title"),
                    message=message,
                    confirm_text=self.tr("dlg.edit"),
                    theme_key=self.theme_key,
                    localization=self.localization,
                )
                if go_edit:
                    self._open_assign_dialog(index, initial_slot=slot)
                self._refresh_tiles()
                return

        # Фиксируем время запуска для антидребезга.
        self._last_tile_launch_ts[index] = now
        ok, err_msg = launch_slot(slot)
        if ok:
            # Сборка 20: обновление индикаторов после успешного запуска —
            # первичное через 500 мс и контрольное через 1400 мс
            # (медленно стартующие процессы могут появиться позже).
            self.root.after(500, self._update_running_indicators)
            self.root.after(1400, self._update_running_indicators)
        if not ok and err_msg:
            # Сборка 12.007: темизированный диалог вместо системного messagebox
            show_message_dialog(
                self.root,
                APP_TITLE,
                err_msg,
                THEMES[self.theme_key],
                kind="warning",
                localization=self.localization,
            )

    # ==================== Перетаскивание кнопок (Drag-and-Drop), сборка 13.003 ====================

    def _on_tile_press(self, tile: "GridTile", event: tk.Event) -> None:
        """Фиксирует начало возможного перетаскивания на занятой ячейке.

        Пустые кнопки («+ Назначить») в перетаскивании не участвуют:
        для них нажатие/отпускание по-прежнему открывает диалог назначения.
        """
        slots = self.config["slots"]
        idx = tile.index
        self._drag_pending = False
        self._drag_source = None
        self._drag_target = None
        if idx >= len(slots):
            return
        slot = slots[idx]
        if not isinstance(slot, dict) or slot.get("kind", KIND_EMPTY) == KIND_EMPTY:
            return
        self._drag_pending = True
        self._drag_source = idx
        self._drag_start = (event.x_root, event.y_root)

    def _on_tile_motion(self, tile: "GridTile", event: tk.Event) -> None:
        """Обрабатывает движение с зажатой ЛКМ: активация переноса по порогу 8 px."""
        if not self._drag_pending or self._drag_source is None:
            return
        start_x, start_y = self._drag_start
        dx = event.x_root - start_x
        dy = event.y_root - start_y
        if not self._drag_active:
            # Пока смещение меньше порога — считаем обычным кликом
            if abs(dx) < DRAG_THRESHOLD and abs(dy) < DRAG_THRESHOLD:
                return
            self._start_drag()
        self._update_drag(event.x_root, event.y_root)

    def _start_drag(self) -> None:
        """Активирует режим перетаскивания: курсор "fleur" и плавающая плашка."""
        slots = self.config["slots"]
        src = self._drag_source
        if src is None or src >= len(slots):
            return
        slot = slots[src]
        t = self.theme
        self._drag_active = True
        self.root.config(cursor="fleur")

        # Плавающая мини-плашка в цветах текущей темы с рамкой
        plate = tk.Toplevel(self.root)
        plate.overrideredirect(True)
        plate.attributes("-topmost", True)
        outer = tk.Frame(plate, bg=t["border"])
        outer.pack(padx=1, pady=1)
        inner = tk.Frame(outer, bg=t["popup_bg"])
        inner.pack(padx=1, pady=1)
        icon_img = self._get_slot_icon(slot, t["fg"])
        icon_lbl = tk.Label(inner, image=icon_img, bg=t["popup_bg"], bd=0)
        icon_lbl.pack(side="left", padx=(8, 6), pady=4)
        # Сборка 14.003: локализованное имя службы на активном языке
        label = _raw_slot_label(slot, self.localization)
        text_lbl = tk.Label(
            inner,
            text=_ellipsize_text(label, self._label_font, 160),
            bg=t["popup_bg"],
            fg=t["fg"],
            font=FONT_TOP,
            bd=0,
        )
        text_lbl.pack(side="left", padx=(0, 10), pady=4)
        self._drag_plate = plate
        # Начальная позиция: со смещением, чтобы плашка не перекрывала курсор
        self._update_drag(self._drag_start[0], self._drag_start[1])

    def _update_drag(self, x_root: int, y_root: int) -> None:
        """Перемещает плавающую плашку и подсвечивает целевую ячейку под курсором."""
        if self._drag_plate is not None:
            # Смещение +14/+14 px от курсора: плашка не мешает определению
            # целевой ячейки под курсором
            self._drag_plate.geometry(f"+{x_root + 14}+{y_root + 14}")
        target = self._find_tile_at(x_root, y_root)
        if target is not None and target != self._drag_source:
            self._drag_target = target
            self._highlight_tile(target)
        else:
            self._drag_target = None
            self._clear_tile_highlight()

    def _find_tile_at(self, x_root: int, y_root: int) -> Optional[int]:
        """Возвращает индекс ячейки сетки по экранным координатам курсора.

        Проверка по координатам внутренних областей ячеек надёжнее всего.
        """
        for tile in self.tiles:
            wx = tile.inner.winfo_rootx()
            wy = tile.inner.winfo_rooty()
            ww = tile.inner.winfo_width()
            wh = tile.inner.winfo_height()
            if wx <= x_root < wx + ww and wy <= y_root < wy + wh:
                return tile.index
        return None

    def _highlight_tile(self, idx: int) -> None:
        """Подсвечивает целевую ячейку, снимая подсветку с предыдущей."""
        if self._drag_highlight_idx is not None and self._drag_highlight_idx != idx:
            self._restore_tile_bg(self._drag_highlight_idx)
        self._drag_highlight_idx = idx
        if 0 <= idx < len(self.tiles):
            self.tiles[idx]._apply_bg(self.theme["btn_active"])

    def _clear_tile_highlight(self) -> None:
        """Снимает подсветку целевой ячейки и восстанавливает её фон."""
        if self._drag_highlight_idx is not None:
            self._restore_tile_bg(self._drag_highlight_idx)
            self._drag_highlight_idx = None

    def _restore_tile_bg(self, idx: int) -> None:
        """Восстанавливает обычный/наведённый фон плитки после подсветки."""
        if 0 <= idx < len(self.tiles):
            tile = self.tiles[idx]
            tile._apply_bg(tile._bg_hover if tile._hovered else tile._bg_normal)

    def _on_tile_release(self, tile: "GridTile", event: tk.Event, inside: bool) -> None:
        """Отпускание ЛКМ: сброс перетаскивания либо штатный запуск назначения."""
        if self._drag_active:
            src = self._drag_source
            target = self._drag_target
            self._finish_drag()
            if (
                src is not None
                and target is not None
                and target != src
                and src < len(self.config["slots"])
            ):
                self.config["slots"] = reorder_slots(self.config["slots"], src, target)
                save_config(self.config)
                # Перерисовка сетки: индикаторы [!] и проверка доступности
                # путей пересчитываются для новых позиций кнопок
                self._refresh_tiles()
                self._fit_window_to_grid()
            return
        self._cancel_drag()
        if inside:
            self._on_tile_left_click(tile.index)

    def _finish_drag(self) -> None:
        """Уничтожает плавающую плашку и полностью сбрасывает состояние переноса."""
        if self._drag_plate is not None:
            try:
                self._drag_plate.destroy()
            except tk.TclError:
                pass
            self._drag_plate = None
        self._clear_tile_highlight()
        try:
            self.root.config(cursor="")
        except tk.TclError:
            pass
        self._drag_active = False
        self._drag_pending = False
        self._drag_source = None
        self._drag_target = None

    def _cancel_drag(self) -> None:
        """Безопасная отмена перетаскивания (Esc, потеря фокуса, перед меню)."""
        if self._drag_active or self._drag_pending:
            self._finish_drag()

    def _on_escape_press(self, _event: tk.Event) -> Optional[str]:
        """Esc во время перетаскивания мгновенно отменяет перенос (без сворачивания в трей)."""
        if self._drag_active:
            self._cancel_drag()
            return "break"
        return None

    def _on_tile_right_click(self, index: int, x_root: int, y_root: int) -> None:
        # Сборка 13.003: перед открытием контекстного меню сбрасываем
        # состояние перетаскивания, чтобы плавающая плашка не зависала
        self._cancel_drag()
        slots = self.config["slots"]
        if index >= len(slots):
            return
        slot = slots[index]
        if not isinstance(slot, dict) or slot.get("kind", KIND_EMPTY) == KIND_EMPTY:
            return

        self.context_menu.delete(0, "end")
        self.context_menu.add_command(
            label=self.tr("ctx.change"),
            command=lambda i=index: self._open_assign_dialog(i, initial_slot=self.config["slots"][i]),
        )
        self.context_menu.add_separator()
        self.context_menu.add_command(
            label=self.tr("ctx.reset"),
            command=lambda i=index: self._confirm_reset_slot(i),
        )
        try:
            self.context_menu.tk_popup(x_root, y_root)
        finally:
            self.context_menu.grab_release()

    def _open_assign_dialog(self, index: int, initial_slot: Optional[Dict[str, Any]]) -> None:
        assigned = get_assigned_service_ids(self.config["slots"], exclude_index=index)
        dlg = AssignDialog(
            parent=self.root,
            theme_key=self.theme_key,
            assigned_service_ids=assigned,
            initial_slot=initial_slot,
            localization=self.localization,
        )
        if dlg.result is not None:
            self.config["slots"][index] = dlg.result
            save_config(self.config)
            self._refresh_tiles()
            self._fit_window_to_grid()

    def _confirm_reset_slot(self, index: int) -> None:
        slot = self.config["slots"][index]
        # Сборка 14.003: локализованное имя кнопки на активном языке
        # (для встроенных служб — перевод ключом service.*), а не сырой label.
        title_name = _raw_slot_label(slot, self.localization) or self.tr(
            "dlg.reset.default_name"
        )
        ok = ask_confirm_dialog(
            parent=self.root,
            title=self.tr("dlg.reset.title"),
            message=self.tr("dlg.reset.msg", name=title_name),
            confirm_text=self.tr("dlg.reset.confirm"),
            theme_key=self.theme_key,
            localization=self.localization,
        )
        if ok:
            self.config["slots"][index] = make_empty_slot()
            save_config(self.config)
            self._refresh_tiles()
            self._fit_window_to_grid()


def _show_localization_recovery_dialog(parent: tk.Tk, theme_key: str) -> bool:
    """
    Сборка 14.001: темизированный диалог повреждённого localization.json.

    Показывается при старте, если LocalizationManager.load() вернул ошибку
    загрузки. Тексты берутся из встроенного эталонного словаря (ru), поэтому
    диалог корректен даже при полностью повреждённом localization.json.

    Возвращает True — «Восстановить стандартную локализацию»,
    False — «Выход» (крестик и Esc эквивалентны выходу).
    """
    theme = THEMES.get(theme_key, THEMES["windows"])
    texts = BUILTIN_LOCALIZATIONS[DEFAULT_LANGUAGE]["strings"]
    result = {"restore": False}

    win = tk.Toplevel(parent)
    win.withdraw()
    win.title(texts["loc.error.title"])
    win.resizable(False, False)
    win.transient(parent)
    win.configure(bg=theme["bg"], padx=16, pady=14)
    apply_window_icon(win)

    tk.Label(
        win,
        text=texts["loc.error.msg"],
        font=("Segoe UI", 9),
        fg=theme["fg"],
        bg=theme["bg"],
        justify="left",
        wraplength=340,
        anchor="w",
    ).pack(fill="x", pady=(0, 14))

    btn_bar = tk.Frame(win, bg=theme["bg"])
    btn_bar.pack(fill="x")

    def on_exit(event: Optional[tk.Event] = None) -> str:
        result["restore"] = False
        try:
            win.grab_release()
        except Exception:
            pass
        win.destroy()
        return "break"

    def on_restore(event: Optional[tk.Event] = None) -> str:
        result["restore"] = True
        try:
            win.grab_release()
        except Exception:
            pass
        win.destroy()
        return "break"

    # Кнопка «Выход» — самой правой, акцентная кнопка восстановления слева от неё
    exit_btn = tk.Button(
        btn_bar,
        text=texts["loc.exit"],
        font=("Segoe UI", 9),
        fg=theme["fg"],
        bg=theme["btn_bg"],
        activebackground=theme["btn_active"],
        activeforeground=theme["fg"],
        relief="solid",
        bd=1,
        width=11,
        command=on_exit,
    )
    exit_btn.pack(side="right")

    restore_btn = tk.Button(
        btn_bar,
        text=texts["loc.restore_long"],
        font=("Segoe UI", 9, "bold"),
        fg=theme["accent_fg"],
        bg=theme["accent"],
        activebackground=theme["accent"],
        activeforeground=theme["accent_fg"],
        relief="solid",
        bd=1,
        command=on_restore,
    )
    restore_btn.pack(side="right", padx=(0, 8))

    win.protocol("WM_DELETE_WINDOW", on_exit)
    win.bind("<Escape>", on_exit)
    win.bind("<Return>", on_restore)

    # Центрирование над родительским окном (аналог center_on_parent из dialogs)
    win.update_idletasks()
    req_w = win.winfo_reqwidth()
    req_h = win.winfo_reqheight()
    x = parent.winfo_rootx() + max((parent.winfo_width() - req_w) // 2, 0)
    y = parent.winfo_rooty() + max((parent.winfo_height() - req_h) // 2, 0)
    win.geometry(f"+{max(x, 0)}+{max(y, 0)}")

    win.deiconify()
    win.grab_set()
    win.focus_set()
    parent.wait_window(win)
    return result["restore"]


def _cleanup_stale_mei_dirs() -> None:
    """
    Сборка 17: тихая очистка брошенных временных папок _MEI* от предыдущих
    запусков onefile-сборки LauncherPPK (старше 1 часа и не занятые копиями).
    Удаление best-effort через shutil.rmtree(..., ignore_errors=True):
    это не копит мусор на диске и снижает риск ложных срабатываний
    антивирусов на «подозрительные» временные каталоги.
    """
    import shutil
    import tempfile
    import time

    cutoff = time.time() - 3600  # папки моложе 1 часа не трогаем
    temp_dir = tempfile.gettempdir()
    try:
        names = os.listdir(temp_dir)
    except OSError:
        return
    for name in names:
        if not name.startswith("_MEI"):
            continue
        path = os.path.join(temp_dir, name)
        if not os.path.isdir(path):
            continue
        try:
            if os.path.getmtime(path) >= cutoff:
                continue
        except OSError:
            continue
        # Защита живой запущенной копии: её главный файл _MEIxxxx.exe
        # заблокирован Windows, поэтому пробующее переименование укажет
        # на занятость папки — такую папку пропускаем.
        busy = False
        try:
            for entry in os.listdir(path):
                if entry.lower().endswith(".exe"):
                    probe = os.path.join(path, entry)
                    try:
                        os.rename(probe, probe + ".chk")
                        os.rename(probe + ".chk", probe)
                    except OSError:
                        busy = True
                    break
        except OSError:
            continue
        if busy:
            continue
        shutil.rmtree(path, ignore_errors=True)


def main() -> None:
    # Сборка 13.005: защита от запуска второго экземпляра. Если приложение
    # уже работает — сигнализируем ему именованным событием активации и
    # тихо завершаемся, не создавая окна и не трогая config.json.
    is_primary, instance_mutex = acquire_single_instance()
    if not is_primary:
        signal_existing_instance()
        return
    # Сборка 17: первичная копия тихо подчищает брошенные старые папки _MEI*
    # от предыдущих запусков (лучше, чем копить мусор и провоцировать
    # блокировки временных DLL антивирусом при следующем старте).
    _cleanup_stale_mei_dirs()
    activate_event = create_activate_event()
    root = tk.Tk()
    root.withdraw()

    # Сборка 14.001: ядро локализации. localization.json загружается сразу
    # после Single Instance; при повреждении файла показывается темизированный
    # диалог восстановления (тема берётся из config.json), «Выход» корректно
    # освобождает ресурсы Single Instance и завершает работу.
    loc = LocalizationManager()
    load_error = loc.load()
    if load_error:
        cfg = load_config()
        theme_key = cfg.get("theme", "windows")
        if theme_key not in THEMES:
            theme_key = "windows"
        root.deiconify()
        restore = _show_localization_recovery_dialog(root, theme_key)
        root.withdraw()
        if not restore:
            root.destroy()
            release_single_instance(instance_mutex)
            close_activate_event(activate_event)
            return
        restore_default_localization()
        loc = LocalizationManager()
        loc.load()

    LauncherApp(
        root,
        instance_mutex=instance_mutex,
        activate_event=activate_event,
        localization=loc,
    )
    root.mainloop()


if __name__ == "__main__":
    main()
