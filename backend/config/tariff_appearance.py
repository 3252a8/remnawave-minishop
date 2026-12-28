"""How a tariff looks in the purchase windows and on the home screen: kept with the tariff.

A template's own `tariffs` looks are read as before and win over these, field by field
(`frontend/src/webapp/checkout/checkoutTariffs.ts`); the template editor offers to move them
here.
"""

from __future__ import annotations

from typing import Annotated

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, StringConstraints

from config.checkout_art import CHECKOUT_FIGURES, TariffPicture

MAX_LABEL_LANGUAGES = 32


def known_figure(value: object) -> object:
    """A figure this version does not have: the tariff takes its automatic one."""

    return value if value is None or value in CHECKOUT_FIGURES else None


TariffFigure = Annotated[
    Annotated[str, StringConstraints(pattern=r"^[a-z0-9]{1,24}$")] | None,
    BeforeValidator(known_figure),
]
LabelLanguage = Annotated[
    str, StringConstraints(pattern=r"^[a-z][a-z0-9]*(?:-[a-z0-9]+)*$", min_length=2, max_length=16)
]
LabelText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=40)]


class TariffAppearance(BaseModel):
    """The colour, the picture, the glass figure, the label and the corner of a tariff."""

    model_config = ConfigDict(extra="forbid")

    accent: (
        Annotated[str, StringConstraints(to_lower=True, pattern=r"^#[0-9a-fA-F]{6}$")] | None
    ) = None
    # A picture of the set (`builtin:<name>`) or one uploaded to the shop's media.
    picture: TariffPicture = None
    # A glass figure, for the windows that put the tariff on a lit stage.
    figure: TariffFigure = None
    label: (
        Annotated[dict[LabelLanguage, LabelText], Field(max_length=MAX_LABEL_LANGUAGES)] | None
    ) = None
    corner: (
        Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2)] | None
    ) = None

    def is_empty(self) -> bool:
        return not any((self.accent, self.picture, self.figure, self.label, self.corner))
