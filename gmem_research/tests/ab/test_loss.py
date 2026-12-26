"""§3.2 item 4: what reaches the model, same-position CE, and where gradients land."""

from __future__ import annotations

import math

import pytest
import torch

from cases import FIXED_DRAWS, FIXED_EXAMPLE, MASK, CFG, FakeRNG
from gmem.ab.noise import apply_dlm_noise_fixed
from gmem.experiment.h_explore_loss import example_loss

VOCAB = 100


class Out:
    def __init__(self, hidden):
        self.hidden_states = (hidden,)
        self.logits = None


class Fake(torch.nn.Module):
    """hidden[p] are the logits of position p (identity output head)."""

    def __init__(self, logits):
        super().__init__()
        self.table = torch.nn.Parameter(logits)
        self.seen = None

    def get_output_embeddings(self):
        return torch.nn.Identity()

    def forward(self, input_ids, output_hidden_states=True, use_cache=False):
        self.seen = input_ids[0].tolist()
        return Out(self.table.unsqueeze(0))


def predicts(tokens):
    logits = torch.zeros(len(tokens), VOCAB)
    for p, token in enumerate(tokens):
        logits[p, token] = 20.0
    return logits


@pytest.fixture
def noisy():
    return apply_dlm_noise_fixed(FIXED_EXAMPLE, MASK, FakeRNG(FIXED_DRAWS), CFG)


def test_model_receives_exactly_the_fixed_ids(noisy):
    model = Fake(predicts(FIXED_EXAMPLE["truth"]))
    _loss, meta = example_loss(model, FIXED_EXAMPLE, "illada", noisy)
    assert model.seen == noisy["ids"] == [80, 5, 11, 2, 2, 2, 81, 20, 5, 2, 2, 2]
    assert meta["n_loss_positions"] == 2


def test_same_position_alignment_and_shifted_negatives(noisy):
    truth = FIXED_EXAMPLE["truth"]
    aligned, _ = example_loss(Fake(predicts(truth)), FIXED_EXAMPLE, "illada", noisy)
    assert aligned.item() < 1e-6
    for shifted in (truth[1:] + truth[:1], truth[-1:] + truth[:-1]):
        wrong, _ = example_loss(Fake(predicts(shifted)), FIXED_EXAMPLE, "illada", noisy)
        assert wrong.item() > 1.0


def test_inactive_logits_do_not_change_ce(noisy):
    logits = torch.randn(len(noisy["ids"]), VOCAB, generator=torch.Generator().manual_seed(0))
    base, _ = example_loss(Fake(logits.clone()), FIXED_EXAMPLE, "illada", noisy)
    other = logits.clone()
    for p, flag in enumerate(noisy["active"]):
        if not flag:
            other[p] += torch.randn(VOCAB, generator=torch.Generator().manual_seed(p + 1))
    again, _ = example_loss(Fake(other), FIXED_EXAMPLE, "illada", noisy)
    assert torch.equal(base, again)


def test_gradient_reaches_only_active_logit_rows(noisy):
    model = Fake(torch.randn(len(noisy["ids"]), VOCAB, generator=torch.Generator().manual_seed(1)))
    loss, _ = example_loss(model, FIXED_EXAMPLE, "illada", noisy)
    loss.backward()
    rows = [p for p in range(len(noisy["ids"])) if model.table.grad[p].abs().sum() > 0]
    assert rows == [p for p, flag in enumerate(noisy["active"]) if flag]


def test_tail_weighted_ce_by_hand():
    active = [False] * 12
    active[1] = active[4] = True  # one content token (weight 1), one tail EOS (weight 0.05)
    noisy = {"ids": list(FIXED_EXAMPLE["ids"]), "active": active}
    logits = torch.zeros(12, VOCAB)
    logits[1, 10] = 1.0
    logits[4, 2] = 3.0
    loss, _ = example_loss(Fake(logits), FIXED_EXAMPLE, "illada", noisy)
    ce_content = math.log(math.e + VOCAB - 1) - 1.0
    ce_tail = math.log(math.exp(3.0) + VOCAB - 1) - 3.0
    expected = (ce_content * 1.0 + ce_tail * 0.05) / 1.05
    assert abs(loss.item() - expected) <= 1e-6 * max(1.0, expected)
