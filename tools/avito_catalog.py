"""Rebuild the two-category Avito workbook from the working XML and native column headers."""
import argparse
from datetime import date
from pathlib import Path
from xml.etree import ElementTree as ET
from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[1]
FEED = ROOT / "feeds/avito.xml"
BOOK = ROOT / "feeds/avito.xlsx"
ROOMS = "Бар/кафе|Детская|Кабинет|Кухня|Гостиная|Балкон|Сад"

SERIES_DECLARATION = 'ЕАЭС N RU Д-RU.РА10.В.85446/26'

COLUMNS = {
    "Id": "Уникальный идентификатор объявления", "Title": "Название объявления",
    "Description": "Описание объявления", "Images": "Ссылки на фото",
    "Category": "Категория", "Address": "Адрес", "Price": "Цена",
    "AdStatus": "Услуга продвижения", "GoodsType": "Вид товара",
    "AdType": "Вид продажи", "Condition": "Состояние", "Availability": "Доступность",
    "Color": "Основной цвет", "ColorName": "Цвет от производителя",
    "CountryExpedition": "Страна происхождения товара", "TableType": "Тип стола",
    "FurnitureShape": "Форма", "FoldingMechanism": "Раскладной механизм",
    "TabletopMaterial": "Материал столешницы", "BaseMaterial": "Материал основания",
    "Width": "Ширина", "Height": "Высота", "Length": "Длина", "Depth": "Глубина",
    "Material": "Материал", "WholesaleType": "Оптовые продажи",
    "ShelfType": "Тип полки", "Positioning": "Тип размещения",
    "TNVED": "ТН ВЭД", "OKPD2": "ОКПД 2", "Declaration": "Декларация",
    "WeightForDelivery": "Вес (Для Доставки)", "LengthForDelivery": "Длина (Для Доставки)",
    "WidthForDelivery": "Ширина (Для Доставки)", "HeightForDelivery": "Высота (Для Доставки)",
}

def check_support(ad):
    if ad.findtext("BaseMaterial") not in {"Металл", "Дерево"}:
        raise ValueError(f"Verify declaration coverage for base material of {ad.findtext('Id')}")


def enrich_table(ad, registration):
    check_support(ad)
    if ad.findtext("TabletopMaterial") != "Дерево":
        raise ValueError(f"Check the table material for {ad.findtext('Id')}")
    purpose = ad.findtext("TableType")
    okpd = {"Журнальный": "31.09.12.132", "Обеденный": "31.09.12.131", "Кухонный": "31.09.12.131"}[purpose]
    for key, value in {"TNVED": "9403601009", "OKPD2": okpd, "Declaration": registration}.items():
        existing = ad.find(key)
        if existing is None:
            ET.SubElement(ad, key).text = value
        elif existing.text != value:
            raise ValueError(f"Conflicting {key} for {ad.findtext('Id')}")

def build(covered_table_ids):
    root = ET.parse(FEED).getroot()
    if covered_table_ids:
        if date.today() > date(2031, 11, 19):
            raise ValueError("Check the current series declaration")
        tables = {ad.findtext("Id"): ad for ad in root.findall("Ad") if ad.findtext("GoodsSubType") == "Столы"}
        registration = SERIES_DECLARATION
        for sku in covered_table_ids:
            enrich_table(tables[sku], registration)
        ET.indent(root, space="  ")
    workbook = load_workbook(BOOK)
    table, shelf = workbook["Столы"], workbook["Полки"]
    for sheet in (table, shelf):
        sheet.delete_rows(5, max(0, sheet.max_row - 4))
    ids = set()
    for ad in root.findall("Ad"):
        sku = ad.findtext("Id")
        if not sku or sku in ids:
            raise ValueError(f"Missing or duplicate Id: {sku}")
        ids.add(sku)
        category = ad.findtext("GoodsSubType")
        if category == "Столы" and ad.findtext("Declaration") == SERIES_DECLARATION:
            check_support(ad)
        sheet = {"Столы": table, "Полки": shelf}[category]
        headers = {c.value: c.column for c in sheet[2] if c.value}
        row = sheet.max_row + 1
        for field in ad:
            if field.tag == "GoodsSubType":
                heading = "Тип товара" if sheet == table else "Подвид товара"
            else:
                heading = COLUMNS[field.tag]
            if field.tag == "Images":
                value = "|".join(img.attrib["url"] for img in field.findall("Image"))
            elif len(field):
                value = "|".join(opt.text for opt in field.findall("Option"))
            else:
                value = field.text
            sheet.cell(row, headers[heading], value)
        if sheet == table:
            sheet.cell(row, headers["Для чего подойдёт"], ROOMS)
    workbook.save(BOOK)
    if covered_table_ids:
        ET.ElementTree(root).write(FEED, encoding="utf-8", xml_declaration=True)

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--covered-table", action="append", default=[], help="New wooden table SKU verified to fall within the WOODERA series declaration")
    build(parser.parse_args().covered_table)
