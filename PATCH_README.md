# Патч CatBoost: точность, удобный просмотр и очистка

Это overlay-пакет: распаковать его поверх корня существующего Gas-Pipeline. Он содержит только изменённые исходники и три обязательных файла CatBoost. Не заменяйте весь проект архивом.

## Что изменено

- В основной зоне графиков CatBoost теперь открывается по разделам и отдельным вкладкам: один большой график на вкладку.
- У каждого графика есть панель Matplotlib для zoom, pan, возврата к исходному виду и сохранения PNG.
- Добавлена вкладка «Точность модели»: OOF факт 2025 против прогноза CatBoost и базового варианта, линия идеального совпадения, график остатков и метрики MAE/RMSE/R².
- В коде CatBoost-валидатор Алексея больше не требует `predictions_2028_alexey_reference.csv`. Если файл есть, выполняется дополнительная сверка; если нет — приложение всё равно работает.
- `outputs/catboost/` и статические картинки больше не нужны в Git: таблицы и графики строятся при запуске и сохраняются локально.

## Применение в отдельной ветке

Из корня локального репозитория:

```powershell
git switch feature/catboost-dashboard-v2
git pull origin feature/catboost-dashboard-v2
git switch -c feature/catboost-accuracy-cleanup
```

Распакуйте содержимое архива в корень репозитория с заменой файлов.

Затем исключите из индекса старые генерируемые и необязательные артефакты. `--cached` оставляет их физически на диске:

```powershell
git rm -r --cached --ignore-unmatch outputs/catboost
git rm --cached --ignore-unmatch scripts/export_catboost_figures.py
git rm --cached --ignore-unmatch data/catboost/predictions_2028_alexey_reference.csv
git rm --cached --ignore-unmatch data/НаборАномалий.csv
```

Добавьте только необходимые файлы:

```powershell
git add .gitignore README_CATBOOST.md requirements.txt src/dashboard.py src/models/catboost_volume.py src/ui/catboost_figures.py data/catboost/models/catboost_volume_2025.cbm data/catboost/pipe_corrosion_volumes_growth_v3.csv data/catboost/predictions_kfold.csv
git status --short
git diff --cached --check
```

Убедитесь, что `data/НаборАномалий.csv` не попал в staged changes. Этот основной файл ВТД остаётся локальным; приложение читает его из `data/`, поэтому не удаляйте локальную копию.

## Проверка и отправка

```powershell
python -m compileall -q src
python src/main.py
```

В приложении выберите в комбобоксе CatBoost, затем откройте раздел «Точность модели». Проверьте вложенные вкладки графиков, масштабирование и таблицу. После проверки:

```powershell
git commit -m "Improve CatBoost accuracy charts and clean artifacts"
git push -u origin feature/catboost-accuracy-cleanup
```

Создайте Pull Request в `main`; не объединяйте его, пока не проверили изменения.

## Примечание по точности

График точности построен по OOF-предсказаниям на 2 048 трубах для целевого объёма 2025 года. Он не подтверждает точность сценарного прогноза на 2028 год. По исходным метрикам CatBoost: MAE 41,08 см³, RMSE 183,78 см³, R² 0,6944; базовый вариант «2022 = 2025»: MAE 22,29 см³, RMSE 79,17 см³, R² 0,9433. На этой OOF-выборке базовый вариант точнее по MAE и RMSE; это явно отражается на графике и в README.
