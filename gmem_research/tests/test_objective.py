import torch

from gmem.models.common import TinyWriter, apply_lora, base_forward, load_lora, lora_state
from gmem.models.objective import masked_ce, normalize_weights, slot_loss_weights


def test_prompt_and_pad_have_no_loss_and_gradient_is_nonzero():
    torch.manual_seed(0)
    logits = torch.randn(2, 6, 5, requires_grad=True)
    targets = torch.randint(0, 5, (2, 6))
    loss_mask = torch.ones(2, 6, dtype=torch.bool)
    loss_mask[:, :2] = False
    loss_mask[1, 4:] = False
    weights = torch.ones(2, 6)
    loss, per_position = masked_ce(logits, targets, loss_mask, weights)
    assert torch.count_nonzero(per_position[:, :2]) == 0
    assert torch.count_nonzero(per_position[1, 4:]) == 0
    loss.backward()
    assert logits.grad.abs().sum().item() > 0


def test_tail_weight_is_capped_and_normalized():
    weights = slot_loss_weights(content_len=2, width=40)
    content, tail = weights[:2], weights[2:]
    assert float(tail.max()) <= 0.05 + 1e-6
    assert float(tail.sum()) <= 0.2 * float(content.sum()) + 1e-5
    normalized = normalize_weights(weights.unsqueeze(0), torch.ones(1, 40, dtype=torch.bool))
    assert torch.allclose(normalized.sum(), torch.tensor(1.0))


def test_lora_is_active_and_reloads(tmp_path):
    del tmp_path
    torch.manual_seed(0)
    inputs = torch.randn(4, 8)
    target = torch.randn(4, 8)
    for _name in ("dream", "qwen"):
        model = TinyWriter()
        apply_lora(model, rank=4, alpha=8, dropout=0.0)
        frozen = {key: value.clone() for key, value in lora_state(model).items() if key.endswith(".base")}
        before = base_forward(lora_state(model), inputs).detach()
        optimizer = torch.optim.SGD((parameter for parameter in model.parameters() if parameter.requires_grad), lr=0.1)
        loss = (model(inputs) - target).pow(2).mean()
        loss.backward()
        optimizer.step()
        model.eval()
        changed = model(inputs).detach()
        assert not torch.allclose(changed, before)
        after = lora_state(model)
        for key, value in frozen.items():
            assert torch.equal(value, after[key])
        fresh = load_lora(TinyWriter(), after, rank=4, alpha=8, dropout=0.0)
        fresh.eval()
        assert torch.allclose(fresh(inputs), changed, atol=1e-5)
