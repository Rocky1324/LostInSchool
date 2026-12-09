"""Schémas Pydantic pour la validation des requêtes et réponses."""

from __future__ import annotations

from typing import Annotated, Literal, Optional

from pydantic import BaseModel, Field, StringConstraints

NonEmptyShort = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
NonEmptyMessage = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=600)]


class ClaimCreate(BaseModel):
    claimant_name: NonEmptyShort
    claimant_class: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
    claimant_contact: str = Field("", max_length=120)
    proof_description: NonEmptyMessage


class AdminLoginRequest(BaseModel):
    pin: str = Field(..., min_length=1, max_length=128)


class AdminItemUpdate(BaseModel):
    status: Optional[
        Literal["pending_review", "available", "claimed", "returned", "searching", "resolved"]
    ] = None
    custody_location: Optional[str] = Field(None, max_length=120)
    zone: Optional[str] = Field(None, max_length=120)
    location_detail: Optional[str] = Field(None, max_length=250)
    returned_to: Optional[str] = Field(None, max_length=120)
    title: Optional[str] = Field(None, min_length=2, max_length=140)
    category: Optional[str] = Field(None, max_length=100)
    description: Optional[str] = Field(None, max_length=1000)


class AdminClaimAction(BaseModel):
    action: Literal["approve", "complete", "reject"]
    admin_note: str = Field("", max_length=400)
