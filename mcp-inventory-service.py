import csv
import uuid
from pathlib import Path
from typing import Optional
from mcp.server.fastmcp import FastMCP

mcp = FastMCP('Inventory Service', host='0.0.0.0', port=8000)
FILE = Path(__file__).with_name('homeware_shop_inventory_dataset.csv')
FIELDNAMES = ['id', 'category', 'product_name',
              'price_lkr', 'quantity_available']


def _ensure():
    if not FILE.exists():
        FILE.write_text(
            'id,category,product_name,price_lkr,quantity_available\n', encoding='utf-8')


def _read_rows():
    _ensure()
    with FILE.open('r', newline='', encoding='utf-8') as csv_file:
        return list(csv.DictReader(csv_file))


def _write_rows(rows):
    with FILE.open('w', newline='', encoding='utf-8') as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=FIELDNAMES)
        writer.writeheader()
        writer.writerows(rows)


def _to_int(value, field_name):
    try:
        return int(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f'{field_name} must be an integer') from exc


def _format_row(row):
    return {
        'id': row['id'],
        'category': row['category'],
        'product_name': row['product_name'],
        'price_lkr': _to_int(row['price_lkr'], 'price_lkr'),
        'quantity_available': _to_int(row['quantity_available'], 'quantity_available'),
    }


@mcp.tool()
def read_row(row_id: str) -> dict:
    """Read one inventory row by id."""
    rows = _read_rows()
    for row in rows:
        if row['id'] == row_id:
            return {'found': True, 'row': _format_row(row)}
    return {'found': False, 'message': f'No row found for id {row_id}'}


@mcp.tool()
def add_row(category: str, product_name: str, price_lkr: int,
            quantity_available: int) -> dict:
    """Add one inventory row and return the created row."""
    rows = _read_rows()
    row_id = uuid.uuid4().hex[:6]
    existing_ids = {row['id'] for row in rows}

    while row_id in existing_ids:
        row_id = uuid.uuid4().hex[:6]

    row = {
        'id': row_id,
        'category': category,
        'product_name': product_name,
        'price_lkr': str(_to_int(price_lkr, 'price_lkr')),
        'quantity_available': str(_to_int(quantity_available, 'quantity_available')),
    }
    rows.append(row)
    _write_rows(rows)
    return {'created': True, 'row': _format_row(row)}


@mcp.tool()
def update_row(row_id: str, category: Optional[str] = None,
               product_name: Optional[str] = None,
               price_lkr: Optional[int] = None,
               quantity_available: Optional[int] = None) -> dict:
    """Update one inventory row by id. Omitted fields are left unchanged."""
    rows = _read_rows()
    for row in rows:
        if row['id'] != row_id:
            continue

        if category is not None:
            row['category'] = category
        if product_name is not None:
            row['product_name'] = product_name
        if price_lkr is not None:
            row['price_lkr'] = str(_to_int(price_lkr, 'price_lkr'))
        if quantity_available is not None:
            row['quantity_available'] = str(
                _to_int(quantity_available, 'quantity_available'))

        _write_rows(rows)
        return {'updated': True, 'row': _format_row(row)}

    return {'updated': False, 'message': f'No row found for id {row_id}'}


@mcp.tool()
def delete_row(row_id: str) -> dict:
    """Delete one inventory row by id."""
    rows = _read_rows()
    remaining_rows = [row for row in rows if row['id'] != row_id]

    if len(remaining_rows) == len(rows):
        return {'deleted': False, 'message': f'No row found for id {row_id}'}

    _write_rows(remaining_rows)
    return {'deleted': True, 'id': row_id}


if __name__ == '__main__':
    mcp.run(transport='streamable-http')
