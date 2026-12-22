"""HTTP tool for the Idempotent Payout & Transfer Service."""
import time
from dataclasses import dataclass
from typing import Callable

import httpx


class PaymentError(Exception):
    """The payout could not be confirmed. Retrying with the same key is safe."""


@dataclass(frozen=True)
class Payout:
    id: str
    state: str
    replayed: bool
    failure_reason: str | None = None


class PayoutClient:
    def __init__(self, base_url: str = "http://localhost:8000", transport: httpx.BaseTransport | None = None,
                 max_attempts: int = 3, backoff_seconds: float = 0.2,
                 sleep: Callable[[float], None] = time.sleep):
        self._http = httpx.Client(base_url=base_url, transport=transport, timeout=10.0)
        self.max_attempts, self.backoff_seconds, self._sleep = max_attempts, backoff_seconds, sleep

    def create_payout(self, recipient: str, amount_minor: int, currency: str, idempotency_key: str) -> Payout:
        """Every attempt reuses the key, so a lost response cannot cause a second payment."""
        body = {"recipient": recipient, "amount_minor": amount_minor, "currency": currency}
        error = ""
        for attempt in range(self.max_attempts):
            if attempt:
                self._sleep(self.backoff_seconds * 2 ** (attempt - 1))
            try:
                resp = self._http.post("/payouts", json=body, headers={"Idempotency-Key": idempotency_key})
            except httpx.TransportError as e:
                error = f"payout service unreachable: {e}"
                continue
            if resp.status_code in (200, 201):
                return self._parse(resp)
            error = f"payout service returned HTTP {resp.status_code}"
            # 409 means the first request with this key is still running.
            if resp.status_code != 409 and resp.status_code < 500:
                break
        raise PaymentError(error)

    @staticmethod
    def _parse(resp: httpx.Response) -> Payout:
        try:
            data = resp.json()
            return Payout(id=data["id"], state=data["state"], replayed=resp.status_code == 200,
                          failure_reason=data.get("failure_reason"))
        except (ValueError, KeyError, TypeError, AttributeError) as e:
            raise PaymentError("payout service returned an unexpected response") from e

    def close(self) -> None:
        self._http.close()
