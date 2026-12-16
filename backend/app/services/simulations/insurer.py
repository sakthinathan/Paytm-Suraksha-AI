from dataclasses import dataclass
from datetime import datetime
from typing import Protocol


class SimulatedRequestInvalid(Exception):
    """A mock adapter rejected an invalid, demo-only request."""


@dataclass(frozen=True)
class SimulatedPolicyResult:
    reference_number: str
    status: str
    starts_at: datetime
    expires_at: datetime


class MockInsurerAdapter(Protocol):
    def validate_simulated_request(
        self, *, eligible: bool, saved: bool, expired: bool, snapshot_valid: bool
    ) -> None: ...

    def create_simulated_policy(
        self, *, policy_id: str, starts_at: datetime, expires_at: datetime
    ) -> SimulatedPolicyResult: ...

    def get_simulated_policy_status(self, *, status: str) -> str: ...


class LocalMockInsurerAdapter:
    """Deterministic local adapter; it never contacts an insurer or payment service."""

    def validate_simulated_request(
        self, *, eligible: bool, saved: bool, expired: bool, snapshot_valid: bool
    ) -> None:
        if not eligible:
            raise SimulatedRequestInvalid("Only eligible quote previews can be simulated")
        if not saved:
            raise SimulatedRequestInvalid("Save the quote preview before continuing")
        if expired:
            raise SimulatedRequestInvalid("The quote preview has expired")
        if not snapshot_valid:
            raise SimulatedRequestInvalid("The saved quote snapshot failed integrity checks")

    def create_simulated_policy(
        self, *, policy_id: str, starts_at: datetime, expires_at: datetime
    ) -> SimulatedPolicyResult:
        return SimulatedPolicyResult(
            reference_number=f"SIM-{policy_id.replace('-', '').upper()[:16]}",
            status="SIMULATED_POLICY_CREATED",
            starts_at=starts_at,
            expires_at=expires_at,
        )

    def get_simulated_policy_status(self, *, status: str) -> str:
        return status
