# v0.4.0
# { "Depends": "py-genlayer:kzybg95x1gn21dw72m7hyg0maaap04n4nx55j9yt6fkdqxtz6bz0" }
"""
RouteOrRefund — Internet Court x LI.FI x GenLayer.

A principal agent hires a router/executor agent under a natural-language
mandate (e.g. "move 100 USDC Base -> Arbitrum, cheapest route, total cost
<= 0.5%, ETA <= 10 min, output >= 99.50 USDC"). The executor's fee is held
in this contract as real (testnet) GEN escrow.

LI.FI supplies the route evidence: the executor commits the exact fields of
a real LI.FI quote (tool/bridge, toAmount, toAmountMin, USD costs,
executionDuration). The commitment is hash-bound: the contract stores the
SHA-256 of the canonical JSON of those exact fields, so the evidence judged
later is byte-identical to the evidence committed.

GenLayer decides the money. On adjudicate(), validators independently judge
mandate-vs-evidence with an LLM under gl.eq_principle.prompt_comparative.
Validators must agree on the verdict, the exact refund percentage, and every
per-criterion flag (cost / ETA / output / route); only the free-text reason
may differ. Deterministic contract code then enforces verdict/refund
consistency and transfers the escrow split to the two authenticated parties.
No ruling exists in state until that agreeing consensus commits it.

Party authentication (steward lessons from prior submissions):
- create_case is payable; the caller IS the principal (never a supplied
  string), the executor is named at creation, and an existing case_id can
  never be overwritten by anyone.
- Only the named executor can submit_claim. Only the principal can dispute.
- Only the principal or the executor can trigger adjudicate.

Honest scope: the escrowed asset is Studionet test GEN (the executor fee).
The LI.FI quote is committed as evidence; the underlying cross-chain swap
itself is not executed with real funds by this demo contract.
"""

from genlayer import *
import genlayer as gl
import hashlib
import json
import re

@gl.evm.contract_interface
class _Recipient:
    """Minimal EVM interface to pay GEN out to an EOA (external message,
    executes on finalization). See GenLayer docs: Value Transfers."""

    class View:
        pass

    class Write:
        pass


MAX_TEXT = 2000
MAX_JSON = 4000
REFUND_STEPS = (0, 25, 50, 75, 100)


def _canonical(obj) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"))


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _is_address(value) -> bool:
    return (
        isinstance(value, str)
        and re.fullmatch(r"0x[a-fA-F0-9]{40}", value) is not None
        and value.lower() != "0x" + "0" * 40
    )


def _parse_json_object(raw: str, field: str) -> dict:
    if not isinstance(raw, str) or not raw.strip() or len(raw) > MAX_JSON:
        raise gl.vm.UserError(f"{field} must be a non-empty JSON object string")
    try:
        parsed = json.loads(raw)
    except Exception:
        raise gl.vm.UserError(f"{field} is not valid JSON")
    if not isinstance(parsed, dict) or not parsed:
        raise gl.vm.UserError(f"{field} must be a JSON object")
    return parsed


def _clean_text(value: str, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise gl.vm.UserError(f"{field} must not be empty")
    cleaned = value.strip()
    if len(cleaned) > MAX_TEXT:
        raise gl.vm.UserError(f"{field} exceeds {MAX_TEXT} characters")
    return cleaned


class RouteMandateCourt(gl.contract.Contract):
    owner: str
    case_count: u256
    cases: gl.storage.TreeMap[str, str]
    case_order: gl.storage.DynArray[str]

    def __init__(self):
        self.owner = str(gl.message.sender_address)
        self.case_count = u256(0)

    # ------------------------------------------------------------------ util
    def _load(self, case_id: str) -> dict:
        cid = _clean_text(case_id, "case_id")
        if cid not in self.cases:
            raise gl.vm.UserError(f"Case not found: {cid}")
        return json.loads(self.cases[cid])

    def _save(self, case: dict) -> str:
        serialized = _canonical(case)
        self.cases[case["case_id"]] = serialized
        return serialized

    @staticmethod
    def _sender() -> str:
        return str(gl.message.sender_address)

    # ------------------------------------------------------------- lifecycle
    @gl.public.write.payable
    def create_case(
        self,
        case_id: str,
        executor_address: str,
        mandate_text: str,
        mandate_json: str,
    ) -> str:
        """Principal opens a case and escrows the executor fee (msg value)."""
        cid = _clean_text(case_id, "case_id")
        if cid in self.cases:
            raise gl.vm.UserError("case_id already exists; cases cannot be overwritten")
        if not _is_address(executor_address):
            raise gl.vm.UserError("executor_address must be a non-zero 0x address")
        principal = self._sender()
        if executor_address.lower() == principal.lower():
            raise gl.vm.UserError("executor must differ from principal")
        escrow = int(gl.message.value)
        if escrow <= 0:
            raise gl.vm.UserError("executor fee escrow (msg value) must be > 0")
        mandate = _parse_json_object(mandate_json, "mandate_json")
        for key in (
            "from_chain", "to_chain", "from_token", "to_token",
            "from_amount", "min_to_amount", "max_total_cost_bps",
            "max_eta_seconds",
        ):
            if key not in mandate:
                raise gl.vm.UserError(f"mandate_json missing field: {key}")

        case = {
            "case_id": cid,
            "status": "OPEN",
            "principal": principal,
            "executor": executor_address,
            "mandate_text": _clean_text(mandate_text, "mandate_text"),
            "mandate": mandate,
            "mandate_hash": _sha256(_canonical(mandate)),
            "escrow_wei": str(escrow),
            "claim_text": "",
            "evidence": None,
            "evidence_hash": "",
            "dispute_reason": "",
            "verdict": None,
            "settlement": None,
        }
        self.case_order.append(cid)
        self.case_count = u256(int(self.case_count) + 1)
        return self._save(case)

    @gl.public.write
    def submit_claim(self, case_id: str, claim_text: str, evidence_json: str) -> str:
        """Named executor commits the exact LI.FI quote fields as evidence."""
        case = self._load(case_id)
        if self._sender().lower() != case["executor"].lower():
            raise gl.vm.UserError("only the named executor can submit a claim")
        if case["status"] != "OPEN":
            raise gl.vm.UserError(f"claim requires OPEN case, got {case['status']}")
        evidence = _parse_json_object(evidence_json, "evidence_json")
        for key in (
            "source", "tool", "from_chain_id", "to_chain_id", "from_amount",
            "to_amount", "to_amount_min", "execution_duration_seconds",
            "from_amount_usd", "to_amount_usd", "fetched_at",
        ):
            if key not in evidence:
                raise gl.vm.UserError(f"evidence_json missing field: {key}")
        if str(evidence["source"]).lower() != "li.fi":
            raise gl.vm.UserError("evidence source must be LI.FI")

        case["claim_text"] = _clean_text(claim_text, "claim_text")
        case["evidence"] = evidence
        # Hash-bind the exact committed quote fields; adjudication judges
        # this committed evidence, never a later substitute.
        case["evidence_hash"] = _sha256(_canonical(evidence))
        case["status"] = "CLAIMED"
        return self._save(case)

    @gl.public.write
    def dispute(self, case_id: str, reason: str) -> str:
        """Only the principal can dispute a submitted claim."""
        case = self._load(case_id)
        if self._sender().lower() != case["principal"].lower():
            raise gl.vm.UserError("only the principal can dispute")
        if case["status"] != "CLAIMED":
            raise gl.vm.UserError(f"dispute requires CLAIMED case, got {case['status']}")
        case["dispute_reason"] = _clean_text(reason, "reason")
        case["status"] = "DISPUTED"
        return self._save(case)

    @gl.public.write
    def adjudicate(self, case_id: str) -> str:
        """
        GenLayer validators judge mandate-vs-committed-evidence and settle
        the escrow. Callable by principal or executor, from CLAIMED (release
        path) or DISPUTED (breach path). The verdict is written to state
        only as part of this consensus transaction; callers must wait for
        FINALIZED before presenting it as settled.
        """
        case = self._load(case_id)
        sender = self._sender().lower()
        if sender not in (case["principal"].lower(), case["executor"].lower()):
            raise gl.vm.UserError("only principal or executor can adjudicate")
        if case["status"] not in ("CLAIMED", "DISPUTED"):
            raise gl.vm.UserError(
                f"adjudicate requires CLAIMED or DISPUTED case, got {case['status']}"
            )
        if not case["evidence"] or _sha256(_canonical(case["evidence"])) != case["evidence_hash"]:
            raise gl.vm.UserError("committed evidence hash mismatch")

        mandate_text = case["mandate_text"]
        mandate = case["mandate"]
        evidence = case["evidence"]
        claim_text = case["claim_text"]
        dispute_reason = case["dispute_reason"] or "(no dispute filed)"

        def judge() -> str:
            prompt = f"""You are a neutral Internet Court judge for an agent routing mandate.
Decide ONLY from the mandate and the committed LI.FI quote evidence below.
Do not invent numbers. Compute total cost primarily token-denominated
(same-token routes): cost_bps = (from_amount - to_amount_min) / from_amount
* 10000, plus gas_cost_usd / from_amount_usd * 10000 for gas paid separately.
Fees marked included are already reflected in to_amount_min; do not
double-count them. USD price fields can be noisy across chains; the
token-denominated shortfall is authoritative for same-token mandates.

MANDATE (natural language): {mandate_text}
MANDATE (structured): {_canonical(mandate)}
EXECUTOR CLAIM: {claim_text}
PRINCIPAL DISPUTE: {dispute_reason}
COMMITTED LI.FI QUOTE EVIDENCE: {_canonical(evidence)}

Judge each criterion strictly against the mandate:
- cost_ok: total cost (bps) is within max_total_cost_bps
- eta_ok: execution_duration_seconds is within max_eta_seconds
- output_ok: to_amount_min (worst-case output) meets min_to_amount,
  comparing amounts in the same token units/decimals as the mandate
- route_ok: chains and tokens match the mandate and the route/tool is a
  real LI.FI route for that pair (not a different pair or token)

Return ONLY a JSON object, no markdown, with exactly these keys:
{{"cost_ok": bool, "eta_ok": bool, "output_ok": bool, "route_ok": bool,
  "reason": "one or two sentences citing the decisive numbers"}}"""
            last_error = None
            for _attempt in range(2):
                try:
                    raw = gl.nondet.exec_prompt(prompt)
                    cleaned = raw.strip()
                    if cleaned.startswith("```"):
                        cleaned = "\n".join(
                            ln for ln in cleaned.splitlines()
                            if not ln.strip().startswith("```")
                        ).strip()
                    parsed = json.loads(cleaned)
                    flags = {
                        k: bool(parsed[k])
                        for k in ("cost_ok", "eta_ok", "output_ok", "route_ok")
                    }
                    reason = str(parsed.get("reason", ""))[:600]
                    # Deterministic verdict/refund derivation: the model
                    # judges criteria; contract code owns the money math.
                    failed = sum(1 for v in flags.values() if not v)
                    if failed == 0:
                        verdict, refund_percent = "COMPLIANT", 0
                    elif failed == 1:
                        verdict, refund_percent = "PARTIAL_BREACH", 50
                    elif failed == 2:
                        verdict, refund_percent = "PARTIAL_BREACH", 75
                    else:
                        verdict, refund_percent = "BREACH", 100
                    return _canonical({
                        **flags,
                        "verdict": verdict,
                        "refund_percent": refund_percent,
                        "reason": reason,
                    })
                except Exception as exc:  # retry once on malformed model JSON
                    last_error = exc
            raise gl.vm.UserError(f"judge prompt failed: {last_error}")

        principle = (
            "Two rulings are equivalent only if verdict, refund_percent, and "
            "all four boolean flags (cost_ok, eta_ok, output_ok, route_ok) "
            "are identical. The reason wording may differ. Disagree if any "
            "flag, the verdict, or the refund percentage differs."
        )
        agreed = gl.eq_principle.prompt_comparative(judge, principle)
        ruling = json.loads(agreed)

        # Re-verify consistency in deterministic code before moving money.
        flags = [ruling[k] for k in ("cost_ok", "eta_ok", "output_ok", "route_ok")]
        failed = sum(1 for v in flags if not v)
        expected = {0: ("COMPLIANT", 0), 1: ("PARTIAL_BREACH", 50),
                    2: ("PARTIAL_BREACH", 75)}.get(failed, ("BREACH", 100))
        if (ruling["verdict"], int(ruling["refund_percent"])) != expected:
            raise gl.vm.UserError("inconsistent ruling rejected")
        if int(ruling["refund_percent"]) not in REFUND_STEPS:
            raise gl.vm.UserError("refund_percent off the agreed steps")

        escrow = int(case["escrow_wei"])
        refund = escrow * int(ruling["refund_percent"]) // 100
        executor_pay = escrow - refund
        case["verdict"] = ruling
        case["settlement"] = {
            "escrow_wei": str(escrow),
            "refund_to_principal_wei": str(refund),
            "paid_to_executor_wei": str(executor_pay),
        }
        case["status"] = "SETTLED"
        saved = self._save(case)
        if refund > 0:
            _Recipient(Address(case["principal"])).emit_transfer(
                value=u256(refund)
            )
        if executor_pay > 0:
            _Recipient(Address(case["executor"])).emit_transfer(
                value=u256(executor_pay)
            )
        return saved

    # ----------------------------------------------------------------- views
    @gl.public.view
    def get_case(self, case_id: str) -> str:
        cid = case_id.strip()
        if cid not in self.cases:
            return json.dumps({"error": "Case not found", "case_id": cid})
        return self.cases[cid]

    @gl.public.view
    def list_cases(self) -> str:
        return json.dumps([json.loads(self.cases[cid]) for cid in self.case_order])

    @gl.public.view
    def get_stats(self) -> str:
        return json.dumps(
            {"owner": self.owner, "case_count": int(self.case_count)},
            sort_keys=True,
        )
