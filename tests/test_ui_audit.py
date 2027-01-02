# -*- coding: utf-8 -*-
"""
LauncherPPK — автоматический UI-аудитор (tests/test_ui_audit.py).

Наборы проверок (unittest.TestCase):
  • test_localization_all_views — переключение ru/en, отсутствие «сырых»
    ключей локализации (menu.*, dlg.*, btn.* и т.п.) в главном окне,
    пунктах меню ThemedPopupMenu (включая подменю), AssignDialog,
    диалоге подтверждения и окне «О программе»;
  • test_themes_switching_all_views — переключение всех 3 тем
    (windows / day / night), отсутствие TclError, применение палитр THEMES;
  • test_esc_behavior_menus_and_dialogs — послойное закрытие по Esc
    (меню, выпадающий список AssignDialog, диалоги);
  • test_cancel_button_always_rightmost — «Отмена» строго крайняя справа;
  • test_native_menu_behavior — меню «Настройки ▾» и контекстное меню
    плитки — нативные tk.Menu: состояние «Запускать свёрнутым»
    (disabled/normal), переключение автозапуска и привязка переменных;
  • test_assign_dialog_url_adaptive_fields — скрытие «Аргументов» и UAC
    при выборе типа URL;
  • test_grid_switch_speed_2x2_5x5 — скорость переключения сетки
    2x2 -> 5x5 -> 2x2 (3 цикла, замер time.perf_counter(), среднее
    <= 150.0 мс), все 25 слотов заполнены службами из SERVICES;
  • test_localization_auto_sync_new_keys — автоактуализация
    устаревшего localization.json при загрузке: недостающие встроенные
    ключи дописываются в файл, пользовательские значения и язык
    «de» не затираются.

Изоляция (AGENTS.md §6), 4 уровня в setUp/tearDown каждого теста:
  1) все пути каталога данных подменяются на tempfile.TemporaryDirectory
     (личные config.json / localization.json / %LOCALAPPDATA% не затрагиваются);
  2) системные запуски (subprocess.Popen/run, os.startfile, ShellExecuteW)
     и запись в реестр (set_windows_autostart) замоканы MagicMock;
  3) системный трей (SystemTrayIcon / Shell_NotifyIconW) и защита
     Single Instance отключены моками;
  4) корневое окно tk.Tk() создаётся скрытым (root.withdraw()) и гарантированно
     уничтожается в блоке finally (root.destroy()).

Запуск:   python tests/test_ui_audit.py
Отчёт:    Test_Results/audit_report.md
"""

import datetime
import json
import os
import re
import sys
import tempfile
import time
import unittest
from unittest import mock

import tkinter as tk
from tkinter import ttk

# Каталог проекта (родительский каталог папки tests/) — в sys.path,
# чтобы модули core_v19 / dialogs_v19 / main_v19 импортировались
# при прямом запуске «python tests/test_ui_audit.py».
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

import core_v19
import dialogs_v19
import main_v19

REPORT_DIR = os.path.join(PROJECT_ROOT, "Test_Results")
REPORT_PATH = os.path.join(REPORT_DIR, "audit_report.md")

# Метрики производительности для отчёта: заполняются тестами,
# печатаются в разделе «Производительность» audit_report.md.
AUDIT_METRICS: dict = {}

# «Сырой» ключ локализации, просочившийся в текст интерфейса
# (виды: menu.*, dlg.*, btn.*, dialog.* и другие префиксы проекта).
# «Сырой» ключ локализации, просочившийся в текст интерфейса
# (виды: menu.*, dlg.*, btn.*, dialog.* и другие префиксы проекта).
RAW_KEY_RE = re.compile(
    r"(?<![A-Za-z0-9_])"
    r"(?:menu|dlg|dialog|btn|button|theme|grid|windows|ctx|tray|hint|"
    r"service|service_desc|confirm|language|error|msg)"
    r"\.[a-z][A-Za-z0-9_]*"
)


class IsolatedUITestBase(unittest.TestCase):
    """Базовый класс тестов с 4-уровневой изоляцией (AGENTS.md §6)."""

    # ==================== изоляция: setUp / tearDown ====================

    def setUp(self):
        # --- Уровень 1: каталог данных -> временный каталог ---
        self._tmp = tempfile.TemporaryDirectory(prefix="launcherppk_audit_")
        self.tmp_dir = os.path.abspath(self._tmp.name)
        self._patches = []

        # Пути ядра: BASE_DIR / APP_DIR / config.json / localization.json /
        # кэш launcher.ico — строго во временный каталог.
        self._start_patch(mock.patch.object(core_v19, "get_base_dir", lambda: self.tmp_dir))
        self._start_patch(mock.patch.object(core_v19, "APP_DIR", self.tmp_dir))
        self._start_patch(mock.patch.object(main_v19, "APP_DIR", self.tmp_dir))
        self._start_patch(mock.patch.object(
            core_v19, "get_config_path",
            lambda: os.path.join(self.tmp_dir, core_v19.CONFIG_FILENAME)))
        self._start_patch(mock.patch.object(
            core_v19, "get_localization_path",
            lambda: os.path.join(self.tmp_dir, core_v19.LOCALIZATION_FILENAME)))
        self._start_patch(mock.patch.object(
            core_v19, "_get_icon_cache_path",
            lambda: os.path.join(self.tmp_dir, "LauncherPPK", "launcher.ico")))
        self._start_patch(mock.patch.dict(os.environ, {"LOCALAPPDATA": self.tmp_dir}))

        # --- Уровень 2: системные запуски программ/служб и реестр ---
        self._start_patch(mock.patch("subprocess.Popen"))
        self._start_patch(mock.patch("subprocess.run"))
        self._start_patch(mock.patch("os.startfile"))
        self._start_patch(mock.patch("ctypes.windll.shell32.ShellExecuteW"))
        self._start_patch(mock.patch.object(
            core_v19, "set_windows_autostart",
            new=mock.MagicMock(return_value=(True, ""))))
        self._start_patch(mock.patch.object(
            core_v19, "launch_slot",
            new=mock.MagicMock(return_value=(True, ""))))

        # --- Уровень 3: системный трей и Single Instance ---
        self._start_patch(mock.patch.object(
            core_v19, "SystemTrayIcon", new=mock.MagicMock()))
        self._start_patch(mock.patch.object(
            main_v19, "SystemTrayIcon", new=mock.MagicMock()))
        self._start_patch(mock.patch.object(
            core_v19, "acquire_single_instance",
            new=mock.MagicMock(return_value=(True, None))))
        self._start_patch(mock.patch.object(
            core_v19, "release_single_instance", new=mock.MagicMock()))
        self._start_patch(mock.patch.object(
            core_v19, "check_activate_event",
            new=mock.MagicMock(return_value=False)))
        self._start_patch(mock.patch.object(
            main_v19, "check_activate_event",
            new=mock.MagicMock(return_value=False)))

        # --- Уровень 4: скрытое корневое окно ---
        self.root = tk.Tk()
        self.root.withdraw()

    def tearDown(self):
        try:
            # Отмена висющих after-таймеров LauncherApp (опрос процессов
            # и отложенное обновление индикаторов), чтобы после
            # root.destroy() не возникало «invalid command name» в Tk.
            app = getattr(self, "_last_app", None)
            if app is not None:
                for attr in ("_proc_poll_id", "_indicator_after_id"):
                    after_id = getattr(app, attr, None)
                    if after_id is not None:
                        try:
                            self.root.after_cancel(after_id)
                        except Exception:
                            pass
                        setattr(app, attr, None)
            root = getattr(self, "root", None)
            if root is not None:
                root.destroy()
        finally:
            for patcher in reversed(self._patches):
                try:
                    patcher.stop()
                except Exception:
                    pass
            self._patches = []
            self._tmp.cleanup()

    # ==================== вспомогательные методы ====================

    def _start_patch(self, patcher):
        """Запускает patcher и запоминает для tearDown."""
        patcher.start()
        self._patches.append(patcher)

    def _make_localization(self, lang="ru"):
        """LocalizationManager с загрузкой localization.json из временного каталога."""
        loc = core_v19.LocalizationManager()
        loc.load(os.path.join(self.tmp_dir, core_v19.LOCALIZATION_FILENAME))
        loc.set_language(lang)
        return loc

    def _make_app(self, lang="ru"):
        """LauncherApp над скрытым root (трей и Single Instance замоканы)."""
        app = main_v19.LauncherApp(
            self.root,
            instance_mutex=None,
            activate_event=None,
            localization=self._make_localization(lang),
        )
        # Запоминаем экземпляр: tearDown отменяет его after-таймеры.
        self._last_app = app
        # LauncherApp в конце __init__ показывает окно — скрываем снова.
        self.root.withdraw()
        return app

    def _pump(self, seconds):
        """Прокрутить цикл событий в течение заданного времени (для after())."""
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            self.root.update()
            time.sleep(0.01)

    def _iter_widgets(self, widget):
        """Рекурсивный обход всех виджетов (включая сам widget)."""
        stack = [widget]
        while stack:
            current = stack.pop()
            yield current
            stack.extend(current.winfo_children())

    def _collect_widget_texts(self, widget):
        """Все тексты (text и textvariable) виджета и его потомков."""
        texts = []
        for child in self._iter_widgets(widget):
            if child is widget:
                continue
            try:
                value = child.cget("text")
                if isinstance(value, str) and value.strip():
                    texts.append(value)
            except tk.TclError:
                pass
            try:
                var_name = child.cget("textvariable")
                if var_name:
                    value = self.root.tk.globalgetvar(var_name)
                    if isinstance(value, str) and value.strip():
                        texts.append(value)
            except (tk.TclError, AttributeError):
                pass
        return texts

    def _find_label(self, widget, text):
        """Первый tk.Label с точным текстом в дереве виджета."""
        for child in self._iter_widgets(widget):
            if isinstance(child, tk.Label):
                try:
                    if child.cget("text") == text:
                        return child
                except tk.TclError:
                    pass
        return None

    def _find_button(self, widget, text):
        """Первая ttk.Button с точным текстом в дереве виджета."""
        for child in self._iter_widgets(widget):
            if isinstance(child, ttk.Button):
                try:
                    if child.cget("text") == text:
                        return child
                except tk.TclError:
                    pass
        return None

    def _click_widget_center(self, widget):
        """Симмулирует полный клик ЛКМ (нажатие + отпускание) в центре
        виджета с реальными экранными координатами.

        ThemedPopupMenu выбирает пункты по <ButtonRelease-1> (как нативные
        меню Windows), поэтому одного <Button-1> недостаточно."""
        self.root.update_idletasks()
        self.root.update()
        x = max(0, widget.winfo_width() // 2)
        y = max(0, widget.winfo_height() // 2)
        rx = widget.winfo_rootx() + x
        ry = widget.winfo_rooty() + y
        widget.event_generate(
            "<Button-1>", x=x, y=y, rootx=rx, rooty=ry)
        self.root.update()
        widget.event_generate(
            "<ButtonRelease-1>", x=x, y=y, rootx=rx, rooty=ry)
        self.root.update()

    @staticmethod
    def _find_raw_keys(texts):
        """Отфильтровать тексты с «сырыми» ключами локализации."""
        return sorted({text for text in texts if RAW_KEY_RE.search(text)})

    def _assert_results(self, results):
        """Все проверки драйвера модального диалога должны пройти."""
        results = list(results)
        self.assertTrue(
            results, "Драйвер модального диалога не выполнил ни одной проверки")
        for ok, message in results:
            self.assertTrue(ok, message)

    def _run_modal(self, factory, driver):
        """
        Запускает блокирующий модальный диалог factory() (внутри вызывает
        parent.wait_window). Пока диалог открыт, по таймеру root.after(80)
        вызывает driver(holder, results); все проверки драйвера добавляются
        в results как пары (ok, сообщение). Возвращает (results, holder).

        wait_window подменён: оригинал вызывается после планирования драйвера,
        поэтому диалог остаётся модальным, а тест не зависает.
        """
        results = []
        holder = {}
        orig_wait = tk.Misc.wait_window

        def run_driver():
            try:
                driver(holder, results)
            except Exception as exc:  # защита от зависания wait_window
                results.append((False, f"Исключение в драйвере модалки: {exc!r}"))
                try:
                    holder["win"].destroy()
                except Exception:
                    pass

        def spy_wait(_widget, win_to_wait=None):
            holder["win"] = win_to_wait
            after_id["id"] = self.root.after(80, run_driver)
            # Страховка от зависания: если драйвер не закрыл окно —
            # принудительно уничтожаем его через 8 секунд.
            def force_close():
                try:
                    if win_to_wait is not None and win_to_wait.winfo_exists():
                        win_to_wait.destroy()
                except Exception:
                    pass
            after_id["safe"] = self.root.after(8000, force_close)
            return orig_wait(_widget, win_to_wait)

        # Диалог должен быть видим для winfo_*-проверок координат и ismapped.
        self.root.deiconify()
        after_id = {"id": None, "safe": None}
        try:
            with mock.patch.object(tk.Misc, "wait_window", spy_wait):
                holder["ret"] = factory()
        finally:
            # Отменяем висющие таймеры драйвера, чтобы они не сработали
            # после уничтожения root («invalid command name» в Tk).
            for key in ("id", "safe"):
                if after_id.get(key) is not None:
                    try:
                        self.root.after_cancel(after_id[key])
                    except Exception:
                        pass
            self.root.withdraw()
        return results, holder

    def _run_assign_dialog(self, driver, theme_key="windows", lang="ru", slot=None):
        """
        Аналог _run_modal для AssignDialog: дополнительно перехватывает
        экземпляр диалога в holder["dlg"] (через spy на __init__), чтобы
        драйвер мог проверять его атрибуты. Возвращает список (ok, сообщение).
        """
        loc = self._make_localization(lang)
        results = []
        holder = {}
        orig_init = dialogs_v19.AssignDialog.__init__
        orig_wait = tk.Misc.wait_window

        def spy_init(_self, *args, **kwargs):
            holder["dlg"] = _self
            return orig_init(_self, *args, **kwargs)

        def run_driver():
            try:
                driver(holder, results)
            except Exception as exc:  # защита от зависания wait_window
                results.append((False, f"Исключение в драйвере AssignDialog: {exc!r}"))
                try:
                    holder["dlg"].win.destroy()
                except Exception:
                    pass

        def spy_wait(_widget, win_to_wait=None):
            holder["win"] = win_to_wait
            after_id["id"] = self.root.after(80, run_driver)
            # Страховка от зависания: если драйвер не закрыл окно —
            # принудительно уничтожаем его через 8 секунд.
            def force_close():
                try:
                    if win_to_wait is not None and win_to_wait.winfo_exists():
                        win_to_wait.destroy()
                except Exception:
                    pass
            after_id["safe"] = self.root.after(8000, force_close)
            return orig_wait(_widget, win_to_wait)

        after_id = {"id": None, "safe": None}
        self.root.deiconify()
        try:
            with mock.patch.object(dialogs_v19.AssignDialog, "__init__", spy_init), \
                    mock.patch.object(tk.Misc, "wait_window", spy_wait):
                dialogs_v19.AssignDialog(self.root, theme_key, set(), slot, loc)
        finally:
            # Отменяем висющие таймеры драйвера, чтобы они не сработали
            # после уничтожения root («invalid command name» в Tk).
            for key in ("id", "safe"):
                if after_id.get(key) is not None:
                    try:
                        self.root.after_cancel(after_id[key])
                    except Exception:
                        pass
            self.root.withdraw()
        return results


class TestUIAudit(IsolatedUITestBase):
    """Аудит интерфейса LauncherPPK: локализация, темы, Esc, кнопки, меню."""

    # ==================== 1. локализация ====================

    def test_localization_all_views(self):
        # Санити: словари ru/en действительно различаются и не отдают ключи.
        ru_mgr = self._make_localization("ru")
        en_mgr = self._make_localization("en")
        self.assertNotEqual(
            ru_mgr.tr("menu.exit"), en_mgr.tr("menu.exit"),
            "ru/en-переводы ключа menu.exit совпадают")
        for mgr in (ru_mgr, en_mgr):
            self.assertNotIn(mgr.tr("menu.exit"), ("menu.exit",),
                               "tr() вернул сырой ключ menu.exit")

        app = self._make_app("ru")
        self.root.update()

        for lang in ("ru", "en"):
            with self.subTest(language=lang):
                # Переключение языка интерфейса живого приложения.
                app._on_change_language(lang)
                self.root.update()
                self.assertEqual(app.localization.current, lang)

                # 1) Тексты главного окна.
                bad = self._find_raw_keys(self._collect_widget_texts(self.root))
                self.assertEqual(
                    bad, [], f"Непереведённые ключи в главном окне ({lang}): {bad}")

                # 2) Меню «Настройки ▾» и все подменю (нативные tk.Menu).
                app._build_options_menu()
                menu_texts = []
                for menu in (
                    app.options_menu,
                    app.grid_menu,
                    app.theme_menu,
                    app.windows_menu,
                    app.language_menu,
                ):
                    last = menu.index("end")
                    if last is None:
                        continue
                    for i in range(last + 1):
                        if menu.type(i) == "separator":
                            continue
                        label = menu.entrycget(i, "label")
                        if label:
                            menu_texts.append(label)
                bad = self._find_raw_keys(menu_texts)
                self.assertEqual(
                    bad, [], f"Непереведённые ключи в меню «Настройки» ({lang}): {bad}")

                # 3) AssignDialog (модальный, драйвер закрывает диалог).
                def drive_assign_scan(holder, results, _ctx="AssignDialog ({})".format(lang)):
                    win = holder["dlg"].win
                    bad = self._find_raw_keys(self._collect_widget_texts(win))
                    results.append((not bad, "Непереведённые ключи в {}: {}".format(_ctx, bad)))
                    holder["dlg"]._on_cancel()

                results = self._run_assign_dialog(drive_assign_scan, lang=lang)
                self._assert_results(results)

                # 4) Диалог подтверждения (тексты — как в _on_change_grid).
                loc = app.localization
                title = loc.tr("grid.shrink.title")
                message = loc.tr("grid.shrink.msg", rows=2, cols=2)
                confirm_text = loc.tr("grid.shrink.confirm")

                def drive_confirm_scan(holder, results, _ctx="Диалог подтверждения ({})".format(lang)):
                    bad = self._find_raw_keys(self._collect_widget_texts(holder["win"]))
                    results.append((not bad, "Непереведённые ключи в {}: {}".format(_ctx, bad)))
                    button = self._find_button(holder["win"], confirm_text)
                    results.append((button is not None,
                                    "Кнопка подтверждения не найдена в {}".format(_ctx)))
                    if button is not None:
                        button.invoke()

                results, holder = self._run_modal(
                    lambda: dialogs_v19.ask_confirm_dialog(
                        self.root, title, message, confirm_text, "windows", loc),
                    drive_confirm_scan,
                )
                self._assert_results(results)
                self.assertTrue(
                    holder.get("ret"),
                    "ask_confirm_dialog не вернул True после подтверждения")

                # 5) Окно «О программе».
                def drive_about_scan(holder, results, _ctx="Окно «О программе» ({})".format(lang)):
                    win = holder["win"]
                    bad = self._find_raw_keys(self._collect_widget_texts(win))
                    results.append((not bad, "Непереведённые ключи в {}: {}".format(_ctx, bad)))
                    if win is not None and win.winfo_exists():
                        win.event_generate("<Escape>")
                        self.root.update()

                results, _ = self._run_modal(
                    lambda: dialogs_v19.show_about_dialog(self.root, "windows", loc),
                    drive_about_scan,
                )
                self._assert_results(results)

    # ==================== 2. темы оформления ====================

    def _make_bg_check_driver(self, palette):
        """Драйвер: фон окна диалога совпадает с палитрой темы, затем Esc."""
        def drive(holder, results):
            win = holder.get("win")
            if win is None:
                results.append((False, "Окно диалога не было создано"))
                return
            actual = str(win.cget("bg")).lower()
            results.append((
                actual == palette["bg"].lower(),
                "Фон диалога {} != фон темы {}".format(actual, palette["bg"]),
            ))
            if win.winfo_exists():
                win.event_generate("<Escape>")
                self.root.update()
        return drive

    def test_themes_switching_all_views(self):
        app = self._make_app()
        self.root.update()

        for key in ("windows", "day", "night"):
            with self.subTest(theme=key):
                palette = core_v19.THEMES[key]

                # Главное окно: переключение темы без TclError, палитра применена.
                app._on_change_theme(key)
                self.root.update()
                self.assertEqual(app.theme_key, key)
                self.assertEqual(
                    str(app.root.cget("bg")).lower(), palette["bg"].lower(),
                    "Фон главного окна не соответствует теме {}".format(key))

                # Нативные меню (tk.Menu) окрашены в цвета темы.
                for menu in (
                    app.options_menu,
                    app.grid_menu,
                    app.theme_menu,
                    app.windows_menu,
                    app.language_menu,
                    app.context_menu,
                ):
                    self.assertEqual(
                        str(menu.cget("bg")).lower(), palette["popup_bg"].lower(),
                        "Фон меню не соответствует popup_bg темы {}".format(key))
                    self.assertEqual(
                        str(menu.cget("activebackground")).lower(),
                        palette["popup_hover"].lower(),
                        "Активный фон меню не соответствует popup_hover темы {}".format(key))
                    self.assertEqual(
                        str(menu.cget("selectcolor")).lower(), palette["accent"].lower(),
                        "Selectcolor меню не соответствует accent темы {}".format(key))

                # Диалог подтверждения в цветах темы.
                results, _ = self._run_modal(
                    lambda k=key: dialogs_v19.ask_confirm_dialog(
                        self.root, "Аудит темы", "Проверка фона", "ОК", k),
                    self._make_bg_check_driver(palette),
                )
                self._assert_results(results)

                # Окно «О программе» в цветах темы.
                results, _ = self._run_modal(
                    lambda k=key: dialogs_v19.show_about_dialog(self.root, k),
                    self._make_bg_check_driver(palette),
                )
                self._assert_results(results)

    # ==================== 3. поведение Esc ====================

    def test_esc_behavior_menus_and_dialogs(self):
        # 1) Меню «Настройки ▾» и контекстное меню плитки — нативные
        # tk.Menu: их Esc-закрытие обеспечивается внутренним grab самого
        # Tk (синтетическими клавишными событиями не проверяется), поэтому
        # здесь — структурная проверка нативности и каскадов меню.
        app = self._make_app()
        self.root.update()
        self.assertIsInstance(app.options_menu, tk.Menu)
        self.assertIsInstance(app.context_menu, tk.Menu)
        last = app.options_menu.index("end")
        self.assertIsNotNone(last, "Меню «Настройки ▾» пустое")
        cascade_labels = [
            app.options_menu.entrycget(i, "label")
            for i in range(last + 1)
            if app.options_menu.type(i) == "cascade"
        ]
        self.assertEqual(
            len(cascade_labels), 4,
            "В меню «Настройки ▾» ожидалось 4 подменю (сетка/тема/Windows/язык)")
        self.root.withdraw()
        self.root.update()

        # 2) AssignDialog: первое Esc — только выпадающий список,
        #    второе Esc — сам диалог.
        def drive_assign(holder, results):
            dlg = holder["dlg"]
            dlg.win.update_idletasks()
            self.root.update()
            dlg._toggle_dropdown()
            self.root.update()
            results.append((dlg.dropdown is not None,
                            "Выпадающий список не открылся"))
            if dlg.dropdown is None:
                return
            # Первое Esc — закрывает только список. Клавижное событие Tk
            # диспатчит окну с фокусом: при открытии списка приложение
            # само вызывает popup.focus_set(), поэтому Esc генерируется
            # на окне popup (focus_set не вызывает Configure и не ломает
            # послойность).
            popup = dlg.dropdown.popup
            popup.focus_set()
            self.root.update()
            popup.event_generate("<Escape>")
            self.root.update()
            results.append((dlg.dropdown is None,
                            "Первое Esc не закрыло выпадающий список"))
            results.append((dlg.win.winfo_exists(),
                            "Первое Esc закрыло сам AssignDialog (неверно)"))
            # Второе Esc — закрывает диалог. Фокус принудительно на диалог
            # (список уже закрыт, поэтому Configure от focus_force безопасен).
            dlg.win.focus_force()
            self.root.update()
            dlg.win.event_generate("<Escape>")
            self.root.update()
            results.append((not dlg.win.winfo_exists(),
                            "Второе Esc не закрыло AssignDialog"))

        results = self._run_assign_dialog(drive_assign)
        self._assert_results(results)

        # 3) Esc закрывает диалог подтверждения.
        def drive_confirm(holder, results):
            win = holder["win"]
            self.root.update()
            # Клавижное событие диспатчится окну с фокусом — принудительно
            # ставим фокус на окно подтверждения.
            win.focus_force()
            self.root.update()
            win.event_generate("<Escape>")
            self.root.update()
            results.append((not win.winfo_exists(),
                            "Esc не закрыл диалог подтверждения"))

        results, _ = self._run_modal(
            lambda: dialogs_v19.ask_confirm_dialog(
                self.root, "Аудит", "Esc-проверка", "ОК", "windows"),
            drive_confirm,
        )
        self._assert_results(results)

        # 4) Esc закрывает окно «О программе».
        def drive_about(holder, results):
            win = holder["win"]
            self.root.update()
            # Клавижное событие диспатчится окну с фокусом — принудительно
            # ставим фокус на окно «О программе».
            win.focus_force()
            self.root.update()
            win.event_generate("<Escape>")
            self.root.update()
            results.append((not win.winfo_exists(),
                            "Esc не закрыл окно «О программе»"))

        results, _ = self._run_modal(
            lambda: dialogs_v19.show_about_dialog(self.root, "windows"),
            drive_about,
        )
        self._assert_results(results)

    # ==================== 4. «Отмена» всегда крайняя справа ====================

    def test_cancel_button_always_rightmost(self):
        # AssignDialog: «Отмена» правее кнопки «Сохранить».
        def drive_assign(holder, results):
            dlg = holder["dlg"]
            self.root.update()
            results.append((
                dlg.cancel_btn.winfo_rootx() > dlg.ok_btn.winfo_rootx(),
                "AssignDialog: кнопка «Отмена» не крайняя справа",
            ))
            # Обязательное закрытие диалога, иначе wait_window зависнет.
            if dlg.win.winfo_exists():
                dlg._on_cancel()

        results = self._run_assign_dialog(drive_assign)
        self._assert_results(results)

        # Диалог подтверждения: «Отмена» правее кнопки подтверждения.
        loc = self._make_localization("ru")
        cancel_text = loc.tr("dlg.cancel")
        confirm_text = "Сбросить назначение"

        def drive_confirm(holder, results):
            win = holder["win"]
            self.root.update()
            cancel_btn = self._find_button(win, cancel_text)
            confirm_btn = self._find_button(win, confirm_text)
            results.append((
                cancel_btn is not None and confirm_btn is not None,
                "Кнопки «Отмена»/«Сбросить назначение» не найдены в диалоге",
            ))
            if cancel_btn is not None and confirm_btn is not None:
                results.append((
                    cancel_btn.winfo_rootx() > confirm_btn.winfo_rootx(),
                    "Диалог подтверждения: «Отмена» не крайняя справа",
                ))
            win.event_generate("<Escape>")
            self.root.update()

        results, _ = self._run_modal(
            lambda: dialogs_v19.ask_confirm_dialog(
                self.root, "Аудит кнопок", "Проверка порядка", confirm_text,
                "windows", loc),
            drive_confirm,
        )
        self._assert_results(results)

    # ==================== 5. поведение нативных меню (tk.Menu) ====================

    def test_native_menu_behavior(self):
        app = self._make_app()
        self.root.update()

        # 1) Меню «Настройки ▾» и контекстное меню плитки — нативные tk.Menu.
        self.assertIsInstance(app.options_menu, tk.Menu)
        self.assertIsInstance(app.grid_menu, tk.Menu)
        self.assertIsInstance(app.theme_menu, tk.Menu)
        self.assertIsInstance(app.windows_menu, tk.Menu)
        self.assertIsInstance(app.language_menu, tk.Menu)
        self.assertIsInstance(app.context_menu, tk.Menu)

        # 2) Автозапуск выключен — «Запускать свёрнутым» state="disabled".
        app.start_with_windows_var.set(False)
        app._build_options_menu()
        idx = app._minimized_item_index
        self.assertEqual(app.windows_menu.type(idx), "checkbutton")
        self.assertEqual(
            app.windows_menu.entrycget(idx, "label"),
            app.tr("windows.start_minimized"))
        self.assertEqual(
            app.windows_menu.entrycget(idx, "state"), "disabled",
            "«Запускать свёрнутым» активен при выключенном автозапуске")

        # 3) Автозапуск включён: переключение делает сам checkbutton
        #    (BooleanVar), затем срабатывает command (реестр замокан) —
        #    пункт становится активным (state="normal").
        app.start_with_windows_var.set(True)
        app._on_toggle_start_with_windows()
        self.assertTrue(app.start_with_windows_var.get())
        self.assertEqual(app.windows_menu.entrycget(idx, "state"), "normal")

        # 4) «Запускать свёрнутым»: переключение делает checkbutton
        #    (BooleanVar), затем command — значение сохраняется в конфиг.
        before = bool(app.start_minimized_var.get())
        app.start_minimized_var.set(not before)
        app._on_toggle_start_minimized()
        self.assertEqual(
            app.config.get("start_minimized"), not before,
            "Состояние «Запускать свёрнутым» не сохранено в конфиг")

        # 5) Отключение автозапуска — свёрнутый запуск сбрасывается,
        #    пункт снова блокируется (state="disabled").
        app.start_minimized_var.set(True)
        app.start_with_windows_var.set(False)
        app._on_toggle_start_with_windows()
        self.assertFalse(app.start_with_windows_var.get())
        self.assertFalse(app.start_minimized_var.get())
        self.assertEqual(
            app.windows_menu.entrycget(idx, "state"), "disabled",
            "«Запускать свёрнутым» не заблокирован при выключенном автозапуске")

        # 6) Радиопункты подменю привязаны к переменным состояния.
        self.assertEqual(app.grid_menu.type(0), "radiobutton")
        self.assertEqual(
            app.grid_menu.entrycget(0, "label"),
            app.tr("grid.size", rows=core_v19.MIN_GRID, cols=core_v19.MIN_GRID))
        self.assertEqual(
            str(app.grid_menu.entrycget(0, "variable")), str(app.grid_var),
            "Радиопункт «Размер сетки» не привязан к grid_var")
        self.assertEqual(app.theme_menu.type(0), "radiobutton")

    # ==================== 6. адаптивные поля AssignDialog (URL) ====================

    def test_assign_dialog_url_adaptive_fields(self):
        def drive(holder, results):
            dlg = holder["dlg"]
            self.root.update()

            # По умолчанию выбрана служба — поля аргументов и UAC видимы.
            results.append((
                dlg.args_entry.winfo_ismapped(),
                "Поле «Аргументы» скрыто при выбранной службе"))
            results.append((
                dlg.admin_chk.winfo_ismapped(),
                "Чекбокс UAC скрыт при выбранной службе"))

            # Тип URL — «Аргументы» и UAC скрываются.
            dlg._apply_choice(dialogs_v19.CHOICE_URL)
            self.root.update()
            results.append((
                not dlg.args_entry.winfo_ismapped(),
                "Поле «Аргументы» не скрыто при типе URL"))
            results.append((
                not dlg.admin_chk.winfo_ismapped(),
                "Чекбокс UAC не скрыт при типе URL"))

            # Тип «системная служба» — поля снова отображаются.
            service_id = core_v19.SERVICES[0]["id"]
            dlg._apply_choice(service_id)
            self.root.update()
            results.append((
                dlg.args_entry.winfo_ismapped(),
                "Поле «Аргументы» не восстановлено при службе"))
            results.append((
                dlg.admin_chk.winfo_ismapped(),
                "Чекбокс UAC не восстановлен при службе"))

            # Тип «Обзор (программа или файл)» — поля видны.
            dlg._apply_choice(dialogs_v19.CHOICE_FILE)
            self.root.update()
            results.append((
                dlg.args_entry.winfo_ismapped(),
                "Поле «Аргументы» не видно при типе «Обзор»"))
            results.append((
                dlg.admin_chk.winfo_ismapped(),
                "Чекбокс UAC не виден при типе «Обзор»"))

            # Обязательное закрытие диалога, иначе wait_window зависнет.
            if dlg.win.winfo_exists():
                dlg._on_cancel()

        results = self._run_assign_dialog(drive)
        self._assert_results(results)

    # ==================== 7. скорость переключения сетки 2x2 <-> 5x5 ====================

    def test_grid_switch_speed_2x2_5x5(self):
        # Все 25 слотов заполнены встроенными службами из SERVICES:
        # resize_slots подменён шаблоном, возвращающим полный список
        # (при сжатии потерь нет — диалог подтверждения не вызывается).
        full_slots = [
            core_v19.make_service_slot(svc["id"]) for svc in core_v19.SERVICES
        ]
        self.assertEqual(len(full_slots), len(core_v19.SERVICES))
        self.assertEqual(len(full_slots), 25)
        self._start_patch(mock.patch.object(
            main_v19, "resize_slots",
            side_effect=lambda _old, _or, _oc, nr, nc: (
                list(full_slots[: nr * nc]), 0)))
        # Страховка: даже при потере слотов модальный диалог не блокирует тест.
        self._start_patch(mock.patch.object(
            main_v19, "ask_confirm_dialog", return_value=True))

        # Изолированный экземпляр со стартовой сеткой 2x2 (default_config).
        app = self._make_app()
        self.assertEqual(
            (int(app.config["rows"]), int(app.config["cols"])),
            (core_v19.MIN_GRID, core_v19.MIN_GRID),
            "Стартовая сетка должна быть 2x2")

        # Прогревочный кадр: первая отрисовка и кэш иконок/светодиодов.
        app.root.update()

        # 3 цикла переключения 2x2 -> 5x5 -> 2x2; замеряется только
        # переход 2x2 -> 5x5 (включая app.root.update()).
        limit_ms = 150.0
        times_ms = []
        for _ in range(3):
            start = time.perf_counter()
            app._on_change_grid(core_v19.MAX_GRID, core_v19.MAX_GRID)
            app.root.update()
            times_ms.append((time.perf_counter() - start) * 1000.0)
            app._on_change_grid(core_v19.MIN_GRID, core_v19.MIN_GRID)
            app.root.update()

        avg_ms = sum(times_ms) / len(times_ms)
        AUDIT_METRICS["grid_switch_2x2_5x5"] = {
            "times_ms": times_ms,
            "avg_ms": avg_ms,
            "limit_ms": limit_ms,
        }
        self.assertLessEqual(
            avg_ms, limit_ms,
            "Среднее время переключения 2x2 -> 5x5 {:.1f} мс превышает "
            "норматив {:.1f} мс".format(avg_ms, limit_ms))

    # ==================== 8. автоактуализация localization.json ====================

    def test_localization_auto_sync_new_keys(self):
        # Устаревший localization.json во временном каталоге: в блоках
        # ru/en нет новых ключей (menu.hotkey, hotkey.title), значение
        # существующего ключа menu.settings изменено пользователем,
        # добавлен собственный язык «de».
        old_data = {
            "ru": {
                "name": "Русский",
                "strings": {
                    "menu.settings": "Мои настройки",
                },
            },
            "en": {
                "name": "English",
                "strings": {
                    "menu.settings": "My Settings",
                },
            },
            "de": {
                "name": "Deutsch",
                "strings": {
                    "menu.settings": "Meine Einstellungen",
                    "custom.only": "Только мой ключ",
                },
            },
        }
        temp_path = os.path.join(self.tmp_dir, core_v19.LOCALIZATION_FILENAME)
        with open(temp_path, "w", encoding="utf-8") as stream:
            json.dump(old_data, stream, ensure_ascii=False, indent=2)

        loc = core_v19.LocalizationManager()
        error = loc.load(temp_path)
        self.assertIsNone(
            error, "Неожиданная ошибка загрузки устаревшего localization.json")

        # Файл на диске актуализирован: дописаны все недостающие
        # встроенные ключи блоков ru/en (включая menu.hotkey/hotkey.title).
        with open(temp_path, "r", encoding="utf-8") as stream:
            saved = json.load(stream)
        for code in ("ru", "en"):
            saved_strings = saved[code]["strings"]
            self.assertIn(
                "menu.hotkey", saved_strings,
                "Ключ menu.hotkey не добавлен в блок {}".format(code))
            self.assertIn(
                "hotkey.title", saved_strings,
                "Ключ hotkey.title не добавлен в блок {}".format(code))
            for key in core_v19.BUILTIN_LOCALIZATIONS[code]["strings"]:
                self.assertIn(
                    key, saved_strings,
                    "Ключ {} всё ещё отсутствует в блоке {}".format(key, code))

        # Пользовательское значение существующего ключа не перезаписано.
        self.assertEqual(
            saved["ru"]["strings"]["menu.settings"], "Мои настройки",
            "Пользовательский перевод menu.settings перезаписан")
        self.assertEqual(
            saved["en"]["strings"]["menu.settings"], "My Settings",
            "Пользовательский перевод menu.settings (en) перезаписан")

        # Пользовательский язык «de» сохранён полностью, без изменений.
        self.assertEqual(saved["de"]["name"], "Deutsch")
        self.assertEqual(
            saved["de"]["strings"],
            old_data["de"]["strings"],
            "Пользовательский язык «de» был изменён автоактуализацией")

        # В файл добавлена служебная памятка «_help».
        self.assertIn("_help", saved)

        # В памяти менеджеру доступны и дописанные ключи, и значение
        # пользователя (перезаписи в памяти не произошло).
        self.assertIn("menu.hotkey", loc.languages["ru"])
        self.assertEqual(loc.languages["ru"]["menu.settings"], "Мои настройки")
        self.assertIn("de", loc.languages)


class _AuditTestResult(unittest.TextTestResult):
    """TextTestResult со сбором статусов PASS/FAIL по каждому тесту
    (и каждому подтесту subTest) для отчёта Test_Results/audit_report.md."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.test_statuses = {}  # id теста -> список статусов
        self._current = None

    def startTest(self, test):
        super().startTest(test)
        self._current = test.id()
        self.test_statuses.setdefault(self._current, [])

    def addSuccess(self, test):
        super().addSuccess(test)
        if self._current:
            self.test_statuses[self._current].append("PASS")

    def addFailure(self, test, err):
        super().addFailure(test, err)
        if self._current:
            self.test_statuses[self._current].append("FAIL")

    def addError(self, test, err):
        super().addError(test, err)
        if self._current:
            self.test_statuses[self._current].append("ERROR")

    def addSkip(self, test, reason):
        super().addSkip(test, reason)
        if self._current:
            self.test_statuses[self._current].append("SKIP")

    def addSubTest(self, test, subtest, outcome):
        super().addSubTest(test, subtest, outcome)
        if self._current:
            passed = outcome is None
            self.test_statuses[self._current].append(
                "Подтест [{}]: {}".format(subtest, "PASS" if passed else "FAIL"))

    def stopTest(self, test):
        # Тест без единого исхода (не должно случаться) — считаем FAIL.
        if self._current and not self.test_statuses.get(self._current):
            self.test_statuses[self._current].append("FAIL")
        super().stopTest(test)


def _write_audit_report(result):
    """Сохраняет Markdown-отчёт UI-аудита в Test_Results/audit_report.md."""
    os.makedirs(REPORT_DIR, exist_ok=True)
    now = datetime.datetime.now().strftime("%d.%m.%Y %H:%M:%S")
    statuses = getattr(result, "test_statuses", {})
    failed = len(result.failures) + len(result.errors)
    passed = result.testsRun - failed

    lines = [
        "# Отчёт автоматического UI-аудита LauncherPPK",
        "",
        "- Дата прогона: {}".format(now),
        "- Версия приложения: {}".format(core_v19.APP_VERSION),
        "- Всего тестов: {}".format(result.testsRun),
        "- Успешно: {}".format(passed),
        "- Провалено/ошибок: {}".format(failed),
        "",
        "| № | Тест | Статус |",
        "|---|------|--------|",
    ]
    for index, (test_id, entries) in enumerate(statuses.items(), 1):
        overall = "PASS"
        details = []
        for entry in entries:
            # Подтесты/pass-исходы игнорируются, всё остальное — провал.
            if entry == "PASS" or entry.endswith(": PASS"):
                continue
            overall = "FAIL"
            details.append(entry)
        detail_text = "; ".join(details) if details else "PASS"
        lines.append("| {} | {} | {} ({}) |".format(index, test_id, overall, detail_text))
    lines.append("")

    # Раздел «Производительность»: метрики, собранные тестами.
    grid_metrics = AUDIT_METRICS.get("grid_switch_2x2_5x5")
    if grid_metrics is not None:
        lines.append("## Производительность")
        lines.append("")
        lines.append(
            "| Метрика | Замеры, мс | Среднее, мс | Норматив | Статус |")
        lines.append("|---------|-----------|-------------|----------|--------|")
        times = ", ".join(
            "{:.1f}".format(value) for value in grid_metrics["times_ms"])
        status = (
            "PASS" if grid_metrics["avg_ms"] <= grid_metrics["limit_ms"]
            else "FAIL")
        lines.append(
            "| Переключение сетки 2x2 -> 5x5 | {} | {:.1f} | <= {:.1f} | {} |".format(
                times, grid_metrics["avg_ms"],
                grid_metrics["limit_ms"], status))
        lines.append("")

    with open(REPORT_PATH, "w", encoding="utf-8") as stream:
        stream.write("\n".join(lines))


def _run_audit():
    """Прогоняет аудит и пишет отчёт; возвращает код выхода."""
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(TestUIAudit)
    runner = unittest.TextTestRunner(verbosity=2, resultclass=_AuditTestResult)
    result = runner.run(suite)
    _write_audit_report(result)
    print("\nОтчёт сохранён: {}".format(REPORT_PATH))
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    sys.exit(_run_audit())