"""Stage 4 placeholder.

Latent memory starts only after the text diffusion model beats the matched
autoregressive baseline on consolidation and editing. Until then this module
does not train, encode, or decode anything.
"""


class LatentMemoryModel:
    def __init__(self) -> None:
        raise RuntimeError(
            "Stage 4 is closed. Run text consolidation and editing first, "
            "and open latent memory only if those gains hold."
        )
