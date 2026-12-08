"""Live & validation unit tests for DeFiLlama TVL and EVM gas oracle analyzers."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

LAB_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(LAB_ROOT / "src"))

from analyzer_defi import get_defi_protocol_tvl, get_evm_gas_oracle


class TestDefiAndEvmOracle(unittest.TestCase):
    """Verify DeFiLlama TVL and public EVM EIP-1559 fee history analyzers."""

    def test_defi_protocol_tvl_live_and_validation(self) -> None:
        res = get_defi_protocol_tvl("aave", "Ethereum")
        self.assertEqual(res["source"], "defillama")
        self.assertEqual(res["slug"], "aave")
        self.assertGreater(res["total_tvl_usd"], 1_000_000)
        self.assertEqual(res["selected_chain"], "Ethereum")
        self.assertGreater(res["selected_chain_tvl_usd"] or 0.0, 1_000_000)
        self.assertGreater(res["chain_count"], 5)

        with self.assertRaises(ValueError):
            get_defi_protocol_tvl("invalid slug!!")
        with self.assertRaises(ValueError):
            get_defi_protocol_tvl("definitely-not-a-real-protocol-xyz-999")

    def test_evm_gas_oracle_live_and_validation(self) -> None:
        base_gas = get_evm_gas_oracle("base")
        self.assertEqual(base_gas["chain"], "base")
        self.assertGreater(base_gas["latest_block"], 0)
        self.assertGreaterEqual(base_gas["base_fee_gwei"], 0.0)
        self.assertIn(base_gas["congestion_verdict"], {"LOW", "NORMAL", "ELEVATED"})
        self.assertIn("standard", base_gas["priority_fee_gwei"])

        eth_gas = get_evm_gas_oracle("eth")
        self.assertEqual(eth_gas["chain"], "ethereum")
        self.assertGreater(eth_gas["base_fee_gwei"], 0.0)

        with self.assertRaises(ValueError):
            get_evm_gas_oracle("solana")


if __name__ == "__main__":
    unittest.main()
