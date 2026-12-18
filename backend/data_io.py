""" Local device CSV/Excel Import with explicit column mapping and unit conversion . """
import base64
import csv
import io
import math
from pathlib import Path
from .default_model import INPUT_FIELDS
from .engine import ModelError, validate_forcing


def preview_file(filename, encoded, fields=None):
    if not isinstance(encoded, str) or len(encoded) > 8_000_000:
        raise ModelError(' Import file size must be less than 5 MB')
    try:
        raw = base64.b64decode(encoded, validate=True)
    except (ValueError, TypeError) as exc:
        raise ModelError(' Invalid file encoding ') from exc
    if len(raw) > 5_000_000:
        raise ModelError(' Import file size must be less than 5 MB')
    suffix = Path(filename).suffix.lower()
    sheet_name = None
    if suffix == '.xlsx':
        from openpyxl import load_workbook
        try:
            book = load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
            sheet = book['驱动数据（导入）'] if '驱动数据（导入）' in book.sheetnames else book['Driver data (import)'] if 'Driver data (import)' in book.sheetnames else book.active
            if sheet.max_row and sheet.max_row > 3662 or sheet.max_column and sheet.max_column > 100:
                raise ModelError('Excel Maximum 3660 Row data , 100 Column ')
            sheet_name = sheet.title
            values = []
            for i, row in enumerate(sheet.iter_rows(values_only=True)):
                if i > 3660:
                    raise ModelError('Excel Data exceeds 3660 Row ')
                values.append(list(row))
            book.close()
        except ModelError:
            raise
        except Exception as exc:
            raise ModelError(' Cannot read xlsx,  Please check the workbook format ') from exc
    elif suffix in ('.csv', '.txt'):
        text = None
        for encoding in ('utf-8-sig', 'gb18030'):
            try:
                text = raw.decode(encoding)
                break
            except UnicodeDecodeError:
                pass
        if text is None:
            raise ModelError(' Text must be UTF-8 or GB18030 Encoding ')
        try:
            dialect = csv.Sniffer().sniff(text[:8192], delimiters=',;\t')
        except csv.Error:
            dialect = csv.excel
        values = list(csv.reader(io.StringIO(text), dialect))
    else:
        raise ModelError(' Supported. .csv, .txt and .xlsx;  Legacy version .xls Please save as .xlsx')
    values = [r for r in values if any(v not in (None, '') for v in r)]
    if len(values) < 2 or len(values) > 3661:
        raise ModelError(' File requires header and 1 ~ 3660 Row data ')
    columns = [str(v).strip() if v is not None else '' for v in values[0]]
    if not all(columns) or len(set(columns)) != len(columns) or len(columns) > 100:
        raise ModelError(' Header cannot be empty or duplicated; maximum 100 Column ')
    records = []
    for i, row in enumerate(values[1:]):
        if len(row) != len(columns):
            raise ModelError(f' No. {i+2} Number of rows inconsistent with header count ')
        record = {}
        for key, value in zip(columns, row):
            if value in ('', None):
                record[key] = None
            else:
                try:
                    number = float(value)
                    record[key] = number if math.isfinite(number) else None
                except (ValueError, TypeError):
                    record[key] = str(value)[:200]
        records.append(record)
    suggested = {}
    synonyms = {'day': [' Day index ',' days '], 'q_l_d':[' Flow Rate ',' Wastewater volume '], 'tn_mg_l':['TN',' Total nitrogen '],
                'cod_mg_l':['COD'], 'temperature_c':[' Temperature ',' Air Temperature '], 'rain_mm':[' Rainfall ',' Precipitation '],
                'pet_mm':[' Potential evapotranspiration ','PET'], 'solar_mj_m2_d':[' Radiation ',' Solar radiation '], 'extra_water_l_d':[' Irrigation replenishment ',' No nitrogen replenishment ']}
    for f in fields or INPUT_FIELDS:
        matches = [c for c in columns if c.lower() == f['key'].lower() or c == f['label'] or c in (f"{f['label']} [{f['unit']}]", f"{f['key']} [{f['unit']}]") or c in synonyms.get(f['key'], [])]
        suggested[f['key']] = dict(column=matches[0] if matches else '', scale=1., offset=0.)
    return dict(filename=Path(filename).name, sheet_name=sheet_name, columns=columns, records=records, suggested=suggested,
                rows=len(records), preview=records[:8])


def map_records(records, mapping, start=1, fields=None):
    result, defaults = [], set()
    for index, row in enumerate(records):
        record = {}
        for field in fields or INPUT_FIELDS:
            key = field['key']
            item = mapping.get(key, {})
            column = item.get('column')
            if field.get('derived'):
                record[key]=0. # derived by validate_forcing from explicit streams
                continue
            if column:
                value = row.get(column)
                if type(value) not in (int, float) or not math.isfinite(value):
                    raise ModelError(f' No. {index+1} Row , {column} Not a valid number; missing records are not auto-filled ')
                scale, offset = item.get('scale', 1.), item.get('offset', 0.)
                if type(scale) not in (int,float) or type(offset) not in (int,float) or not math.isfinite(scale+offset):
                    raise ModelError(' Conversion factors and offsets must be finite numbers. ')
                record[key] = value*scale+offset
            elif key == 'day':
                record[key] = start+index
                defaults.add(key+' ( Auto-sequential numbering ) ')
            elif key in ('q_l_d', 'tn_mg_l'):
                raise ModelError(' Must map raw wastewater flow rate and total nitrogen concentration ')
            else:
                record[key] = field['default']
                defaults.add(key+f'={field["default"]} {field["unit"]}')
        result.append(record)
    return validate_forcing(result, start, fields), sorted(defaults)


def csv_bytes(rows):
    handle = io.StringIO(newline='')
    keys = list(rows[0]) if rows else [f['key'] for f in INPUT_FIELDS]
    writer = csv.DictWriter(handle, fieldnames=keys)
    writer.writeheader()
    writer.writerows(rows)
    return handle.getvalue().encode('utf-8-sig')
