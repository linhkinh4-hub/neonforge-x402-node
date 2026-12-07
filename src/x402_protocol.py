"""x402 protocol handler & PayAI Solana USDC facilitator client."""

from __future__ import annotations

import base64
import json
import logging
import urllib.error
import urllib.request
from typing import Any

LOGGER = logging.getLogger("x402-node.x402")
DEFAULT_SOLANA_FEE_PAYER = "CjNFTjvBhbJJd2B5ePPMHRLx1ELZpa8dwQgGL727eKww"
USER_AGENT = "NeonForge-x402/1.0"


class PayAIFacilitatorClient:
    """Handles x402 payment requirements, /verify, and /settle against PayAI."""

    def __init__(self, config: dict[str, Any]) -> None:
        """Initialize client from node_config.json."""
        self.facilitator_url: str = str(config["facilitator_url"]).rstrip("/")
        self.pay_to: str = str(config["pay_to_solana"])
        self.asset_mint: str = str(config["asset_mint"])
        self.network_v1: str = str(config.get("network_v1", "solana"))
        self.network_v2: str = str(config.get("network_v2", "solana:5eykt4UsFv8P8NJdTREpY1vzqKqZKvdp"))
        self.max_timeout: int = int(config.get("max_timeout_seconds", 60))
        self._fee_payer_cache: str | None = None

    def _http_json(self, method: str, path: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
        """Execute an HTTP JSON request against the PayAI facilitator."""
        url = f"{self.facilitator_url}{path}"
        data = json.dumps(body).encode("utf-8") if body is not None else None
        headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
        if data is not None:
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=12) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except (urllib.error.URLError, urllib.error.HTTPError, json.JSONDecodeError) as exc:
            raise RuntimeError(f"Facilitator {method} {path} failed: {exc}") from exc

    def get_solana_fee_payer(self) -> str:
        """Fetch and cache live Solana mainnet feePayer from /supported."""
        if self._fee_payer_cache:
            return self._fee_payer_cache
        try:
            supported = self._http_json("GET", "/supported")
            for kind in supported.get("kinds", []):
                if kind.get("network") in {self.network_v1, self.network_v2} and kind.get("scheme") == "exact":
                    fee_payer = (kind.get("extra") or {}).get("feePayer")
                    if fee_payer:
                        self._fee_payer_cache = str(fee_payer)
                        return self._fee_payer_cache
        except RuntimeError as exc:
            LOGGER.warning("Falling back to cached PayAI feePayer due to error: %s", exc)
        self._fee_payer_cache = DEFAULT_SOLANA_FEE_PAYER
        return self._fee_payer_cache

    def build_payment_requirements(
        self,
        route: str,
        description: str,
        amount_micro: int,
        base_url: str,
    ) -> list[dict[str, Any]]:
        """Build x402 accepts array for Solana mainnet USDC (v1 + CAIP-2 v2)."""
        fee_payer = self.get_solana_fee_payer()
        resource_url = f"{base_url.rstrip('/')}{route}"
        common = {
            "scheme": "exact",
            "maxAmountRequired": str(amount_micro),
            "amount": str(amount_micro),
            "resource": resource_url,
            "description": description,
            "mimeType": "application/json",
            "payTo": self.pay_to,
            "maxTimeoutSeconds": self.max_timeout,
            "asset": self.asset_mint,
            "extra": {"feePayer": fee_payer, "name": "USDC", "networkV2": self.network_v2},
        }
        return [
            {**common, "network": self.network_v1},
            {**common, "network": self.network_v2},
        ]

    def build_402_response(
        self,
        route: str,
        description: str,
        amount_micro: int,
        base_url: str,
        input_field: str = "url",
    ) -> tuple[dict[str, Any], str]:
        """Return (402 JSON body with Bazaar discovery extension, base64 header)."""
        accepts = self.build_payment_requirements(route, description, amount_micro, base_url)
        payload = {
            "x402Version": 1,
            "error": "Payment Required (Solana USDC via x402)",
            "accepts": accepts,
            "extensions": {
                "bazaar": {
                    "discoverable": True,
                    "inputSchema": {"type": "object", "required": [input_field], "properties": {input_field: {"type": "string"}}},
                    "outputSchema": {"type": "object", "properties": {"ok": {"type": "boolean"}, "data": {"type": "object"}}},
                }
            },
        }
        encoded = base64.b64encode(json.dumps(payload, separators=(",", ":")).encode("utf-8")).decode("ascii")
        return payload, encoded

    def decode_payment_header(self, payment_header_b64: str) -> dict[str, Any]:
        """Decode a base64-encoded X-PAYMENT / PAYMENT-SIGNATURE header."""
        try:
            raw = base64.b64decode(payment_header_b64.strip(), validate=True)
            parsed = json.loads(raw.decode("utf-8"))
        except Exception as exc:
            raise ValueError(f"Malformed base64 JSON payment header: {exc}") from exc
        if not isinstance(parsed, dict):
            raise ValueError("Payment header payload must decode to a JSON object.")
        return parsed

    def verify_payment(self, payment_header_b64: str, requirement: dict[str, Any]) -> dict[str, Any]:
        """Call PayAI facilitator /verify endpoint."""
        payment_payload = self.decode_payment_header(payment_header_b64)
        body = {
            "x402Version": int(payment_payload.get("x402Version", 1)),
            "paymentPayload": payment_payload,
            "paymentRequirements": requirement,
        }
        return self._http_json("POST", "/verify", body)

    def settle_payment(self, payment_header_b64: str, requirement: dict[str, Any]) -> dict[str, Any]:
        """Call PayAI facilitator /settle endpoint."""
        payment_payload = self.decode_payment_header(payment_header_b64)
        body = {
            "x402Version": int(payment_payload.get("x402Version", 1)),
            "paymentPayload": payment_payload,
            "paymentRequirements": requirement,
        }
        return self._http_json("POST", "/settle", body)
