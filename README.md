# Запуск приложения

## 1. Клонирование репозитория

```bash
git clone https://github.com/stu1ter/Gas-Pipeline.git
cd Gas-Pipeline
```

### 2. Создание виртуального окружения

**Windows (PowerShell / CMD):**
```bash
py -3.14 -m venv .venv
.\.venv\Scripts\Activate.ps1
```

**GNU/Linux / macOS:**
```bash
python3 -m venv venv
source venv/bin/activate
```

### 3. Установка зависимостей

```bash
pip install -r requirements.txt
```

### 3. Запуск приложения

```bash
python src/main.py
```

## Подготовка данных

Для корректного запуска в папке data должен находиться файл ВсеДанныеАномалий.csv
