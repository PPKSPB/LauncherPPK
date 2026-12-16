# -*- coding: utf-8 -*-
"""
LauncherPPK v09 — главный модуль приложения (main_v09.py).
Реализует главное окно с фиксированной сеткой (от 2x2 до 5x5),
верхнюю панель «Опции ▾» (размер сетки, тема оформления, выход),
прямоугольные кнопки 188x38 px с программными иконками 18x18 px,
запуск назначенных действий по ЛКМ и редактирование/сброс по ПКМ.
"""

import tkinter as tk
from tkinter import messagebox
from typing import Any, Dict, List, Optional

from core_v09 import (
    APP_TITLE,
    APP_VERSION,
    BUTTON_HEIGHT,
    BUTTON_WIDTH,
    KIND_EMPTY,
    MAX_GRID,
    MIN_GRID,
    THEMES,
    build_icon,
    get_assigned_service_ids,
    get_slot_icon_key,
    launch_slot,
    load_config,
    make_empty_slot,
    resize_slots,
    save_config,
)
from dialogs_v09 import AssignDialog, ask_confirm_dialog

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

        self.config: Dict[str, Any] = load_config()
        self.icon_cache: Dict[str, tk.PhotoImage] = {}
        self.tiles: List[GridTile] = []

        self._build_layout()
        self._rebuild_grid()
        self._apply_theme()

        self.root.update_idletasks()
        self._center_main_window()
        self.root.deiconify()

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

        self.options_menu.add_cascade(label="Размер сетки", menu=self.grid_menu)
        self.options_menu.add_cascade(label="Тема оформления", menu=self.theme_menu)
        self.options_menu.add_separator()
        self.options_menu.add_command(label="Выход", command=self.root.destroy)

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

        for menu in (self.options_menu, self.grid_menu, self.theme_menu, self.context_menu):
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
