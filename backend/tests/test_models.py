# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Leo Song
"""Which model is used when, without contacting any provider."""
import pytest

from app.services import llm_service, usage_tracker


def test_no_default_is_a_model_its_vendor_has_withdrawn():
    withdrawn = {
        "gpt-4o", "gpt-4o-mini", "gemini-2.5-flash", "gemini-3.1-flash-image-preview",
        "qwen-plus", "qwen-vl-plus", "glm-4-flash", "glm-4v-flash", "abab6.5s-chat",
    }
    used = {*llm_service.DEFAULT_TEXT_MODELS.values(), *llm_service.DEFAULT_VISION_MODELS.values()}
    assert not used & withdrawn


def test_cost_uses_the_price_of_the_model_that_answered():
    call = usage_tracker.LLMCall("ocr", "gemini-3.5-flash-lite", 1_000_000, 1_000_000)
    assert call.cost == pytest.approx(2.80)
