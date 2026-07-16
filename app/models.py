"""Pydantic models for API request/response serialization."""

from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field, field_validator


class ProductItem(BaseModel):
    """Normalized product listing from Plati search."""

    id: int
    name: str = ""
    name_eng: str = ""
    url: str = ""
    price_usd: float = 0.0
    price_rur: float = 0.0
    price_eur: float = 0.0
    price_uah: float = 0.0
    seller_id: Optional[int] = None
    seller_name: str = ""
    seller_rating: Optional[float] = None
    numsold: Optional[int] = None
    image: str = ""
    section_id: Optional[int] = None

    @field_validator("image", mode="before")
    @classmethod
    def normalize_image_url(cls, value: object) -> str:
        if value is None:
            return ""
        text = str(value).strip()
        if text.startswith("//"):
            return f"https:{text}"
        return text


class HealthResponse(BaseModel):
    ok: bool = True
    service: str = "get-goods"
    message: str = "ok"


class SearchResponse(BaseModel):
    ok: bool = True
    query: str
    currency: str = "USD"
    sort: str = "numsold_desc"
    scope: str = "fetched_sample"
    total_upstream: int = 0
    fetched: int = 0
    cached: bool = False
    elapsed_ms: int = 0
    # 本次抓取样本内销量最高（非全站全局）
    top: Optional[ProductItem] = None
    items: list[ProductItem] = Field(default_factory=list)


class TopResponse(BaseModel):
    """本次抓取样本内销量最高的一条。"""

    ok: bool = True
    query: str
    currency: str = "USD"
    sort: str = "numsold_desc"
    scope: str = "fetched_sample"
    total_upstream: int = 0
    fetched: int = 0
    cached: bool = False
    elapsed_ms: int = 0
    top: Optional[ProductItem] = None


class ErrorResponse(BaseModel):
    ok: bool = False
    error: str
    detail: Optional[str] = None
