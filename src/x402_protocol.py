"""x402 v2 protocol handler & PayAI Solana/Base USDC facilitator client."""

from __future__ import annotations

import base64
import json
import logging
import os
import re
import threading
import urllib.error
import urllib.request
from typing import Any

LOGGER = logging.getLogger("x402-node.x402")
DEFAULT_SOLANA_FEE_PAYER = "CjNFTjvBhbJJd2B5ePPMHRLx1ELZpa8dwQgGL727eKww"
BASE_MAINNET_NETWORK = "eip155:8453"
BASE_USDC_ASSET = "0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913"
EVM_ADDRESS_RE = re.compile(r"^0x[a-fA-F0-9]{40}$")
USER_AGENT = "NeonForge-x402/2.0"


class PayAIFacilitatorClient:
    """Handles x402 v2 payment requirements, /verify, and /settle against PayAI."""

    def __init__(self, config: dict[str, Any]) -> None:
        """Initialize client from node_config.json and optional EVM_PAY_TO env."""
        self.facilitator_url: str = str(config["facilitator_url"]).rstrip("/")
        self.pay_to: str = str(config["pay_to_solana"])
        self.asset_mint: str = str(config["asset_mint"])
        self.network_v1: str = str(config.get("network_v1", "solana"))
        self.network_v2: str = str(config.get("network_v2", "solana:5eykt4UsFv8P8NJdTREpY1vzqKqZKvdp"))
        self.max_timeout: int = int(config.get("max_timeout_seconds", 60))
        self._fee_payer_cache: str | None = None
        raw_evm = (os.environ.get("EVM_PAY_TO") or str(config.get("pay_to_evm") or "")).strip()
        self.pay_to_evm: str | None = raw_evm if EVM_ADDRESS_RE.match(raw_evm) else None

    def _http_json(
        self,
        method: str,
        path: str,
        body: dict[str, Any] | None = None,
        timeout: int = 12,
    ) -> dict[str, Any]:
        """Execute an HTTP JSON request against the PayAI facilitator."""
        url = f"{self.facilitator_url}{path}"
        data = json.dumps(body).encode("utf-8") if body is not None else None
        headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
        if data is not None:
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except (urllib.error.URLError, urllib.error.HTTPError, json.JSONDecodeError) as exc:
            raise RuntimeError(f"Facilitator {method} {path} failed: {exc}") from exc

    def get_solana_fee_payer(self) -> str:
        """Fetch and cache live Solana mainnet feePayer from /supported."""
        if self._fee_payer_cache:
            return self._fee_payer_cache
        try:
            supported = self._http_json("GET", "/supported", timeout=3)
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

    def warm_fee_payer_async(self) -> None:
        """Refresh live feePayer in the background without blocking HTTP responses."""
        if self._fee_payer_cache:
            return
        threading.Thread(target=self.get_solana_fee_payer, daemon=True).start()

    def build_payment_requirements(
        self,
        route: str,
        description: str,
        amount_micro: int,
        base_url: str,
    ) -> list[dict[str, Any]]:
        """Build canonical x402 v2 accepts list (Base USDC first when configured, then Solana USDC)."""
        del route, description, base_url
        accepts: list[dict[str, Any]] = []
        if self.pay_to_evm:
            accepts.append(
                {
                    "scheme": "exact",
                    "network": BASE_MAINNET_NETWORK,
                    "amount": str(amount_micro),
                    "asset": BASE_USDC_ASSET,
                    "payTo": self.pay_to_evm,
                    "maxTimeoutSeconds": self.max_timeout,
                    "extra": {"name": "USD Coin", "version": "2", "assetTransferMethod": "eip3009"},
                }
            )
        accepts.append(
            {
                "scheme": "exact",
                "network": self.network_v2,
                "amount": str(amount_micro),
                "asset": self.asset_mint,
                "payTo": self.pay_to,
                "maxTimeoutSeconds": self.max_timeout,
                "extra": {"feePayer": self._fee_payer_cache or DEFAULT_SOLANA_FEE_PAYER},
            }
        )
        return accepts

    def _bazaar_extension(
        self,
        route: str,
        method: str,
        input_field: str,
        field_desc: str,
        sample: str,
        example_output: dict[str, Any] | None,
        required_field: bool = True,
    ) -> dict[str, Any]:
        """Build Bazaar discovery extension matching @agentcash/discovery extractSchemas2."""
        if method.upper() == "GET":
            info_input: dict[str, Any] = {"type": "http", "method": "GET", "queryParams": {input_field: sample}}
            input_key = "queryParams"
        else:
            info_input = {"type": "http", "method": "POST", "bodyType": "json", "body": {input_field: sample}}
            input_key = "body"
        input_prop: dict[str, Any] = {"type": "object", "properties": {input_field: {"type": "string", "description": field_desc}}}
        if required_field:
            input_prop["required"] = [input_field]
        output_ex = example_output or {"ok": True, "route": route, "data": {}}
        return {
            "info": {"input": info_input, "output": {"type": "json", "example": output_ex}},
            "schema": {
                "$schema": "https://json-schema.org/draft/2020-12/schema",
                "type": "object",
                "required": ["input", "output"],
                "properties": {
                    "input": {"type": "object", "properties": {input_key: input_prop}},
                    "output": {
                        "type": "object",
                        "properties": {
                            "example": {
                                "type": "object",
                                "properties": {"ok": {"type": "boolean"}, "route": {"type": "string"}, "data": {"type": "object"}},
                            }
                        },
                    },
                },
            },
        }

    def build_402_response(
        self,
        route: str,
        description: str,
        amount_micro: int,
        base_url: str,
        method: str = "POST",
        input_field: str = "url",
        field_desc: str = "",
        sample: str = "",
        example_output: dict[str, Any] | None = None,
        required_field: bool = True,
    ) -> tuple[dict[str, Any], str]:
        """Return (x402 v2 402 JSON body with Bazaar extension, base64 PAYMENT-REQUIRED header)."""
        accepts = self.build_payment_requirements(route, description, amount_micro, base_url)
        ext = self._bazaar_extension(route, method, input_field, field_desc, sample, example_output, required_field=required_field)
        payload = {
            "x402Version": 2,
            "error": "Payment Required",
            "resource": {"url": f"{base_url.rstrip('/')}{route}", "description": description, "mimeType": "application/json"},
            "accepts": accepts,
            "extensions": {"bazaar": ext},
        }
        encoded = base64.b64encode(json.dumps(payload, separators=(",", ":")).encode("utf-8")).decode("ascii")
        return payload, encoded

    def decode_payment_header(self, payment_header_b64: str) -> dict[str, Any]:
        """Decode a base64-encoded PAYMENT-SIGNATURE / X-PAYMENT header."""
        try:
            raw = base64.b64decode(payment_header_b64.strip(), validate=True)
            parsed = json.loads(raw.decode("utf-8"))
        except Exception as exc:
            raise ValueError(f"Malformed base64 JSON payment header: {exc}") from exc
        if not isinstance(parsed, dict):
            raise ValueError("Payment header payload must decode to a JSON object.")
        return parsed

    def select_matching_requirement(self, payment_header_b64: str, accepts: list[dict[str, Any]]) -> dict[str, Any]:
        """Match decoded payment payload network (including v1 aliases) against accepts."""
        payload = self.decode_payment_header(payment_header_b64)
        accepted = payload.get("accepted") if isinstance(payload.get("accepted"), dict) else {}
        net = accepted.get("network") or payload.get("network")
        if not net:
            return accepts[0]
        aliases = {self.network_v1: self.network_v2, "base": BASE_MAINNET_NETWORK}
        normalized = aliases.get(str(net), str(net))
        for item in accepts:
            if item.get("network") == normalized:
                return item
        raise ValueError(f"Unsupported payment network: {net}")

    def verify_payment(self, payment_header_b64: str, requirement: dict[str, Any]) -> dict[str, Any]:
        """Call PayAI facilitator /verify endpoint."""
        payment_payload = self.decode_payment_header(payment_header_b64)
        body = {
            "x402Version": int(payment_payload.get("x402Version", 2)),
            "paymentPayload": payment_payload,
            "paymentRequirements": requirement,
        }
        return self._http_json("POST", "/verify", body)

    def settle_payment(self, payment_header_b64: str, requirement: dict[str, Any]) -> dict[str, Any]:
        """Call PayAI facilitator /settle endpoint."""
        payment_payload = self.decode_payment_header(payment_header_b64)
        body = {
            "x402Version": int(payment_payload.get("x402Version", 2)),
            "paymentPayload": payment_payload,
            "paymentRequirements": requirement,
        }
        return self._http_json("POST", "/settle", body)
