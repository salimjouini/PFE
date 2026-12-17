from datetime import datetime, timezone
from typing import Annotated
import re
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

class Customer(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    name: str = Field(min_length=1, max_length=100)
    email: str = Field(min_length=3, max_length=255)

    @field_validator("email")
    @classmethod
    def validate_email(cls, value):
        if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", value):
            raise ValueError("Enter a valid email address.")
        return value

class OrderItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    product_id: int = Field(gt=0, le=2147483647)
    quantity: Annotated[int, Field(strict=True, ge=1, le=999)]

class OrderCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    customer: Customer
    items: list[OrderItem] = Field(min_length=1, max_length=500)
    pickup_time: datetime | None = None

    @field_validator("pickup_time")
    @classmethod
    def validate_pickup(cls, value):
        if value is not None:
            if value.tzinfo is None or value.utcoffset() is None:
                raise ValueError("Pickup time needs a timezone.")
            if value <= datetime.now(timezone.utc):
                raise ValueError("Pickup time must be in the future.")
        return value

    @model_validator(mode="after")
    def unique_items(self):
        ids = [item.product_id for item in self.items]
        if len(ids) != len(set(ids)):
            raise ValueError("Each product must appear only once.")
        return self

class OrderReceipt(BaseModel):
    order_id: int
    status: str
    subtotal: float
    item_count: int
    pickup_time: datetime | None = None
