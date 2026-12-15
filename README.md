# Запуск приложения

## 1. Клонирование репозитория

```bash
git clone https://github.com/stu1ter/Gas-Pipeline.git
cd Gas-Pipeline
```

### 2. Создание виртуального окружения

**Windows (PowerShell / CMD):**
```bash
python -m venv venv
venv\Scripts\activate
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

## Подготовка данных

Для корректного запуска в папке data должен находиться файл ВсеДанныеАномалий.csv
