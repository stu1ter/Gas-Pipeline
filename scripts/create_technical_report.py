from pathlib import Path
import sys
import pandas as pd
from docx import Document
from docx.shared import Cm, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "Технический_отчет_CatBoost.docx"
FIG = ROOT / "outputs" / "catboost" / "figures"

NAVY = "17365D"
BLUE = "4A90D9"
LIGHT = "DCE6F1"
PALE = "EEF3F8"
TEXT = "202A35"
MUTED = "657384"


def set_cell(cell, value, *, bold=False, color=TEXT, fill=None, size=8.5, align=None):
    cell.text = ""
    p = cell.paragraphs[0]
    p.paragraph_format.space_after = Pt(0)
    p.paragraph_format.space_before = Pt(0)
    if align is not None:
        p.alignment = align
    r = p.add_run(str(value))
    r.bold = bold
    r.font.name = "Arial"
    r._element.rPr.rFonts.set(qn("w:eastAsia"), "Arial")
    r.font.size = Pt(size)
    r.font.color.rgb = RGBColor.from_string(color)
    cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
    if fill:
        tc_pr = cell._tc.get_or_add_tcPr()
        shd = OxmlElement("w:shd")
        shd.set(qn("w:fill"), fill)
        tc_pr.append(shd)


def add_table(doc, headers, rows, widths=None, font=8.2):
    table = doc.add_table(rows=1, cols=len(headers))
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, header in enumerate(headers):
        set_cell(table.rows[0].cells[i], header, bold=True, color="FFFFFF", fill=NAVY,
                 size=font, align=WD_ALIGN_PARAGRAPH.CENTER)
    for row in rows:
        cells = table.add_row().cells
        for i, value in enumerate(row):
            fill = PALE if len(table.rows) % 2 == 0 else None
            set_cell(cells[i], value, fill=fill, size=font)
    if widths:
        for row in table.rows:
            for i, width in enumerate(widths):
                row.cells[i].width = Cm(width)
    header_tr = table.rows[0]._tr.get_or_add_trPr()
    repeat = OxmlElement("w:tblHeader")
    repeat.set(qn("w:val"), "true")
    header_tr.append(repeat)
    return table


def caption(doc, text):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(1)
    p.paragraph_format.space_after = Pt(5)
    r = p.add_run(text)
    r.italic = True
    r.font.name = "Arial"
    r.font.size = Pt(8)
    r.font.color.rgb = RGBColor.from_string(MUTED)


def add_figure(doc, filename, caption_text, width=15.8):
    path = FIG / filename
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(2)
    p.paragraph_format.space_after = Pt(0)
    p.add_run().add_picture(str(path), width=Cm(width))
    caption(doc, caption_text)


def bullet(doc, text):
    p = doc.add_paragraph(style="List Bullet")
    p.paragraph_format.space_after = Pt(3)
    p.add_run(text)
    return p


doc = Document()
section = doc.sections[0]
section.top_margin = Cm(1.55)
section.bottom_margin = Cm(1.55)
section.left_margin = Cm(1.75)
section.right_margin = Cm(1.75)

styles = doc.styles
styles["Normal"].font.name = "Arial"
styles["Normal"]._element.rPr.rFonts.set(qn("w:eastAsia"), "Arial")
styles["Normal"].font.size = Pt(9.4)
styles["Normal"].font.color.rgb = RGBColor.from_string(TEXT)
styles["Normal"].paragraph_format.space_after = Pt(4)
styles["Normal"].paragraph_format.line_spacing = 1.03
for name, size in [("Title", 19), ("Heading 1", 13), ("Heading 2", 10.5)]:
    st = styles[name]
    st.font.name = "Arial"
    st._element.rPr.rFonts.set(qn("w:eastAsia"), "Arial")
    st.font.size = Pt(size)
    st.font.bold = True
    st.font.color.rgb = RGBColor.from_string(NAVY)
    st.paragraph_format.space_before = Pt(7)
    st.paragraph_format.space_after = Pt(3)

# Page 1: summary and source data
p = doc.add_paragraph(style="Title")
p.alignment = WD_ALIGN_PARAGRAPH.LEFT
p.add_run("Технический отчёт\nПрогноз суммарного объёма коррозионных потерь")
p = doc.add_paragraph()
r = p.add_run("Участок 572–714 км · CatBoostRegressor · данные ВТД 2022 и 2025 годов")
r.italic = True
r.font.color.rgb = RGBColor.from_string(MUTED)

# Short result strip
summary = doc.add_table(rows=1, cols=4)
summary.alignment = WD_TABLE_ALIGNMENT.CENTER
for i, (head, val) in enumerate([
    ("Труб в выборке", "2 048"),
    ("OOF R² CatBoost", "0,6944"),
    ("MAE CatBoost", "4,11·10⁻⁵ м³"),
    ("Прогноз 2028 / 2025", "+22,53%"),
]):
    set_cell(summary.rows[0].cells[i], f"{head}\n{val}", bold=True, color=NAVY,
             fill=LIGHT, size=9, align=WD_ALIGN_PARAGRAPH.CENTER)


doc.add_heading("1. Постановка задачи", level=1)
doc.add_paragraph(
    "Первоначально рассматривалось сопоставление каждой CORR-аномалии между прогонами ВТД 2022 и 2025 годов. "
    "Такой матчинг чувствителен к погрешностям координат, размеров и порогов обнаружения. В работе Алексея принят "
    "агрегированный вариант: объёмы всех CORR-аномалий суммируются на уровне трубы, после чего модель прогнозирует "
    "суммарный объём 2025 года по характеристикам 2022 года."
)

doc.add_heading("2. Исходные данные и отбор труб", level=1)
add_table(doc,
    ["Показатель", "Количество"],
    [
        ["CORR-аномалий во входном файле", "16 227"],
        ["Уникальных номеров труб", "2 923"],
        ["Труб с аномалиями в 2022 году", "2 435"],
        ["Труб с аномалиями в 2025 году", "2 854"],
        ["Труб, присутствующих в обоих обследованиях", "2 366"],
        ["Труб после фильтра relative_growth ≥ 1", "2 048"],
    ], widths=[10, 5]
)
doc.add_paragraph(
    "Для обучения оставлены трубы, у которых суммарный объём коррозии в 2025 году не меньше, чем в 2022 году: "
    "relative_growth = V2025 / V2022 ≥ 1. Из 2 366 труб, присутствующих в обоих обследованиях, фильтр исключил 318. "
    "Таким образом, модель и метрики относятся к подгруппе труб с неуменьшившимся суммарным объёмом, а не ко всему участку. "
    "Фильтр использует значение 2025 года, поэтому это ограничение выборки важно учитывать при интерпретации качества."
)

# Page 2: volume formula and features

doc.add_page_break()
doc.add_heading("3. Расчёт объёма коррозионной аномалии", level=1)
doc.add_paragraph(
    "Объём металлических потерь одной аномалии приближённо оценивается как объём прямоугольного параллелепипеда. "
    "Длина, ширина и толщина стенки переводятся в метры; глубина берётся как доля толщины стенки."
)
p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
r = p.add_run("Vаном = (Lмм / 1000) × (Wмм / 1000) × ((Tмм / 1000) × (D% / 100))")
r.bold = True
r.font.size = Pt(10.5)
doc.add_paragraph("Объёмы всех CORR-аномалий одной трубы суммируются отдельно для каждого года:")
p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
r = p.add_run("Vтрубы,год = Σ Vаномалии")
r.bold = True
r.font.size = Pt(10.5)
doc.add_paragraph("Целевая переменная модели — суммарный объём V2025, м³.")

doc.add_heading("4. Признаки модели", level=1)
features = [
    ("volume_2022", "Суммарный объём коррозии 2022"),
    ("n_anom_2022", "Количество аномалий 2022"),
    ("max_depth_2022", "Максимальная глубина аномалии"),
    ("mean_depth_2022", "Средняя глубина аномалий"),
    ("total_area_2022", "Суммарная площадь аномалий"),
    ("mean_area_per_anom_2022", "Средняя площадь одной аномалии"),
    ("wall_thickness_mm", "Толщина стенки трубы"),
    ("diameter_mm", "Диаметр трубы"),
    ("distance_m", "Положение трубы вдоль трассы"),
    ("std_depth_2022", "Стандартное отклонение глубины"),
    ("mean_volume_per_anom", "Средний объём одной аномалии"),
]
add_table(doc, ["Признак модели", "Содержание"], features, widths=[7.3, 8.0], font=7.8)
p = doc.add_paragraph()
p.add_run("Уточнение по диаметру. ").bold = True
p.add_run(
    "В тексте первоначального отчёта указывалось, что диаметр исключён как константа. В сохранённой модели и скрипте обучения "
    "diameter_mm присутствует среди 11 признаков. На выбранной выборке все трубы имеют диаметр 1020 мм; важность признака "
    "в сохранённой модели — 0,00%."
)

doc.add_heading("5. Параметры CatBoost", level=1)
add_table(doc, ["Параметр", "Значение"], [
    ["Модель", "CatBoostRegressor"],
    ["Итерации", "1 000"],
    ["Глубина деревьев", "5"],
    ["Learning rate", "0,04"],
    ["L2 leaf regularization", "3"],
    ["Функция потерь", "RMSE"],
    ["Random seed", "42"],
], widths=[7.3, 8.0])

# Page 3: validation and metrics

doc.add_page_break()
doc.add_heading("6. Схема валидации", level=1)
doc.add_paragraph(
    "Таблица сортируется по расстоянию вдоль трассы и делится на пять последовательных блоков примерно равного размера. "
    "На каждом шаге один блок служит тестовой выборкой, остальные четыре — обучающей. Поэтому каждая труба один раз оказывается "
    "в тесте. Это соответствует реализации ordered 5-fold из исходного скрипта Алексея. При этом обучение каждого фолда включает "
    "также блоки, расположенные дальше по трассе, поэтому такую проверку нельзя считать строгим прогнозом только вперёд по координате."
)
fold_rows = [
    ["1", "409", "607–40 595", "9,71·10⁻⁵", "0,897"],
    ["2", "409", "40 602–48 552", "7,91·10⁻⁵", "0,802"],
    ["3", "409", "48 569–95 353", "2,04·10⁻⁴", "0,739"],
    ["4", "409", "95 425–127 469", "3,15·10⁻⁴", "0,559"],
    ["5", "412", "127 560–140 733", "1,11·10⁻⁴", "0,721"],
]
add_table(doc, ["Блок", "Труб", "Расстояние, м", "RMSE CatBoost, м³", "R² CatBoost"],
          fold_rows, widths=[1.3, 1.6, 4.5, 4.0, 3.2], font=7.8)

doc.add_heading("7. Результаты OOF-проверки", level=1)
metrics_rows = [
    ["MAE, м³", "4,1084·10⁻⁵", "2,2294·10⁻⁵"],
    ["RMSE, м³", "1,8378·10⁻⁴", "7,9173·10⁻⁵"],
    ["R²", "0,6944", "0,9433"],
]
add_table(doc, ["Метрика", "CatBoost", "Базовый прогноз V2025 = V2022"], metrics_rows,
          widths=[3.5, 4.0, 7.5])
doc.add_paragraph(
    "На приложенной проверочной выборке базовый прогноз оказался точнее CatBoost: MAE базового варианта ниже примерно на 45,7%, "
    "RMSE — примерно на 56,9%. Это означает, что сохранённая модель воспроизводит исходный результат Алексея, но пока не показывает "
    "преимущества над простым переносом объёма 2022 года. Это сравнение включено в приложение и интерфейс, чтобы качество модели было видно полностью."
)

# Page 4: feature importance and distribution

doc.add_page_break()
doc.add_heading("8. Распределение труб и важность признаков", level=1)
add_figure(doc, "01_pipe_distribution.png", "Рисунок 1 — Распределение 2 048 труб по расстоянию вдоль участка 572–714 км.", width=15.5)
add_figure(doc, "07_feature_importance.png", "Рисунок 2 — Важность признаков сохранённой модели CatBoost.", width=15.5)
doc.add_paragraph(
    "Наибольший вклад дают суммарный объём коррозии 2022 года (43,92%) и суммарная площадь аномалий (21,70%). "
    "Далее следуют средняя площадь аномалии (8,09%), положение вдоль трассы (7,10%) и количество аномалий (7,05%). "
    "Важность диаметра равна нулю; толщина стенки имеет небольшой вклад (0,74%)."
)

# Page 5: OOF charts

doc.add_page_break()
doc.add_heading("9. Сравнение факта и OOF-прогноза за 2025 год", level=1)
add_figure(doc, "04_pred_vs_actual_kfold.png", "Рисунок 3 — Фактический объём 2025 года и OOF-прогноз CatBoost на отложенных блоках.", width=15.3)
add_figure(doc, "05_pred_vs_actual_readable.png", "Рисунок 4 — Фактический объём и прогноз по трассе; нижняя панель показывает скользящее среднее по 20 трубам.", width=15.3)

# Page 6: 2028 forecast charts

doc.add_page_break()
doc.add_heading("10. Прогноз на 2028 год", level=1)
doc.add_paragraph(
    "Для прогноза признаки обследования 2025 года переименовываются в соответствии с названиями входных признаков модели 2022 года "
    "и подаются в сохранённую CatBoost-модель. Такой расчёт предполагает, что связь между характеристиками трубы на начало периода "
    "и суммарным объёмом через три года, выявленная на переходе 2022→2025, сохраняется на переходе 2025→2028."
)
add_table(doc, ["Показатель", "Значение"], [
    ["Труб в прогнозе", "2 048"],
    ["Суммарный объём 2025, м³", "0,23593"],
    ["Суммарный прогноз 2028, м³", "0,28907"],
    ["Изменение суммы", "+22,53%"],
    ["Отрицательных прогнозов", "26"],
], widths=[8.0, 7.5])
add_figure(doc, "02_forecast_2028.png", "Рисунок 5 — Профиль прогнозного объёма 2028 года; нижняя панель — скользящее среднее по 25 трубам.", width=15.4)
add_figure(doc, "03_compare_2025_vs_2028.png", "Рисунок 6 — Сопоставление объёма 2025 года и прогноза на 2028 год.", width=15.4)

# Page 7: final comparison and limits

doc.add_page_break()
doc.add_heading("11. Сравнение факта и прогноза вдоль трубопровода", level=1)
add_figure(doc, "06_pred_vs_actual_strips.png", "Рисунок 7 — Фактический и прогнозный объём на каждой трубе вдоль участка.", width=15.5)

doc.add_heading("12. Ограничения интерпретации", level=1)
for item in [
    "В модельную выборку включены только трубы с relative_growth ≥ 1; качество не проверялось на трубах с уменьшением суммарного объёма.",
    "Ordered 5-fold использует четыре оставшихся блока для обучения, включая блоки дальше по расстоянию. Для строгой проверки экстраполяции следует отдельно провести forward validation.",
    "Базовый прогноз V2025 = V2022 оказался точнее CatBoost по MAE и RMSE на приложенной OOF-выборке.",
    "Прогноз 2028 года не имеет фактической проверки: измерений ВТД за 2028 год в предоставленном архиве нет.",
    "В 26 трубах CatBoost выдал отрицательные объёмы. Эти значения сохранены без постобработки и не должны трактоваться как физические объёмы потерь.",
    "Модель прогнозирует суммарный объём по трубе и не учитывает состояние покрытия, катодную защиту, грунтовые условия и режим эксплуатации.",
]:
    bullet(doc, item)

p = doc.add_paragraph()
p.paragraph_format.space_before = Pt(6)
r = p.add_run("Проверка воспроизводимости. ")
r.bold = True
p.add_run(
    "Скрипт обучения повторно запускался на таблице v3 с параметрами сохранённой модели. Полученные OOF-метрики совпали "
    "с приложенным predictions_kfold.csv до численной погрешности. Повторный прогноз 2028 года по сохранённому .cbm совпал "
    "с исходным predictions_2028.csv Алексея для всех 2 048 труб (максимальное расхождение менее 1·10⁻¹⁶ м³)."
)

# Header/footer and metadata
for s in doc.sections:
    s.header_distance = Cm(0.7)
    s.footer_distance = Cm(0.7)
    hp = s.header.paragraphs[0]
    hp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    r = hp.add_run("Gas Pipeline · CatBoost")
    r.font.name = "Arial"; r.font.size = Pt(8); r.font.color.rgb = RGBColor.from_string(MUTED)
    fp = s.footer.paragraphs[0]
    fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = fp.add_run("Участок 572–714 км · прогноз суммарного объёма коррозии")
    r.font.name = "Arial"; r.font.size = Pt(8); r.font.color.rgb = RGBColor.from_string(MUTED)

doc.core_properties.title = "Технический отчёт CatBoost — суммарный объём коррозии"
doc.core_properties.subject = "Агрегация по трубам, CatBoost, ordered 5-fold, прогноз 2028"
doc.core_properties.author = "Gas Pipeline project"
doc.save(OUT)
print("Saved", OUT, OUT.stat().st_size)
