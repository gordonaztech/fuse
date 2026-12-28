"""sr25519 signature check for partner entries. The keypair library is imported only when a signature is checked,
so scoring and its tests run without it."""
from __future__ import annotations


def _keypair_cls():
    try:
        from bittensor_wallet import Keypair
        return Keypair
    except ImportError:
        pass
    try:
        from substrateinterface import Keypair
        return Keypair
    except ImportError:
        raise RuntimeError('no sr25519 library: pip install "bittensor-wallet>=4.0,<5"') from None


def available() -> bool:
    try:
        _keypair_cls()
        return True
    except RuntimeError:
        return False


def verify(hotkey: str, message: str, sig_hex: str) -> bool:
    """True if sig_hex is the hotkey's signature over the text, plain or in the <Bytes>...</Bytes> wrapper that
    browser wallets add. Any malformed input is False."""
    Keypair = _keypair_cls()
    try:
        s = sig_hex[2:] if sig_hex.startswith(("0x", "0X")) else sig_hex
        sig = bytes.fromhex(s)
        if len(sig) != 64:
            return False
        kp = Keypair(ss58_address=hotkey)
        raw = message.encode("utf-8")
        return any(bool(kp.verify(m, sig)) for m in (raw, b"<Bytes>" + raw + b"</Bytes>"))
    except Exception:
        return False
