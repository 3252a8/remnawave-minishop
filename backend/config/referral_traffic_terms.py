from pydantic import BaseModel, Field, field_validator


class ReferralTrafficTerms(BaseModel):
    regular_gb: float = Field(default=0, ge=0, le=1_000_000, allow_inf_nan=False)
    premium_gb: float = Field(default=0, ge=0, le=1_000_000, allow_inf_nan=False)
    permanent: bool = False

    @field_validator("regular_gb", "premium_gb")
    @classmethod
    def minimum_nonzero_gb(cls, value: float) -> float:
        if 0 < value < 0.001:
            raise ValueError("Minimum traffic reward is 0.001 GB")
        return value
