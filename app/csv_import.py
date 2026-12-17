import csv
from io import StringIO

from pydantic import ValidationError

from app.schemas import WordCreate


MAX_CSV_SIZE = 1024 * 1024
MAX_CSV_ROWS = 1000
REQUIRED_COLUMNS = {"original", "translation"}
ALLOWED_COLUMNS = REQUIRED_COLUMNS | {"example"}


class CSVImportError(ValueError):
    pass


def parse_words_csv(content: bytes) -> list[WordCreate]:
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise CSVImportError("Файл должен иметь кодировку UTF-8") from error

    if "\x00" in text:
        raise CSVImportError("Файл содержит недопустимые символы")

    stream = StringIO(text, newline="")
    first_line = stream.readline()
    stream.seek(0)
    delimiter = ";" if ";" in first_line and "," not in first_line else ","
    reader = csv.reader(stream, delimiter=delimiter, strict=True)
    words = []

    try:
        headers = next(reader, None)
        if headers is None:
            raise CSVImportError("Файл пуст")

        headers = [header.strip() for header in headers]
        columns = set(headers)
        if not REQUIRED_COLUMNS <= columns <= ALLOWED_COLUMNS or len(headers) != len(columns):
            raise CSVImportError(
                "Ожидаются столбцы original, translation и необязательный example"
            )

        for row in reader:
            if not row or (len(row) == 1 and not row[0].strip()):
                continue
            if len(words) >= MAX_CSV_ROWS:
                raise CSVImportError(f"Максимальное количество слов — {MAX_CSV_ROWS}")
            if len(row) != len(headers):
                raise CSVImportError(f"Строка {reader.line_num}: неверное количество столбцов")

            data = dict(zip(headers, row))
            data["example"] = data.get("example", "").strip() or None
            try:
                words.append(WordCreate.model_validate(data))
            except ValidationError as error:
                field = error.errors()[0]["loc"][0]
                raise CSVImportError(f"Строка {reader.line_num}: некорректное поле {field}") from error
    except csv.Error as error:
        raise CSVImportError(f"Ошибка формата CSV около строки {reader.line_num}") from error

    if not words:
        raise CSVImportError("В файле нет слов для импорта")
    return words
