"""FastAPI entry: Plati.market search web UI + API."""

from __future__ import annotations

import time
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.models import (
    ErrorResponse,
    HealthResponse,
    ProductItem,
    SearchResponse,
    TopResponse,
)
from app.plati_client import (
    SORT_NUMSOLD_DESC,
    PlatiClientError,
    search_products,
    sort_by_numsold_desc,
)

STATIC_DIR = Path(__file__).resolve().parent / "static"

app = FastAPI(
    title="Plati.market 商品搜索 API",
    description=(
        "通过官方公开搜索接口获取商品，在**本次抓取样本**内按销量（numsold）从高到低排序。"
        "top 表示样本内销量最高，非全站全局榜。"
    ),
    version="0.2.1",
)

app.add_middleware(GZipMiddleware, minimum_size=500)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/", include_in_schema=False)
async def root() -> FileResponse:
    """商品搜索网页首页。"""
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/health", response_model=HealthResponse, tags=["system"])
async def health() -> HealthResponse:
    return HealthResponse()


async def _run_search(
    q: str,
    *,
    pagesize: int,
    pagenum: int,
    fetch_pages: int,
    limit: int = 0,
) -> tuple[list[ProductItem], int, bool, ProductItem | None, int]:
    """
    公共搜索：上游抓取 → 销量降序 → 可选 limit。

    Returns: (items, total_upstream, cached, top, elapsed_ms)
    """
    t0 = time.perf_counter()
    try:
        items, total_upstream, cached = await search_products(
            q.strip(),
            pagesize=pagesize,
            pagenum=pagenum,
            fetch_pages=fetch_pages,
        )
    except PlatiClientError as exc:
        raise HTTPException(
            status_code=502,
            detail={"ok": False, "error": exc.message, "detail": exc.detail},
        ) from exc

    # client 内已排序；再排一次保证 limit 路径一致且幂等
    sorted_items = sort_by_numsold_desc(items)
    if limit > 0:
        sorted_items = sorted_items[:limit]
    top = sorted_items[0] if sorted_items else None
    elapsed_ms = int((time.perf_counter() - t0) * 1000)
    return sorted_items, total_upstream, cached, top, elapsed_ms


@app.get(
    "/api/search",
    response_model=SearchResponse,
    responses={400: {"model": ErrorResponse}, 502: {"model": ErrorResponse}},
    tags=["search"],
)
async def api_search(
    q: str = Query(..., min_length=3, description="搜索关键词，至少 3 个字符"),
    pagesize: int = Query(10, ge=1, le=100, description="每页条数（默认 10，越小越快）"),
    pagenum: int = Query(1, ge=1, description="起始页码"),
    fetch_pages: int = Query(1, ge=1, le=5, description="连续拉取页数（多页并行，建议 1）"),
    limit: int = Query(0, ge=0, description="排序后最多返回条数；0 表示全部"),
) -> SearchResponse:
    items, total_upstream, cached, top, elapsed_ms = await _run_search(
        q,
        pagesize=pagesize,
        pagenum=pagenum,
        fetch_pages=fetch_pages,
        limit=limit,
    )
    return SearchResponse(
        query=q.strip(),
        sort=SORT_NUMSOLD_DESC,
        total_upstream=total_upstream,
        fetched=len(items),
        cached=cached,
        elapsed_ms=elapsed_ms,
        top=top,
        items=items,
    )


@app.get(
    "/api/top",
    response_model=TopResponse,
    responses={400: {"model": ErrorResponse}, 502: {"model": ErrorResponse}},
    tags=["search"],
)
async def api_top(
    q: str = Query(..., min_length=3, description="搜索关键词，至少 3 个字符"),
    pagesize: int = Query(10, ge=1, le=100, description="每页条数（默认 10，越小越快）"),
    pagenum: int = Query(1, ge=1, description="起始页码"),
    fetch_pages: int = Query(1, ge=1, le=5, description="连续拉取页数（多页并行，建议 1）"),
) -> TopResponse:
    """只返回本次抓取样本内销量最高的一条。"""
    items, total_upstream, cached, top, elapsed_ms = await _run_search(
        q,
        pagesize=pagesize,
        pagenum=pagenum,
        fetch_pages=fetch_pages,
        limit=0,
    )
    return TopResponse(
        query=q.strip(),
        sort=SORT_NUMSOLD_DESC,
        total_upstream=total_upstream,
        fetched=len(items),
        cached=cached,
        elapsed_ms=elapsed_ms,
        top=top,
    )


@app.get(
    "/api/cheapest",
    response_model=ErrorResponse,
    responses={410: {"model": ErrorResponse}},
    tags=["search"],
    deprecated=True,
    summary="已废弃：请改用 /api/top",
)
async def api_cheapest_deprecated() -> JSONResponse:
    """旧「最低价」接口已废弃；当前产品为销量排序，请使用 /api/top。"""
    return JSONResponse(
        status_code=410,
        content={
            "ok": False,
            "error": "接口已废弃",
            "detail": "排序已改为销量降序。请使用 GET /api/top 或 GET /api/search。",
        },
    )


@app.exception_handler(HTTPException)
async def http_exception_handler(_request, exc: HTTPException):
    if isinstance(exc.detail, dict) and "ok" in exc.detail:
        return JSONResponse(status_code=exc.status_code, content=exc.detail)
    return JSONResponse(
        status_code=exc.status_code,
        content={"ok": False, "error": str(exc.detail), "detail": None},
    )
