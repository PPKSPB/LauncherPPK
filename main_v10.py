# -*- coding: utf-8 -*-
"""
LauncherPPK v09 — главный модуль приложения (main_v09.py).
Реализует главное окно с фиксированной сеткой (от 2x2 до 5x5),
верхнюю панель «Опции ▾» (размер сетки, тема оформления, выход),
прямоугольные кнопки 188x38 px с программными иконками 18x18 px,
запуск назначенных действий по ЛКМ и редактирование/сброс по ПКМ.
"""

import sys
import tkinter as tk
from tkinter import filedialog, messagebox
from typing import Any, Dict, List, Optional

from core_v10 import (
    APP_TITLE,
    APP_VERSION,
    BUTTON_HEIGHT,
    BUTTON_WIDTH,
    KIND_EMPTY,
    MAX_GRID,
    MIN_GRID,
    THEMES,
    SystemTrayIcon,
    build_icon,
    export_config_to_file,
    get_assigned_service_ids,
    get_slot_icon_key,
    import_config_from_file,
    launch_slot,
    load_config,
    make_empty_slot,
    resize_slots,
    save_config,
    set_windows_autostart,
    validate_window_position,
)
from dialogs_v10 import AssignDialog, apply_window_icon, ask_confirm_dialog, show_about_dialog

FONT_TOP = ("Segoe UI", 9)
FONT_BTN = ("Segoe UI", 9)
FONT_BTN_EMPTY = ("Segoe UI", 9)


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
    ) -> None:
        self.index = index
        self.on_left_click = on_left_click
        self.on_right_click = on_right_click
        self._hovered = False
        self._bg_normal = "#FFFFFF"
        self._bg_hover = "#E5F1FB"
        self._bg_active = "#CCE4F7"
        self._icon_ref: Optional[tk.PhotoImage] = None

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
        self.icon_lbl.pack(side="left", padx=(10, 8))

        self.text_lbl = tk.Label(
            self.inner,
            anchor="w",
            justify="left",
            bd=0,
            cursor="hand2",
        )
        self.text_lbl.pack(side="left", fill="both", expand=True, padx=(0, 8))

        for widget in (self.inner, self.icon_lbl, self.text_lbl):
            widget.bind("<Enter>", self._on_enter)
            widget.bind("<Leave>", self._on_leave)
            widget.bind("<ButtonPress-1>", self._on_press)
            widget.bind("<ButtonRelease-1>", self._on_release)
            widget.bind("<Button-3>", self._on_rclick)

    def render(self, slot: Dict[str, Any], theme: Dict[str, str], icon_img: tk.PhotoImage) -> None:
        """Обновляет внешний вид плитки под текущий слот и тему."""
        self._icon_ref = icon_img
        is_empty = not isinstance(slot, dict) or slot.get("kind", KIND_EMPTY) == KIND_EMPTY

        self._bg_normal = theme["btn_empty_bg"] if is_empty else theme["btn_bg"]
        self._bg_hover = theme["btn_hover"]
        self._bg_active = theme["btn_active"]

        fg_color = theme["fg_muted"] if is_empty else theme["fg"]
        font_use = FONT_BTN_EMPTY if is_empty else FONT_BTN

        if is_empty:
            display_text = "Назначить"
        else:
            raw_label = str(slot.get("label", "")).strip() or "Без названия"
            if slot.get("admin"):
                raw_label = f"{raw_label} [Адм.]"
            display_text = self._truncate_label(raw_label)

        self.border_frame.configure(bg=theme["border"])
        self.icon_lbl.configure(image=self._icon_ref, bg=self._bg_normal)
        self.text_lbl.configure(text=display_text, fg=fg_color, font=font_use, bg=self._bg_normal)
        self._apply_bg(self._bg_hover if self._hovered else self._bg_normal)

    @staticmethod
    def _truncate_label(text: str, max_chars: int = 23) -> str:
        if len(text) <= max_chars:
            return text
        return text[: max_chars - 1].rstrip() + "…"

    def _apply_bg(self, color: str) -> None:
        self.inner.configure(bg=color)
        self.icon_lbl.configure(bg=color)
        self.text_lbl.configure(bg=color)

    def _on_enter(self, _event: tk.Event) -> None:
        self._hovered = True
        self._apply_bg(self._bg_hover)

    def _on_leave(self, _event: tk.Event) -> None:
        self._hovered = False
        self._apply_bg(self._bg_normal)

    def _on_press(self, _event: tk.Event) -> None:
        self._apply_bg(self._bg_active)

    def _on_release(self, event: tk.Event) -> None:
        # Проверяем, что курсор остался в пределах плитки при отпускании ЛКМ
        w = self.inner.winfo_width()
        h = self.inner.winfo_height()
        rx = self.inner.winfo_pointerx() - self.inner.winfo_rootx()
        ry = self.inner.winfo_pointery() - self.inner.winfo_rooty()
        inside = (0 <= rx <= w) and (0 <= ry <= h)
        self._hovered = inside
        self._apply_bg(self._bg_hover if inside else self._bg_normal)
        if inside:
            self.on_left_click(self.index)

    def _on_rclick(self, event: tk.Event) -> None:
        self.on_right_click(self.index, event.x_root, event.y_root)


class LauncherApp:
    """Главное окно приложения LauncherPPK v09."""

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.withdraw()
        self.root.title(f"{APP_TITLE} {APP_VERSION}")
        self.root.resizable(False, False)
        apply_window_icon(self.root)

        self.config: Dict[str, Any] = load_config()
        self.icon_cache: Dict[str, tk.PhotoImage] = {}
        self.tiles: List[GridTile] = []

        # Иконка системного трея. Коллбэки вызываются из фонового Win32-потока,
        # поэтому перенаправляем их в главный цикл Tkinter через root.after.
        self.tray = SystemTrayIcon(
            on_restore=lambda: self.root.after(0, self._tray_restore),
            on_exit=lambda: self.root.after(0, self._quit_app),
        )

        self._build_layout()
        self._rebuild_grid()
        self._apply_theme()

        # Восстановление позиции окна после формирования сетки
        self.root.update_idletasks()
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

        # Крестик закрытия и кнопка сворачивания окна
        self.root.protocol("WM_DELETE_WINDOW", self._on_close_window)
        self.root.bind("<Unmap>", self._on_unmap)

    @property
    def theme_key(self) -> str:
        key = self.config.get("theme", "windows")
        return key if key in THEMES else "windows"

    @property
    def theme(self) -> Dict[str, str]:
        return THEMES[self.theme_key]

    def _build_layout(self) -> None:
        # Верхняя панель с кнопкой «Опции ▾»
        self.top_bar = tk.Frame(self.root, padx=8, pady=4)
        self.top_bar.pack(fill="x")

        self.options_btn = tk.Menubutton(
            self.top_bar,
            text="Опции ▾",
            font=FONT_TOP,
            relief="flat",
            bd=1,
            padx=8,
            pady=2,
            cursor="hand2",
        )
        self.options_btn.pack(side="left")

        self.options_menu = tk.Menu(self.options_btn, tearoff=0, font=FONT_TOP)
        self.options_btn.configure(menu=self.options_menu)

        # Подменю «Размер сетки»
        self.grid_menu = tk.Menu(self.options_menu, tearoff=0, font=FONT_TOP)
        self.grid_var = tk.StringVar(value=f"{self.config['rows']}x{self.config['cols']}")
        for size in range(MIN_GRID, MAX_GRID + 1):
            label = f"{size}×{size}"
            val = f"{size}x{size}"
            self.grid_menu.add_radiobutton(
                label=label,
                variable=self.grid_var,
                value=val,
                command=lambda r=size, c=size: self._on_change_grid(r, c),
            )

        # Подменю «Тема оформления»
        self.theme_menu = tk.Menu(self.options_menu, tearoff=0, font=FONT_TOP)
        self.theme_var = tk.StringVar(value=self.theme_key)
        for t_key, t_data in THEMES.items():
            self.theme_menu.add_radiobutton(
                label=t_data["title"],
                variable=self.theme_var,
                value=t_key,
                command=lambda k=t_key: self._on_change_theme(k),
            )

        # Подменю «Windows»: трей, позиция окна и автозапуск
        self.windows_menu = tk.Menu(self.options_menu, tearoff=0, font=FONT_TOP)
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

        self.windows_menu.add_checkbutton(
            label="Сворачивать в трей",
            variable=self.minimize_to_tray_var,
            command=self._on_toggle_minimize_to_tray,
        )
        self.windows_menu.add_checkbutton(
            label="Запоминать положение окна",
            variable=self.remember_window_pos_var,
            command=self._on_toggle_remember_window_pos,
        )
        self.windows_menu.add_separator()
        self.windows_menu.add_checkbutton(
            label="Запускать с Windows",
            variable=self.start_with_windows_var,
            command=self._on_toggle_start_with_windows,
        )
        self.windows_menu.add_checkbutton(
            label="Запускать свёрнутым",
            variable=self.start_minimized_var,
            command=self._on_toggle_start_minimized,
            state="normal" if self.start_with_windows_var.get() else "disabled",
        )
        # Индекс пункта «Запускать свёрнутым» для изменения его состояния
        self._minimized_item_index = self.windows_menu.index("end")

        self.options_menu.add_cascade(label="Размер сетки", menu=self.grid_menu)
        self.options_menu.add_cascade(label="Тема оформления", menu=self.theme_menu)
        self.options_menu.add_cascade(label="Windows", menu=self.windows_menu)
        self.options_menu.add_separator()
        self.options_menu.add_command(label="Экспорт настроек...", command=self._on_export_config)
        self.options_menu.add_command(label="Импорт настроек...", command=self._on_import_config)
        self.options_menu.add_separator()
        self.options_menu.add_command(label="О программе", command=self._on_about)
        self.options_menu.add_separator()
        self.options_menu.add_command(label="Выход", command=self._quit_app)

        # Разделитель под верхней панелью
        self.top_sep = tk.Frame(self.root, height=1)
        self.top_sep.pack(fill="x")

        # Контейнер сетки кнопок
        self.grid_frame = tk.Frame(self.root, padx=10, pady=10)
        self.grid_frame.pack()

        # Контекстное меню ПКМ для назначенной кнопки
        self.context_menu = tk.Menu(self.root, tearoff=0, font=FONT_TOP)

    def _get_icon(self, icon_key: str, color: str) -> tk.PhotoImage:
        cache_id = f"{icon_key}:{color}"
        img = self.icon_cache.get(cache_id)
        if img is None:
            img = build_icon(self.root, icon_key, color)
            self.icon_cache[cache_id] = img
        return img

    def _rebuild_grid(self) -> None:
        for child in self.grid_frame.winfo_children():
            child.destroy()
        self.tiles.clear()

        rows = int(self.config["rows"])
        cols = int(self.config["cols"])

        for r in range(rows):
            for c in range(cols):
                idx = r * cols + c
                tile = GridTile(
                    parent=self.grid_frame,
                    index=idx,
                    on_left_click=self._on_tile_left_click,
                    on_right_click=self._on_tile_right_click,
                )
                tile.border_frame.grid(row=r, column=c, padx=4, pady=4)
                self.tiles.append(tile)

    def _apply_theme(self) -> None:
        t = self.theme
        self.root.configure(bg=t["bg"])
        self.top_bar.configure(bg=t["panel_bg"])
        self.top_sep.configure(bg=t["border"])
        self.grid_frame.configure(bg=t["bg"])

        self.options_btn.configure(
            bg=t["panel_bg"],
            fg=t["fg"],
            activebackground=t["btn_hover"],
            activeforeground=t["fg"],
        )

        for menu in (
            self.options_menu,
            self.grid_menu,
            self.theme_menu,
            self.windows_menu,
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
        for idx, tile in enumerate(self.tiles):
            slot = slots[idx] if idx < len(slots) else make_empty_slot()
            is_empty = not isinstance(slot, dict) or slot.get("kind", KIND_EMPTY) == KIND_EMPTY
            icon_key = get_slot_icon_key(slot)
            icon_color = t["fg_muted"] if is_empty else t["accent"]
            icon_img = self._get_icon(icon_key, icon_color)
            tile.render(slot, t, icon_img)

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

    def _on_unmap(self, _event: tk.Event) -> None:
        """Сворачивание в трей при нажатии стандартной кнопки сворачивания."""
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

    def _tray_restore(self) -> None:
        """Восстановление окна из трея (вызывается в главном потоке Tkinter)."""
        self.root.deiconify()
        self.root.state("normal")
        self.root.lift()
        self.root.focus_force()
        # Убираем иконку из трея, чтобы не дублировать окно на панели задач
        self.tray.hide()

    def _quit_app(self) -> None:
        """Полный выход: сохранить позицию, уничтожить иконку трея, закрыть окно."""
        self._save_window_pos()
        self.tray.destroy()
        self.root.destroy()

    # ==================== Чекбоксы подменю «Windows» ====================

    def _on_toggle_minimize_to_tray(self) -> None:
        """Переключение «Сворачивать в трей»."""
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
            messagebox.showerror(
                APP_TITLE, err or "Не удалось изменить параметры автозапуска.",
                parent=self.root,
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
            messagebox.showerror(
                APP_TITLE, err or "Не удалось изменить параметры автозапуска.",
                parent=self.root,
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
                title="Уменьшение сетки",
                message=(
                    f"При уменьшении сетки до {new_rows}×{new_cols} "
                    f"будут удалены назначенные кнопки ({dropped_count} шт.).\n\n"
                    "Продолжить изменение размера сетки?"
                ),
                confirm_text="Уменьшить",
                theme_key=self.theme_key,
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
        self.root.update_idletasks()
        self.root.geometry("")

    # ==================== Экспорт / импорт настроек и «О программе» ====================

    def _on_export_config(self) -> None:
        """Экспорт текущей конфигурации в JSON-файл (резервная копия)."""
        target = filedialog.asksaveasfilename(
            parent=self.root,
            title="Экспорт настроек",
            defaultextension=".json",
            initialfile="LauncherPPK_backup.json",
            filetypes=[
                ("Файлы JSON", "*.json"),
                ("Все файлы", "*.*"),
            ],
        )
        if not target:
            return
        ok, err = export_config_to_file(target, self.config)
        if not ok:
            messagebox.showerror(
                APP_TITLE, err or "Не удалось экспортировать настройки.",
                parent=self.root,
            )
            return
        messagebox.showinfo(
            APP_TITLE,
            f"Настройки успешно экспортированы в файл:\n{target}",
            parent=self.root,
        )

    def _on_import_config(self) -> None:
        """Импорт конфигурации из JSON-файла с полной синхронизацией интерфейса."""
        source = filedialog.askopenfilename(
            parent=self.root,
            title="Импорт настроек",
            filetypes=[
                ("Файлы JSON", "*.json"),
                ("Все файлы", "*.*"),
            ],
        )
        if not source:
            return
        imported_cfg, err = import_config_from_file(source)
        if imported_cfg is None:
            # Текущие настройки не изменяются
            messagebox.showerror(
                APP_TITLE, err or "Не удалось импортировать настройки.",
                parent=self.root,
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
            messagebox.showerror(
                APP_TITLE,
                "Настройки импортированы, но не удалось обновить параметры автозапуска:\n"
                + (reg_err or "неизвестная ошибка"),
                parent=self.root,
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

        # Обновление пункта размера сетки, сетки, темы и позиции окна
        self.grid_var.set(f"{self.config['rows']}x{self.config['cols']}")
        self.theme_var.set(self.theme_key)
        self._rebuild_grid()
        self._apply_theme()
        if (old_rows, old_cols) != (int(self.config["rows"]), int(self.config["cols"])):
            self.root.update_idletasks()
            self.root.geometry("")
            self._apply_saved_position_or_center()

    def _on_about(self) -> None:
        """Открывает модальное окно «О программе»."""
        show_about_dialog(self.root, self.theme_key)

    def _on_tile_left_click(self, index: int) -> None:
        slots = self.config["slots"]
        if index >= len(slots):
            return
        slot = slots[index]

        if not isinstance(slot, dict) or slot.get("kind", KIND_EMPTY) == KIND_EMPTY:
            self._open_assign_dialog(index, initial_slot=None)
            return

        ok, err_msg = launch_slot(slot)
        if not ok and err_msg:
            messagebox.showerror(APP_TITLE, err_msg, parent=self.root)

    def _on_tile_right_click(self, index: int, x_root: int, y_root: int) -> None:
        slots = self.config["slots"]
        if index >= len(slots):
            return
        slot = slots[index]
        if not isinstance(slot, dict) or slot.get("kind", KIND_EMPTY) == KIND_EMPTY:
            return

        self.context_menu.delete(0, "end")
        self.context_menu.add_command(
            label="Изменить назначение...",
            command=lambda i=index: self._open_assign_dialog(i, initial_slot=self.config["slots"][i]),
        )
        self.context_menu.add_separator()
        self.context_menu.add_command(
            label="Сбросить назначение...",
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
        )
        if dlg.result is not None:
            self.config["slots"][index] = dlg.result
            save_config(self.config)
            self._refresh_tiles()

    def _confirm_reset_slot(self, index: int) -> None:
        slot = self.config["slots"][index]
        title_name = str(slot.get("label", "")).strip() or "выбранной кнопки"
        ok = ask_confirm_dialog(
            parent=self.root,
            title="Сброс назначения",
            message=f"Очистить назначение кнопки «{title_name}»?",
            confirm_text="Сбросить",
            theme_key=self.theme_key,
        )
        if ok:
            self.config["slots"][index] = make_empty_slot()
            save_config(self.config)
            self._refresh_tiles()


def main() -> None:
    root = tk.Tk()
    LauncherApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
