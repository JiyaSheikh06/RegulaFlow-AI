"""Validation for the business onboarding form (one model per wizard step)."""
from __future__ import annotations

import re
from typing import Optional

from pydantic import BaseModel, ValidationError, field_validator, model_validator

from core.constants import (
    BUSINESS_CATEGORIES,
    BUSINESS_STRUCTURES,
    OPERATING_STATUSES,
    OTHER_CITY,
    SERVICE_MODES,
    SUPPORTED_CITIES,
    SUPPORTED_PROVINCE,
)


class BasicsStep(BaseModel):
    name: Optional[str] = None
    category: Optional[str] = None
    structure: Optional[str] = None

    @field_validator("name")
    @classmethod
    def _name(cls, v):
        v = " ".join((v or "").split())
        if not 2 <= len(v) <= 150:
            raise ValueError("Please enter your business name (2 to 150 characters).")
        return v

    @field_validator("category")
    @classmethod
    def _category(cls, v):
        if v not in BUSINESS_CATEGORIES:
            raise ValueError("Please choose a business category.")
        return v

    @field_validator("structure")
    @classmethod
    def _structure(cls, v):
        if v not in BUSINESS_STRUCTURES:
            raise ValueError("Please choose a business structure.")
        return v


class LocationStep(BaseModel):
    province: Optional[str] = None
    city_choice: Optional[str] = None
    other_city: str = ""
    address: Optional[str] = None

    @field_validator("province")
    @classmethod
    def _province(cls, v):
        if v != SUPPORTED_PROVINCE:
            raise ValueError("RegulaFlow AI currently supports Punjab only.")
        return v

    @field_validator("city_choice")
    @classmethod
    def _city_choice(cls, v):
        if v not in SUPPORTED_CITIES and v != OTHER_CITY:
            raise ValueError("Please choose your city.")
        return v

    @field_validator("address")
    @classmethod
    def _address(cls, v):
        v = " ".join((v or "").split())
        if not 5 <= len(v) <= 300:
            raise ValueError("Please enter your business address (5 to 300 characters).")
        return v

    @model_validator(mode="after")
    def _other_city(self):
        if self.city_choice == OTHER_CITY:
            name = " ".join(self.other_city.split())
            if not re.fullmatch(r"[^\W\d_](?:[^\W\d_]|[ .'\-]){1,79}", name):
                raise ValueError("Please enter the name of your city (letters only).")
        return self

    @property
    def city(self) -> str:
        if self.city_choice == OTHER_CITY:
            name = " ".join(self.other_city.split()).title()
            for supported in SUPPORTED_CITIES:
                if supported.casefold() == name.casefold():
                    return supported
            return name
        return self.city_choice or ""


class OperationsStep(BaseModel):
    employee_count: Optional[int] = None
    operating_status: Optional[str] = None
    service_modes: list[str] = []
    sells_packaged_food: Optional[bool] = None
    existing_licences: str = ""

    @field_validator("employee_count")
    @classmethod
    def _employees(cls, v):
        if v is None or not 0 <= v <= 10000:
            raise ValueError("Please enter the number of employees (0 to 10,000).")
        return v

    @field_validator("operating_status")
    @classmethod
    def _status(cls, v):
        if v not in OPERATING_STATUSES:
            raise ValueError("Please choose your operating status.")
        return v

    @field_validator("service_modes")
    @classmethod
    def _modes(cls, v):
        if not v:
            raise ValueError("Please select at least one way you serve customers.")
        if any(m not in SERVICE_MODES for m in v):
            raise ValueError("Please choose how you serve customers from the listed options.")
        return v

    @field_validator("sells_packaged_food")
    @classmethod
    def _packaged(cls, v):
        if v is None:
            raise ValueError("Please tell us whether you sell packaged food.")
        return v

    @field_validator("existing_licences")
    @classmethod
    def _licences(cls, v):
        v = (v or "").strip()
        if len(v) > 500:
            raise ValueError("Please keep the licences note under 500 characters.")
        return v


class BusinessInput(BasicsStep, LocationStep, OperationsStep):
    """The complete profile (all three steps together)."""

    def to_db_fields(self) -> dict:
        return {
            "name": self.name,
            "business_type": self.category,
            "business_structure": self.structure,
            "province": SUPPORTED_PROVINCE,
            "city": self.city,
            "address": self.address,
            "staff_count": self.employee_count,
            "operating_status": self.operating_status,
            "details": {
                "service_modes": list(self.service_modes),
                "sells_packaged_food": self.sells_packaged_food,
                "existing_licences": self.existing_licences,
            },
        }


_STEP_MODELS = [BasicsStep, LocationStep, OperationsStep]


def _messages(exc: ValidationError) -> list[str]:
    out: list[str] = []
    for err in exc.errors():
        msg = err["msg"].removeprefix("Value error, ")
        if msg not in out:
            out.append(msg)
    return out


def validate_step(step: int, draft: dict) -> list[str]:
    """Returns friendly error messages for one wizard step (empty list = valid)."""
    try:
        _STEP_MODELS[step](**draft)
    except ValidationError as exc:
        return _messages(exc)
    return []


def validate_all(draft: dict) -> tuple[Optional[BusinessInput], list[str]]:
    try:
        return BusinessInput(**draft), []
    except ValidationError as exc:
        return None, _messages(exc)