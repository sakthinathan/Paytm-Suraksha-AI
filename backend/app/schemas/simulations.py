import uuid
from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

DISCLAIMER_VERSION = "simulation-disclaimer-v1"


class SimulatedPolicyStatus(StrEnum):
    SIMULATION_REQUESTED = "SIMULATION_REQUESTED"
    SIMULATED_POLICY_CREATED = "SIMULATED_POLICY_CREATED"
    SIMULATED_POLICY_ACTIVE = "SIMULATED_POLICY_ACTIVE"
    SIMULATED_POLICY_EXPIRED = "SIMULATED_POLICY_EXPIRED"
    SIMULATED_POLICY_CANCELLED = "SIMULATED_POLICY_CANCELLED"
    SIMULATION_FAILED = "SIMULATION_FAILED"


class SimulationCreateInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    quote_id: uuid.UUID
    explicit_confirmation: bool
    disclaimer_version: str = Field(min_length=1, max_length=40)


class SimulationCancelInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(min_length=3, max_length=240)


class SimulatedPolicyEventRead(BaseModel):
    event_id: uuid.UUID
    sequence_number: int
    event_type: SimulatedPolicyStatus
    details: dict
    demo_only: bool
    created_at: datetime


class SimulatedPolicyRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    policy_id: uuid.UUID
    quote_id: uuid.UUID
    product_snapshot: dict
    quote_snapshot: dict
    simulated_reference_number: str
    policy_status: SimulatedPolicyStatus
    disclaimer_version: str
    simulation: bool = True
    is_real_policy: bool = False
    coverage_is_active: bool = False
    confirmed_at: datetime
    simulated_starts_at: datetime | None
    simulated_expires_at: datetime | None
    cancellation_reason: str | None
    created_at: datetime
    updated_at: datetime
    events: list[SimulatedPolicyEventRead] = Field(default_factory=list)


class SimulatedPolicyEventListRead(BaseModel):
    policy_id: uuid.UUID
    policy_status: SimulatedPolicyStatus
    simulation: bool = True
    is_real_policy: bool = False
    coverage_is_active: bool = False
    events: list[SimulatedPolicyEventRead]


class SimulatedPolicyHistoryRead(BaseModel):
    policy_status: str = "SIMULATED_POLICY_HISTORY"
    simulation: bool = True
    is_real_policy: bool = False
    coverage_is_active: bool = False
    policies: list[SimulatedPolicyRead]
