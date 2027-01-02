# Отчёт автоматического UI-аудита LauncherPPK

- Дата прогона: 02.01.2027 11:47:53
- Версия приложения: 1.0.0-beta.7
- Всего тестов: 8
- Успешно: 8
- Провалено/ошибок: 0

| № | Тест | Статус |
|---|------|--------|
| 1 | __main__.TestUIAudit.test_assign_dialog_url_adaptive_fields | PASS (PASS) |
| 2 | __main__.TestUIAudit.test_cancel_button_always_rightmost | PASS (PASS) |
| 3 | __main__.TestUIAudit.test_esc_behavior_menus_and_dialogs | PASS (PASS) |
| 4 | __main__.TestUIAudit.test_grid_switch_speed_2x2_5x5 | PASS (PASS) |
| 5 | __main__.TestUIAudit.test_localization_all_views | PASS (PASS) |
| 6 | __main__.TestUIAudit.test_localization_auto_sync_new_keys | PASS (PASS) |
| 7 | __main__.TestUIAudit.test_native_menu_behavior | PASS (PASS) |
| 8 | __main__.TestUIAudit.test_themes_switching_all_views | PASS (PASS) |

## Производительность

| Метрика | Замеры, мс | Среднее, мс | Норматив | Статус |
|---------|-----------|-------------|----------|--------|
| Переключение сетки 2x2 -> 5x5 | 134.9, 69.5, 70.0 | 91.5 | <= 150.0 | PASS |
