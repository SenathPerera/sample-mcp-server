import csv
import os
import re
import secrets
import uuid
from difflib import SequenceMatcher
from pathlib import Path
from typing import Literal, Optional

from mcp.server.auth.provider import AccessToken
from mcp.server.auth.settings import AuthSettings
from mcp.server.fastmcp import FastMCP
from pydantic import AnyHttpUrl

BEARER_TOKEN = os.getenv('MCP_BEARER_TOKEN')
SERVER_URL = os.getenv('MCP_SERVER_URL', 'http://localhost:8000/mcp')
AUTH_ISSUER_URL = os.getenv('MCP_AUTH_ISSUER_URL', 'http://localhost:8000')

if not BEARER_TOKEN:
    raise RuntimeError(
        'MCP_BEARER_TOKEN is required. Set it before starting the server.')


class StaticBearerTokenVerifier:
    """Validate the pre-shared bearer token configured for the AI agent."""

    async def verify_token(self, token: str) -> AccessToken | None:
        if not secrets.compare_digest(token, BEARER_TOKEN):
            return None

        return AccessToken(
            token=token,
            client_id='inventory-ai-agent',
            scopes=['inventory:access'],
            resource=SERVER_URL,
        )


mcp = FastMCP(
    'Inventory Service',
    host='0.0.0.0',
    port=8000,
    token_verifier=StaticBearerTokenVerifier(),
    auth=AuthSettings(
        issuer_url=AnyHttpUrl(AUTH_ISSUER_URL),
        resource_server_url=AnyHttpUrl(SERVER_URL),
        required_scopes=['inventory:access'],
    ),
)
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


def _clean_text(value, field_name):
    value = value.strip()
    if not value:
        raise ValueError(f'{field_name} cannot be empty')
    return value


def _stock_status(quantity, low_stock_threshold=10):
    if quantity == 0:
        return 'out_of_stock'
    if quantity <= low_stock_threshold:
        return 'low_stock'
    return 'in_stock'


def _format_row(row, low_stock_threshold=10):
    price = _to_int(row['price_lkr'], 'price_lkr')
    quantity = _to_int(row['quantity_available'], 'quantity_available')
    return {
        'id': row['id'],
        'category': row['category'],
        'product_name': row['product_name'],
        'price_lkr': price,
        'quantity_available': quantity,
        'stock_status': _stock_status(quantity, low_stock_threshold),
        'inventory_value_lkr': price * quantity,
    }


def _normalize_reference(value):
    value = re.sub(r'\([^)]*\)', ' ', value.casefold())
    words = re.findall(r'[a-z0-9]+', value)
    normalized_words = []

    for word in words:
        if word.endswith('ies') and len(word) > 3:
            word = f'{word[:-3]}y'
        elif word.endswith('s') and not word.endswith('ss') and len(word) > 3:
            word = word[:-1]
        normalized_words.append(word)

    return ' '.join(normalized_words)


def _match_items(rows, item_reference):
    reference = _normalize_reference(item_reference)
    matches = []

    for row in rows:
        if row['id'].casefold() == item_reference.strip().casefold():
            return [(1.0, row)]

        product_name = _normalize_reference(row['product_name'])
        reference_words = set(reference.split())
        product_words = set(product_name.split())
        contains_reference = (
            reference
            and (reference in product_name or reference_words <= product_words)
        )
        score = SequenceMatcher(None, reference, product_name).ratio()
        if contains_reference:
            score += 1
        if score >= 0.55:
            matches.append((score, row))

    return sorted(matches, key=lambda match: match[0], reverse=True)


def _find_item(rows, item_reference):
    matches = _match_items(rows, item_reference)
    if not matches:
        return None, []

    best_score, best_row = matches[0]
    suggestions = [_format_row(row) for _, row in matches[:3]]
    if len(matches) > 1 and best_score < 1 and best_score - matches[1][0] < 0.15:
        return None, suggestions

    return best_row, suggestions


@mcp.tool()
def read_row(search: Optional[str] = None, category: Optional[str] = None,
             stock_status: Literal['all', 'in_stock', 'low_stock',
                                   'out_of_stock'] = 'all',
             low_stock_threshold: int = 10, limit: int = 20) -> dict:
    """Search and list inventory.

    Use this tool for every inventory lookup, including requests to list a
    category, find a product, check availability, count matching products, or
    report low/out-of-stock items. Product searches accept shortened names,
    plurals, and names without parenthetical details.
    """
    if low_stock_threshold < 0:
        raise ValueError('low_stock_threshold cannot be negative')
    if limit < 1 or limit > 100:
        raise ValueError('limit must be between 1 and 100')

    rows = _read_rows()
    search_term = _normalize_reference(search) if search else None
    category_term = category.strip().casefold() if category else None
    matches = []

    for row in rows:
        item = _format_row(row, low_stock_threshold)
        searchable_text = _normalize_reference(
            f"{item['id']} {item['product_name']}")

        if search_term and search_term not in searchable_text:
            continue
        if category_term and category_term not in item['category'].casefold():
            continue
        if stock_status != 'all' and item['stock_status'] != stock_status:
            continue

        matches.append(item)

    matches.sort(key=lambda item: (
        item['quantity_available'], item['product_name'].casefold()))
    returned_items = matches[:limit]
    return {
        'found': bool(matches),
        'message': (
            f'Found {len(matches)} matching inventory item(s).'
            if matches else
            'No inventory items matched the supplied filters.'
        ),
        'total_matches': len(matches),
        'returned_count': len(returned_items),
        'items': returned_items,
    }


@mcp.tool()
def add_row(category: str, product_name: str, price_lkr: int,
            quantity_available: int) -> dict:
    """Add a new product to inventory.

    Use this tool when the user asks to register, create, or add a product.
    quantity_available is the opening stock level and price_lkr is the unit
    price in Sri Lankan rupees.
    """
    rows = _read_rows()
    category = _clean_text(category, 'category')
    product_name = _clean_text(product_name, 'product_name')
    price = _to_int(price_lkr, 'price_lkr')
    quantity = _to_int(quantity_available, 'quantity_available')

    if price <= 0:
        raise ValueError('price_lkr must be greater than zero')
    if quantity < 0:
        raise ValueError('quantity_available cannot be negative')

    duplicate = next(
        (row for row in rows
         if _normalize_reference(row['product_name']) ==
         _normalize_reference(product_name)),
        None,
    )
    if duplicate:
        return {
            'created': False,
            'message': 'A product with this name already exists',
            'existing_item': _format_row(duplicate),
        }

    row_id = uuid.uuid4().hex[:6]
    existing_ids = {row['id'] for row in rows}
    while row_id in existing_ids:
        row_id = uuid.uuid4().hex[:6]

    row = {
        'id': row_id,
        'category': category,
        'product_name': product_name,
        'price_lkr': str(price),
        'quantity_available': str(quantity),
    }
    rows.append(row)
    _write_rows(rows)
    return {
        'created': True,
        'message': f'{product_name} was added to inventory',
        'item': _format_row(row),
    }


@mcp.tool()
def update_row(item_reference: str,
               stock_operation: Literal['none', 'set', 'increase',
                                        'decrease'] = 'none',
               quantity: int = 0,
               category: Optional[str] = None,
               product_name: Optional[str] = None,
               price_lkr: Optional[int] = None,
               reason: Optional[str] = None) -> dict:
    """Update product details or stock.

    Use stock_operation='decrease' for sales/removals, 'increase' for returns
    or restocks, and 'set' when the user gives the desired final stock level.
    quantity is always a non-negative number. Use stock_operation='none' when
    only changing category, product_name, or price_lkr. item_reference may be
    an ID, shortened product name, singular/plural name, or a name without
    parenthetical details.
    """
    quantity = _to_int(quantity, 'quantity')
    if quantity < 0:
        raise ValueError('quantity cannot be negative')
    if stock_operation == 'none' and quantity != 0:
        raise ValueError(
            'Choose set, increase, or decrease when quantity is provided')

    rows = _read_rows()
    row, suggestions = _find_item(
        rows, _clean_text(item_reference, 'item_reference'))
    if row is None:
        return {
            'updated': False,
            'message': (
                f'No unique product match found for {item_reference}.'
                if suggestions else
                f'No product found for {item_reference}.'
            ),
            'suggestions': suggestions,
        }

    before = _format_row(row)
    if category is not None:
        row['category'] = _clean_text(category, 'category')
    if product_name is not None:
        new_name = _clean_text(product_name, 'product_name')
        duplicate = next(
            (item for item in rows
             if item is not row
             and _normalize_reference(item['product_name']) ==
             _normalize_reference(new_name)),
            None,
        )
        if duplicate:
            return {
                'updated': False,
                'message': 'Another product already uses this name',
                'existing_item': _format_row(duplicate),
            }
        row['product_name'] = new_name
    if price_lkr is not None:
        price = _to_int(price_lkr, 'price_lkr')
        if price <= 0:
            raise ValueError('price_lkr must be greater than zero')
        row['price_lkr'] = str(price)

    current_quantity = _to_int(
        row['quantity_available'], 'quantity_available')
    stock_changes = {
        'none': current_quantity,
        'set': quantity,
        'increase': current_quantity + quantity,
        'decrease': current_quantity - quantity,
    }
    new_quantity = stock_changes[stock_operation]

    if new_quantity < 0:
        raise ValueError(
            f'Insufficient stock: current quantity is {current_quantity}')
    row['quantity_available'] = str(new_quantity)

    after = _format_row(row)
    if after == before:
        return {
            'updated': False,
            'message': 'No inventory changes supplied',
            'item': after,
        }

    _write_rows(rows)
    return {
        'updated': True,
        'message': f"{after['product_name']} was updated successfully.",
        'stock_operation': stock_operation,
        'reason': reason.strip() if reason else None,
        'before': before,
        'item': after,
    }


@mcp.tool()
def delete_row(item_reference: str, force: bool = False,
               reason: Optional[str] = None) -> dict:
    """Remove or discontinue a product from inventory.

    Product names may be shortened and omit parenthetical details. Products
    with remaining stock are protected unless the user explicitly confirms
    removal and force is set to true.
    """
    rows = _read_rows()
    row, suggestions = _find_item(
        rows, _clean_text(item_reference, 'item_reference'))
    if row is None:
        return {
            'deleted': False,
            'message': (
                f'No unique product match found for {item_reference}.'
                if suggestions else
                f'No product found for {item_reference}.'
            ),
            'suggestions': suggestions,
        }

    item = _format_row(row)
    if item['quantity_available'] > 0 and not force:
        return {
            'deleted': False,
            'message': 'Product still has stock. Set force=True to discontinue it.',
            'item': item,
        }

    remaining_rows = [item_row for item_row in rows if item_row is not row]
    _write_rows(remaining_rows)
    return {
        'deleted': True,
        'reason': reason.strip() if reason else None,
        'item': item,
    }


if __name__ == '__main__':
    mcp.run(transport='streamable-http')
