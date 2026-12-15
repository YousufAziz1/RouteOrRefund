"""Offline logic tests mirroring the contract's deterministic rules.

The contract itself runs on GenLayer Studionet; these tests pin the pure
rules that must not drift: canonical-JSON evidence hashing, the
flags -> verdict/refund derivation, and the presence of the party
authentication guards in the contract source.
"""
import hashlib
import json
import pathlib

CONTRACT = pathlib.Path(__file__).parent.parent / "contracts" / "route_mandate_court.py"


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"))


def derive(flags):
    failed = sum(1 for v in flags.values() if not v)
    return {0: ("COMPLIANT", 0), 1: ("PARTIAL_BREACH", 50),
            2: ("PARTIAL_BREACH", 75)}.get(failed, ("BREACH", 100))


def test_evidence_hash_is_order_independent_and_field_sensitive():
    a = {"tool": "across", "to_amount": "99700000", "source": "LI.FI"}
    b = {"source": "LI.FI", "to_amount": "99700000", "tool": "across"}
    ha = hashlib.sha256(canonical(a).encode()).hexdigest()
    hb = hashlib.sha256(canonical(b).encode()).hexdigest()
    assert ha == hb
    b["to_amount"] = "99000000"
    assert hashlib.sha256(canonical(b).encode()).hexdigest() != ha


def test_verdict_derivation():
    ok = {"cost_ok": True, "eta_ok": True, "output_ok": True, "route_ok": True}
    assert derive(ok) == ("COMPLIANT", 0)
    assert derive({**ok, "cost_ok": False}) == ("PARTIAL_BREACH", 50)
    assert derive({**ok, "cost_ok": False, "eta_ok": False}) == ("PARTIAL_BREACH", 75)
    assert derive({k: False for k in ok}) == ("BREACH", 100)
    assert derive({**ok, "cost_ok": False, "eta_ok": False, "output_ok": False}) == ("BREACH", 100)


def test_contract_guards_present():
    src = CONTRACT.read_text()
    for needle in [
        "gl.public.write.payable",               # real escrow
        "cases cannot be overwritten",           # no case hijack
        "only the named executor can submit a claim",
        "only the principal can dispute",
        "only principal or executor can adjudicate",
        "gl.eq_principle.prompt_comparative",    # validator agreement
        "emit_transfer",                          # escrow actually moves
        "evidence_hash",                          # hash-bound LI.FI evidence
    ]:
        assert needle in src, needle
