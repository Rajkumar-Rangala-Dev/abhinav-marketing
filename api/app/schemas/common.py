"""Shared Pydantic building blocks."""

from __future__ import annotations

from typing import Generic, TypeVar

from pydantic import BaseModel, ConfigDict, Field

T = TypeVar("T")


class AppModel(BaseModel):
    """Base for every response model.

    `from_attributes` lets us build responses straight from ORM objects.
    """

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


class PageMeta(AppModel):
    page: int = Field(description="1-based page number")
    page_size: int
    total_items: int
    total_pages: int
    has_next: bool
    has_previous: bool


class Page(AppModel, Generic[T]):
    """A page of results plus the metadata clients need to build a pager."""

    items: list[T]
    meta: PageMeta

    @classmethod
    def build(cls, items: list[T], *, page: int, page_size: int, total: int) -> Page[T]:
        total_pages = max(1, -(-total // page_size))  # ceil division
        return cls(
            items=items,
            meta=PageMeta(
                page=page,
                page_size=page_size,
                total_items=total,
                total_pages=total_pages,
                has_next=page < total_pages,
                has_previous=page > 1,
            ),
        )


class MessageResponse(AppModel):
    """Simple acknowledgement for endpoints with nothing else to return."""

    message: str
    detail: str | None = None


class ErrorDetail(AppModel):
    code: str
    message: str
    details: dict | None = None


class ErrorResponse(AppModel):
    """The shape of every error body this API returns."""

    error: ErrorDetail
