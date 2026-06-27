"""Image trust policy for locally cached ACG images.

The selector deliberately stays small: upstream services still fetch and cache
images, while this layer attaches the confidence metadata that the bot can use
to decide whether an image is safe to send.
"""

from __future__ import annotations

from acg_rag_engine.schemas.bangumi import ImageAsset


class ImageSelector:
    """Attach and enforce confidence metadata for selected images."""

    MIN_SEND_CONFIDENCE = 0.65

    @classmethod
    def trusted(cls, asset: ImageAsset | None, confidence: float, reason: str) -> ImageAsset | None:
        if asset is None:
            return None
        confidence = max(0.0, min(1.0, confidence))
        if confidence < cls.MIN_SEND_CONFIDENCE:
            return None
        return asset.model_copy(update={"confidence": confidence, "reason": reason})

    @classmethod
    def bangumi_subject(cls, asset: ImageAsset | None) -> ImageAsset | None:
        return cls.trusted(asset, 0.95, "bangumi_subject_cover")

    @classmethod
    def bangumi_character(cls, asset: ImageAsset | None) -> ImageAsset | None:
        return cls.trusted(asset, 0.90, "bangumi_character_image")

    @classmethod
    def moegirl_subject(cls, asset: ImageAsset | None) -> ImageAsset | None:
        return cls.trusted(asset, 0.82, "moegirl_subject_lead_image")

    @classmethod
    def moegirl_character_verified(cls, asset: ImageAsset | None, *, exact_title: bool) -> ImageAsset | None:
        confidence = 0.86 if exact_title else 0.74
        reason = "moegirl_character_verified_exact_page" if exact_title else "moegirl_character_verified_search"
        return cls.trusted(asset, confidence, reason)
