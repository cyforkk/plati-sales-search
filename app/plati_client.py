"""HTTP client for Plati.market public search API (chunked parallel fetch)."""

from __future__ import annotations

import asyncio
import gzip
import json
import math
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any

from app.config import (
    CACHE_MAX_ENTRIES,
    CACHE_TTL_SECONDS,
    MAX_RETRIES,
    PLATI_SEARCH_URLS,
    RETRY_BACKOFF_SECONDS,
    UPSTREAM_CHUNK_SIZE,
    URL_TIMEOUT,
    USER_AGENT,
)
from app.models import ProductItem

# 当前唯一排序方式；写入缓存 key，避免以后扩展 sort 时串数据
SORT_NUMSOLD_DESC = "numsold_desc"

# 上游每条商品带超长 description HTML
_DESC_FIELD_RE = re.compile(
    r'"(?:description|description_eng)"\s*:\s*"(?:\\.|[^"\\])*"\s*,?',
    re.DOTALL,
)

_cache_lock = threading.Lock()
# key: (query, pagesize, pagenum, fetch_pages, sort) -> (expire_at, items, total)
_search_cache: dict[
    tuple[str, int, int, int, str], tuple[float, list[ProductItem], int]
] = {}
_url_lock = threading.Lock()
_url_index = 0


class PlatiClientError(Exception):
    """Raised when upstream Plati API request or parse fails."""

    def __init__(self, message: str, detail: str | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.detail = detail


def _to_float(value: Any, default: float = 0.0) -> float:
    try:
        if value is None or value == "":
            return default
        return float(value)
    except (TypeError, ValueError):
        return default


def _to_int(value: Any, default: int | None = None) -> int | None:
    try:
        if value is None or value == "":
            return default
        return int(value)
    except (TypeError, ValueError):
        return default


def parse_item(raw: dict[str, Any]) -> ProductItem | None:
    """
    Convert one upstream item dict into ProductItem.

    仅丢弃无 id 的条目。价格缺失/非正时记为 0，仍参与销量排序
    （避免高销量但异常定价的商品被整行过滤）。
    """
    product_id = _to_int(raw.get("id"))
    if product_id is None:
        return None

    price_usd = _to_float(raw.get("price_usd"), default=0.0)
    if price_usd < 0:
        price_usd = 0.0

    return ProductItem(
        id=product_id,
        name=str(raw.get("name") or ""),
        name_eng=str(raw.get("name_eng") or ""),
        url=str(raw.get("url") or f"https://plati.market/itm/{product_id}"),
        price_usd=price_usd,
        price_rur=max(0.0, _to_float(raw.get("price_rur"))),
        price_eur=max(0.0, _to_float(raw.get("price_eur"))),
        price_uah=max(0.0, _to_float(raw.get("price_uah"))),
        seller_id=_to_int(raw.get("seller_id")),
        seller_name=str(raw.get("seller_name") or ""),
        seller_rating=(
            None
            if raw.get("seller_rating") in (None, "")
            else _to_float(raw.get("seller_rating"))
        ),
        numsold=_to_int(raw.get("numsold")),
        image=str(raw.get("image") or ""),
        section_id=_to_int(raw.get("section_id")),
    )


def _strip_heavy_fields(text: str) -> str:
    cleaned = _DESC_FIELD_RE.sub("", text)
    cleaned = re.sub(r",\s*}", "}", cleaned)
    cleaned = re.sub(r",\s*]", "]", cleaned)
    cleaned = re.sub(r",\s*,", ",", cleaned)
    return cleaned


def _decode_body(raw: bytes, content_encoding: str | None) -> str:
    encoding = (content_encoding or "").lower()
    if "gzip" in encoding:
        try:
            raw = gzip.decompress(raw)
        except OSError:
            pass
    elif len(raw) >= 2 and raw[0] == 0x1F and raw[1] == 0x8B:
        try:
            raw = gzip.decompress(raw)
        except OSError:
            pass
    return raw.decode("utf-8", errors="replace")


def _base_urls_rotated() -> list[str]:
    global _url_index
    with _url_lock:
        start = _url_index % len(PLATI_SEARCH_URLS)
        _url_index += 1
    urls = list(PLATI_SEARCH_URLS)
    return urls[start:] + urls[:start]


def _http_get_json(params: dict[str, Any]) -> dict[str, Any]:
    """GET JSON：identity + 小 pagesize；多镜像轮换；短重试。"""
    query = urllib.parse.urlencode(params)
    last_error: Exception | None = None

    for attempt in range(1, MAX_RETRIES + 1):
        for base in _base_urls_rotated():
            url = f"{base}?{query}"
            req = urllib.request.Request(
                url,
                headers={
                    "User-Agent": USER_AGENT,
                    "Accept": "application/json",
                    "Accept-Encoding": "identity",
                    "Connection": "close",
                },
                method="GET",
            )
            try:
                with urllib.request.urlopen(req, timeout=URL_TIMEOUT) as resp:
                    status = getattr(resp, "status", 200) or 200
                    raw = resp.read()
                    ce = resp.headers.get("Content-Encoding")
                if status >= 500:
                    last_error = PlatiClientError(
                        f"上游返回 HTTP {status}", detail=base
                    )
                    continue
                if status != 200:
                    raise PlatiClientError(
                        f"上游返回 HTTP {status}",
                        detail=raw[:300].decode("utf-8", errors="replace"),
                    )
                text = _decode_body(raw, ce)
                stripped = _strip_heavy_fields(text)
                try:
                    data = json.loads(stripped)
                except json.JSONDecodeError:
                    data = json.loads(text)
                if not isinstance(data, dict):
                    raise PlatiClientError(
                        "上游响应格式异常", detail=type(data).__name__
                    )
                return data
            except PlatiClientError as exc:
                if "HTTP 4" in exc.message:
                    raise
                last_error = exc
            except urllib.error.HTTPError as exc:
                last_error = exc
                if exc.code < 500:
                    detail = ""
                    try:
                        detail = exc.read()[:300].decode("utf-8", errors="replace")
                    except Exception:
                        detail = str(exc)
                    raise PlatiClientError(
                        f"上游返回 HTTP {exc.code}", detail=detail
                    ) from exc
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                last_error = exc
                continue

        if attempt < MAX_RETRIES:
            time.sleep(RETRY_BACKOFF_SECONDS * attempt)

    err_detail = str(last_error) if last_error else None
    raise PlatiClientError(
        "上游请求超时或网络失败（已小页并行/多镜像重试）",
        detail=err_detail,
    )


def _fetch_search_page_sync(
    query: str,
    *,
    pagesize: int,
    pagenum: int,
) -> tuple[list[ProductItem], int, int]:
    """Fetch one upstream page. Returns: (items, total_upstream, total_pages)."""
    data = _http_get_json(
        {
            "query": query,
            "pagesize": pagesize,
            "pagenum": pagenum,
            "response": "json",
        }
    )

    raw_items = data.get("items") or []
    if not isinstance(raw_items, list):
        raise PlatiClientError("上游 items 字段格式异常")

    items: list[ProductItem] = []
    for raw in raw_items:
        if not isinstance(raw, dict):
            continue
        item = parse_item(raw)
        if item is not None:
            items.append(item)

    total_upstream = _to_int(data.get("total"), default=0) or 0
    total_pages = _to_int(data.get("Totalpages"), default=1) or 1
    return items, total_upstream, total_pages


def _cache_get(
    key: tuple[str, int, int, int, str],
) -> tuple[list[ProductItem], int] | None:
    now = time.time()
    with _cache_lock:
        hit = _search_cache.get(key)
        if not hit:
            return None
        expire_at, items, total = hit
        if expire_at < now:
            _search_cache.pop(key, None)
            return None
        return list(items), total


def _cache_set(
    key: tuple[str, int, int, int, str], items: list[ProductItem], total: int
) -> None:
    now = time.time()
    with _cache_lock:
        if len(_search_cache) >= CACHE_MAX_ENTRIES:
            oldest_key = min(_search_cache.items(), key=lambda kv: kv[1][0])[0]
            _search_cache.pop(oldest_key, None)
        _search_cache[key] = (now + CACHE_TTL_SECONDS, list(items), total)


def _chunk_plan(
    pagesize: int, pagenum: int, fetch_pages: int, chunk: int
) -> tuple[int, list[int]]:
    """
    把用户请求的大页拆成多个小页码（上游 pagesize=chunk）。

    例：pagesize=10, pagenum=1 → chunk=2 → 拉上游 pagenum 1..5
    """
    total_want = max(1, pagesize * fetch_pages)
    start_index = max(0, (pagenum - 1) * pagesize)
    start_chunk_page = start_index // chunk + 1
    n_chunks = max(1, math.ceil(total_want / chunk))
    page_nums = list(range(start_chunk_page, start_chunk_page + n_chunks))
    return total_want, page_nums


def sort_by_numsold_desc(items: list[ProductItem]) -> list[ProductItem]:
    """Sort items by sales count descending; missing sales go last."""
    return sorted(
        items,
        key=lambda x: (x.numsold is not None, x.numsold or 0),
        reverse=True,
    )


def _search_products_sync(
    query: str,
    *,
    pagesize: int = 10,
    pagenum: int = 1,
    fetch_pages: int = 1,
) -> tuple[list[ProductItem], int, bool]:
    """
    Search with small-page parallel strategy.

    抓取后先按销量降序，再截断到 total_want，避免截断丢掉高销量条目。
    注意：结果仅为本次抽样范围内的排序，非全站全局榜。

    Returns: (items, total_upstream, cached)
    """
    cache_key = (query, pagesize, pagenum, fetch_pages, SORT_NUMSOLD_DESC)
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached[0], cached[1], True

    chunk = max(1, UPSTREAM_CHUNK_SIZE)
    total_want, page_nums = _chunk_plan(pagesize, pagenum, fetch_pages, chunk)

    all_items: list[ProductItem] = []
    seen_ids: set[int] = set()
    total_upstream = 0
    errors: list[str] = []

    def _one(page: int) -> tuple[int, list[ProductItem], int, int]:
        items, total, total_pages = _fetch_search_page_sync(
            query, pagesize=chunk, pagenum=page
        )
        return page, items, total, total_pages

    workers = min(len(page_nums), 6)
    results: dict[int, tuple[list[ProductItem], int, int]] = {}

    with ThreadPoolExecutor(max_workers=workers) as pool:
        future_map = {pool.submit(_one, page): page for page in page_nums}
        for fut in as_completed(future_map):
            page = future_map[fut]
            try:
                _page, items, total, total_pages = fut.result()
                results[page] = (items, total, total_pages)
            except PlatiClientError as exc:
                errors.append(f"p{page}:{exc.message}")
            except Exception as exc:  # noqa: BLE001 — 汇总并行错误
                errors.append(f"p{page}:{type(exc).__name__}:{exc}")

    if not results and errors:
        raise PlatiClientError(
            "上游请求超时或网络失败",
            detail="; ".join(errors[:5]),
        )

    for page in sorted(results):
        page_items, total_upstream, _tp = results[page]
        for item in page_items:
            if item.id in seen_ids:
                continue
            seen_ids.add(item.id)
            all_items.append(item)

    if not all_items and errors:
        raise PlatiClientError(
            "上游请求超时或网络失败",
            detail="; ".join(errors[:5]),
        )

    # 先按销量排序，再截断到目标条数（避免按抓取顺序截掉高销量）
    all_items = sort_by_numsold_desc(all_items)
    if len(all_items) > total_want:
        all_items = all_items[:total_want]

    _cache_set(cache_key, all_items, total_upstream)
    return all_items, total_upstream, False


async def search_products(
    query: str,
    *,
    pagesize: int = 10,
    pagenum: int = 1,
    fetch_pages: int = 1,
) -> tuple[list[ProductItem], int, bool]:
    """Async wrapper. Returns (items, total, cached)."""
    return await asyncio.to_thread(
        _search_products_sync,
        query,
        pagesize=pagesize,
        pagenum=pagenum,
        fetch_pages=fetch_pages,
    )
