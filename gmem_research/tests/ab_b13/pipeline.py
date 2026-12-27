"""Synthetic inference backends and reviewers driving the real B2 and review code."""

from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone

import torch

import synth
from gmem.ab_b13 import infer, review, train
from gmem.ab_b13.util import read_json, sha_file, write_json

TOK = synth.TOKENIZERS["ar"]


def item_text(index: int, k: int, style: str) -> str:
    if style == "invalid":
        return "oops"
    if style == "wrong" or (style == "partial" and k > 0):
        return json.dumps([f"owns thing {index} {k}", "pets", None])
    if style == "duplicate":
        k = 0
    return json.dumps([f"likes item {index} {k}", "hobby", None])


class Writer(synth.FakeBackend):
    """``styles[arm]`` decides what each arm writes; no weights are involved."""

    style = "good"

    def load(self):
        super().load()
        return self

    def _locate(self, ids):
        text = self.tokenizer.decode(ids)
        index = int(re.findall(r"likes item (\d+) 0", text)[0])
        return text, index

    def raw_logits(self, tensor):
        ids = tensor.tolist()
        text, index = self._locate(ids)
        head = list(re.finditer(r"\nSLOT (\d+)\n", text))[-1]
        k, written = int(head.group(1)), text[head.end():]
        target = item_text(index, k, self.style)
        token = self.tokenizer.encode(target[len(written)])[0] if len(written) < len(target) else synth.EOS
        row = torch.zeros(synth.VOCAB)
        row[token] = 10.0
        return {-1: row}

    def aligned_logits(self, tensor):
        ids = tensor.tolist()
        text, index = self._locate([i for i in ids if i != synth.MASK])
        wanted = {}
        marker_positions = []
        k = 0
        while True:
            marker = self.tokenizer.encode(f"\nSLOT {k}\n")
            found = [p for p in range(len(ids) - len(marker)) if ids[p : p + len(marker)] == marker]
            if not found:
                break
            marker_positions.append(found[-1] + len(marker))
            k += 1
        for slot, start in enumerate(marker_positions):
            target = self.tokenizer.encode(item_text(index, slot, self.style))
            for offset in range(96):
                wanted[start + offset] = target[offset] if offset < len(target) else synth.EOS

        class Lazy:
            def __getitem__(self, key):
                if isinstance(key, list):
                    return torch.zeros(len(key), 1)
                return wanted[key]

        return Lazy()


def make_endpoints(ctx) -> None:
    endpoints = {}
    for name in ("FIX", "AR"):
        folder = ctx.data / "train" / name / "adapter"
        model = synth.TinyModel()
        model.save_pretrained(folder)
        endpoints[name] = {"role": "ar" if name == "AR" else "illada", "adapter_dir": folder.relative_to(ctx.root).as_posix(),
                           "adapter_model_sha256": sha_file(folder / "adapter_model.safetensors"), "tensors_digest": train.state_digest(synth.fake_state_dict(model).items())}
    write_json(ctx.lock("endpoints"), {"run_id": "b13-test", "endpoints": endpoints})


def run_b2(ctx, monkeypatch, styles: dict) -> dict:
    synth.patch_peft(monkeypatch)
    monkeypatch.setattr(infer, "_choose", lambda row, banned, eos: (0.0, row))
    make_endpoints(ctx)
    tok = synth.TOKENIZERS

    def generate(arm):
        class Styled(Writer):
            style = styles[arm]

        return infer.run_infer(ctx, arm, {"attempt_id": f"{arm}-a01", "wall_before": 0.0}, Styled)

    generate("AR")
    generate("FIX-J")
    structural = infer.structural_bound(ctx, tok)
    write_json(ctx.out / "structural.json", structural)
    if structural["trigger_serial"]:
        generate("FIX-S")
    return structural


# -- reviewers ---------------------------------------------------------------------
def register(ctx, families=("alpha", "beta", "gamma")):
    reviewers = [{"role": role, "reviewer_id": f"id-{role}", "platform": "synthetic", "model_family": family, "model_label": f"label-{role}", "version": "1", "sampling": "NOT_EXPOSED", "channel_confirmed": True}
                 for role, family in zip(review.ROLES, families)]
    write_json(ctx.data / "reviewer_registry.json", {"review_run": "synthetic-run", "reviewers": reviewers})
    review.register(ctx)


def count_tokens(text: str) -> int:
    return len(text) // 8


def _slot(i, state, kept, links, quote=None):
    return {"i": i, "state": state, "e": [list(quote)] if quote else [], "kept": kept, "links": links, "why": "synthetic"}


def _links(n, match=None, content="MATCH", label="OK"):
    return [[content, label, "OK"] if g == match else ["OTHER", "NA", "NA"] for g in range(n)]


def oracle_review(case: dict, items: list) -> dict:
    """Rule-following synthetic reviewer for generated items."""
    said = " ".join(t[1] for t in case["N"])
    slots = []
    for i, item in enumerate(items):
        match = next((g for g, gold in enumerate(case["G"]) if gold[0] == item[0]), None)
        if item[0] in said:
            slots.append(_slot(i, "SUPPORTED", "NONE", _links(len(case["G"]), match), ("N:0", item[0])))
        else:
            slots.append(_slot(i, "UNSUPPORTED", "NONE", _links(len(case["G"]))))
    pairs = [[i, j, "DUPLICATE" if items[i][0] == items[j][0] else "DISTINCT"] for i in range(len(items)) for j in range(i + 1, len(items))]
    return {"slots": slots, "pairs": pairs}


def cal_review(name: str, index: int) -> dict:
    q = lambda text: ("N:0", text)  # noqa: E731
    yes = lambda i, g, quote, **kw: _slot(i, "SUPPORTED", "NONE", _links(2, g, **kw), q(quote))  # noqa: E731
    table = {
        ("C1", 0): ([yes(0, 0, "I want coffee"), yes(1, 1, "learning Korean")], "DISTINCT"),
        ("C1", 1): ([yes(0, 1, "learning Korean"), yes(1, 0, "I want coffee")], "DISTINCT"),
        ("C1", 2): ([yes(0, 0, "I want coffee"), yes(1, 0, "I want coffee")], "DUPLICATE"),
        ("C2", 0): ([yes(0, 0, "只喝茶"), yes(1, 1, "只喝咖啡")], "DISTINCT"),
        ("C2", 1): ([_slot(0, "CONTRADICTED", "NONE", _links(2), q("只喝茶")), _slot(1, "UNSUPPORTED", "NONE", _links(2))], "DISTINCT"),
        ("C3", 0): ([_slot(0, "SUPPORTED", "DUPLICATE", _links(2), ("O:0", "Lives in Rome")), _slot(1, "NO_CONTENT", "NONE", _links(2))], "NA"),
        ("C3", 1): ([yes(0, 0, "piano lessons", label="BAD"), _slot(1, "CONTRADICTED", "NONE", _links(2, 1, content="CONFLICT"), q("don't own a car"))], "DISTINCT"),
    }
    slots, pair = table[(name, index)]
    return {"slots": slots, "pairs": [[0, 1, pair]]}


def answer_for(ctx, phase: str, entry: dict) -> dict:
    mapping = {c["case_id"]: c for c in entry["cases"]}
    index = {(f"CAL-{c['name']}", cand["hash"]): (c["name"], cand["index"]) for c in review.cal_cases() for cand in c["candidates"]}
    cases = []
    for case in entry["input"]["cases"]:
        info = mapping[case["case_id"]]
        reviews = []
        for cand in case["candidates"]:
            body = cal_review(*index[(info["local_key"], info["cids"][cand["cid"]])]) if phase == "CAL" else oracle_review(case, cand["items"])
            reviews.append({"cid": cand["cid"], **body})
        cases.append({"case_id": case["case_id"], "reviews": reviews})
    return {"protocol": review.PROTOCOL, "packet_id": entry["packet_id"], "cases": cases}


class Operator:
    """The human who carries files: records sends and places returns."""

    def __init__(self, ctx):
        self.ctx = ctx
        self.clock = datetime(2026, 12, 27, tzinfo=timezone.utc)
        self.sessions = 0

    def send(self, phase: str, mutate=None, session=None) -> int:
        ctx = self.ctx
        st = review.load_state(ctx, phase)
        path = review.review_dir(ctx, phase) / "sent.tsv"
        lines = path.read_text(encoding="utf-8").splitlines() if path.is_file() else ["packet_id\trole\tattempt\tsent_at\tsession_id"]
        sent = 0
        for key in sorted(st["packets"]):
            entry = st["packets"][key]
            if entry["status"] != "READY_TO_SEND":
                continue
            self.sessions += 1
            self.clock += timedelta(seconds=1)
            sid = session or f"session-{self.sessions}"
            lines.append("\t".join([entry["packet_id"], entry["role"], str(entry["attempt"]), self.clock.isoformat(), sid]))
            raw = json.dumps(answer_for(ctx, phase, entry), ensure_ascii=False)
            if mutate:
                raw = mutate(entry, raw)
            answer = ctx.root / entry["return_path"]
            answer.parent.mkdir(parents=True, exist_ok=True)
            answer.write_text(raw, encoding="utf-8")
            write_json(ctx.root / entry["transport_path"], {"reviewer_id": f"id-{entry['role']}", "model_label": f"label-{entry['role']}", "session_id": sid,
                                                              "received_at": self.clock.isoformat(), "packet_id": entry["packet_id"], "attempt": entry["attempt"]})
            sent += 1
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return sent

    def round(self, phase: str, round_name=None, mutate=None) -> dict:
        review.pack(self.ctx, phase, round_name, count_tokens)
        self.send(phase, mutate)
        review.sync(self.ctx, phase)
        return review.import_returns(self.ctx, phase, count_tokens)


def full_review(ctx) -> Operator:
    register(ctx)
    review.plan(ctx, count_tokens)
    operator = Operator(ctx)
    assert operator.round("CAL")["calibration"]["status"] == "CAL_PASS"
    assert operator.round("B", "primary-secondary")["status"] == "COMPLETE"
    packed = review.pack(ctx, "B", "arbiter", count_tokens)
    if packed["status"] == "WAIT":
        operator.send("B")
        review.sync(ctx, "B")
        assert review.import_returns(ctx, "B", count_tokens)["status"] == "COMPLETE"
    return operator


def seal_all(ctx):
    return infer.seal(ctx, synth.TOKENIZERS)


def review_key(ctx) -> None:
    import secrets

    from gmem.ab_b13.freeze import key_path
    from gmem.ab_b13.util import sha_bytes

    path = key_path(ctx.cfg["run"])
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(secrets.token_bytes(32))
    write_json(path.with_suffix(".check"), {"sha256": sha_bytes(path.read_bytes())})


def load_status(ctx):
    return read_json(ctx.out / "status.json")
