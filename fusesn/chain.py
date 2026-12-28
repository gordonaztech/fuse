"""Chain access behind one small interface.

BtcliChain shells out to btcli (it ships inside the bittensor package). It reads the metagraph and calls
`weights set`, signing with the HOTKEY only. Nothing here imports bittensor, so the package and its tests
run without it. FileChain and MockChain never reach the chain at all.

NOT YET RUN AGAINST THE CHAIN from this repository: the two btcli calls are copied from the previous SN47
validator, where they worked with btcli 11.3.2. Check them with --dry-run before going live.
"""
from __future__ import annotations

import json
import logging
import subprocess
from dataclasses import dataclass, field

log = logging.getLogger("fuse.chain")
RAO = 1e9      # the chain counts alpha in units of one billionth


@dataclass
class Snapshot:
    block: int
    hotkeys: list[str]                # index = UID
    owner_hotkey: str = ""
    alpha_stake: list[float] = field(default_factory=list)    # index = UID, alpha staked on the hotkey. Empty = not read

    def stake_of(self) -> dict[str, float] | None:
        """hotkey -> alpha staked on it, or None if the stakes were not read."""
        if len(self.alpha_stake) != len(self.hotkeys):
            return None
        return {h: float(s) for h, s in zip(self.hotkeys, self.alpha_stake) if h}

    def uid_of(self) -> dict[str, int]:
        return {h: u for u, h in enumerate(self.hotkeys) if h}


class BtcliChain:
    def __init__(self, netuid: int = 47, btcli: str = "btcli", network: str = "finney", wallet: str | None = None,
                 hotkey: str | None = None, wallet_path: str | None = None, dry_run: bool = False):
        self.netuid, self.btcli, self.network = netuid, btcli, network
        self.wallet, self.hotkey, self.wallet_path, self.dry_run = wallet, hotkey, wallet_path, dry_run

    def _run(self, args: list[str], timeout: int = 120) -> subprocess.CompletedProcess:
        return subprocess.run([self.btcli, *args], capture_output=True, text=True, timeout=timeout)

    def snapshot(self) -> Snapshot:
        """Read-only: the metagraph as JSON."""
        r = self._run(["--json", "subnets", "metagraph", str(self.netuid), "--network", self.network])
        if r.returncode != 0:
            raise RuntimeError(f"metagraph read failed: {r.stderr.strip()[:300]}")
        d = json.loads(r.stdout)
        return Snapshot(block=int(d["block"]), hotkeys=list(d["hotkeys"]), owner_hotkey=d.get("owner_hotkey", "") or "",
                        alpha_stake=[int(x) / RAO for x in d.get("alpha_stake") or []])

    def weights_args(self, uids: list[int], weights: list[int]) -> list[str]:
        """Weights go as plain decimal fractions that sum to 1. The burn-only case is `--uids 0 --weights 1`."""
        total = float(sum(weights)) or 1.0
        pairs = [(u, ("%.8f" % (w / total)).rstrip("0").rstrip(".")) for u, w in zip(uids, weights)]
        pairs = [(u, f) for u, f in pairs if f not in ("", "0")]
        args = ["weights", "set", "--netuid", str(self.netuid), "--uids", ",".join(str(u) for u, _ in pairs),
                "--weights", ",".join(f for _, f in pairs), "--network", self.network, "--yes"]
        if self.wallet:
            args += ["--wallet", self.wallet]
        if self.hotkey:
            args += ["--wallet-hotkey", self.hotkey]
        if self.wallet_path:
            args += ["--wallet-path", self.wallet_path]
        return args

    def set_weights(self, uids: list[int], weights: list[int]) -> tuple[bool, str]:
        if not uids:
            return False, "no weights to set"
        args = self.weights_args(uids, weights)
        if self.dry_run:   # print what would run; never call btcli
            msg = "dry run, would run: " + " ".join([self.btcli, *args])
            log.info(msg)
            return True, msg
        r = self._run(args, timeout=300)
        return r.returncode == 0, (r.stdout + r.stderr).strip()[-800:]


class FileChain:
    """A metagraph from a JSON file: {"block": 1, "owner_hotkey": "5...", "hotkeys": ["5...", ...], "alpha_stake": [...]}
    (index = UID; alpha_stake is optional and in the chain's units, as btcli prints it).
    For dry runs and replays with no chain access. It never sets weights."""

    def __init__(self, path: str):
        self.path = path

    def snapshot(self) -> Snapshot:
        with open(self.path) as f:
            d = json.load(f)
        return Snapshot(block=int(d.get("block", 0)), hotkeys=list(d["hotkeys"]), owner_hotkey=d.get("owner_hotkey", "") or "",
                        alpha_stake=[int(x) / RAO for x in d.get("alpha_stake") or []])

    def set_weights(self, uids, weights):
        return True, "dry run (metagraph from a file): nothing sent"


@dataclass
class MockChain:
    hotkeys: list[str] = field(default_factory=list)
    block: int = 1_000
    owner_hotkey: str = ""
    set_calls: list[tuple[list[int], list[int]]] = field(default_factory=list)
    alpha_stake: list[float] = field(default_factory=list)

    def snapshot(self) -> Snapshot:
        return Snapshot(block=self.block, hotkeys=list(self.hotkeys), owner_hotkey=self.owner_hotkey, alpha_stake=list(self.alpha_stake))

    def set_weights(self, uids, weights):
        self.set_calls.append((list(uids), list(weights)))
        return True, "mock"
