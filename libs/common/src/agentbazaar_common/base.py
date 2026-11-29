from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel


class CamelModel(BaseModel):
    """Python uses snake_case; JSON on the wire uses camelCase."""

    model_config = ConfigDict(
        alias_generator=to_camel, populate_by_name=True, serialize_by_alias=True
    )


# Money is always Decimal (never float). TND has 3 decimals (1 TND = 1000 millimes).
# JSON carries it as a string: "1350.000".
Amount = Annotated[Decimal, Field(ge=0, max_digits=12, decimal_places=3)]
SignedAmount = Annotated[Decimal, Field(max_digits=12, decimal_places=3)]
Currency = Literal["TND"]


class Money(CamelModel):
    amount: Amount
    currency: Currency = "TND"
