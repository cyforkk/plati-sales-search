"""Unit tests for sort / chunk plan / parse (no network)."""

from __future__ import annotations

from app.models import ProductItem
from app.plati_client import (
    SORT_NUMSOLD_DESC,
    _chunk_plan,
    parse_item,
    sort_by_numsold_desc,
)


def test_sort_by_numsold_desc_order_and_none_last() -> None:
    items = [
        ProductItem(id=1, price_usd=1, numsold=10),
        ProductItem(id=2, price_usd=2, numsold=100),
        ProductItem(id=3, price_usd=3, numsold=None),
        ProductItem(id=4, price_usd=4, numsold=50),
        ProductItem(id=5, price_usd=5, numsold=0),
    ]
    sorted_ids = [i.id for i in sort_by_numsold_desc(items)]
    assert sorted_ids == [2, 4, 1, 5, 3]


def test_chunk_plan_first_page() -> None:
    total_want, pages = _chunk_plan(pagesize=10, pagenum=1, fetch_pages=1, chunk=2)
    assert total_want == 10
    assert pages == [1, 2, 3, 4, 5]


def test_chunk_plan_second_page() -> None:
    total_want, pages = _chunk_plan(pagesize=10, pagenum=2, fetch_pages=1, chunk=2)
    assert total_want == 10
    # start_index=10 → start_chunk_page=6
    assert pages == [6, 7, 8, 9, 10]


def test_parse_item_keeps_zero_price() -> None:
    item = parse_item(
        {
            "id": 99,
            "name": "x",
            "price_usd": 0,
            "numsold": 999,
        }
    )
    assert item is not None
    assert item.id == 99
    assert item.price_usd == 0.0
    assert item.numsold == 999


def test_parse_item_requires_id() -> None:
    assert parse_item({"name": "no id", "price_usd": 1}) is None


def test_sort_constant() -> None:
    assert SORT_NUMSOLD_DESC == "numsold_desc"
