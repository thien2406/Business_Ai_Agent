from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class QuoteInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    customer_id: int = Field(strict=True, gt=0)
    product_id: int = Field(strict=True, gt=0)

    quantity: int = Field(
        strict=True,
        gt=0,
        le=10000,
    )

    discount_percent: Decimal = Field(
        default=Decimal("0"),
        ge=0,
        le=20,
        max_digits=4,
        decimal_places=2,
    )


class ReviewInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: Literal["approve", "reject"]
    note: str = Field(default="", max_length=500)


class ChatInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message: str = Field(min_length=1, max_length=4000)
    session_id: UUID
    request_id: UUID