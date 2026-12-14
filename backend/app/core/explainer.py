"""LLM explanation layer with strict numeric verification guardrail.

Non-Negotiable Rule 1:
  - All numbers come from tested code.
  - The LLM only words explanations from supplied `facts` JSON.
  - Reject any LLM reply containing a number not in the supplied `facts`,
    and fall back to the deterministic template.
  - Works seamlessly with no API key or offline.
"""

from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional, Set, Tuple

from app.config import settings
from app.core.decisions import build_template_explanation

# Match numbers in prose (supports commas like 9,216 or 1,00,000 and decimals), excluding SKU codes like P027
_NUM_PATTERN = re.compile(r"(?<![A-Za-z0-9_])(-?\d[\d,]*(?:\.\d+)?)")
_NUMBER_WORD_PATTERN = re.compile(
    r"\b(dozen|hundred|thousand|lakh|lakhs|crore|crores|million)\b",
    re.IGNORECASE,
)


def extract_numbers_from_facts(obj: Any) -> Set[float]:
    """Collect every numeric value present in the supplied facts JSON."""
    nums: Set[float] = set()
    if isinstance(obj, bool):
        return nums
    if isinstance(obj, (int, float)):
        nums.add(float(obj))
        return nums
    if isinstance(obj, dict):
        for v in obj.values():
            nums.update(extract_numbers_from_facts(v))
    elif isinstance(obj, (list, tuple)):
        for item in obj:
            nums.update(extract_numbers_from_facts(item))
    return nums


def extract_numbers_from_text(text: str) -> List[float]:
    """Extract numeric literals from explanation text, ignoring SKU codes like P027."""
    extracted: List[float] = []
    for raw in _NUM_PATTERN.findall(text):
        cleaned = raw.replace(",", "")
        try:
            extracted.append(float(cleaned))
        except ValueError:
            continue
    return extracted


def verify_llm_reply_numbers(reply_text: str, facts: Dict[str, Any]) -> bool:
    """Return True iff every number in reply_text exists in facts (and no fuzzy magnitude words)."""
    if not reply_text or not reply_text.strip():
        return False
    # Strip known identifier/catalog string tokens (e.g. "Amul Taaza Milk 1L Tetra", "P027")
    # so pack descriptors in product names never trigger false numeric mismatches.
    scrubbed = reply_text
    for key in ("product_name", "product_id", "category"):
        val = facts.get(key)
        if isinstance(val, str) and val.strip():
            scrubbed = scrubbed.replace(val, " ")

    if _NUMBER_WORD_PATTERN.search(scrubbed):
        return False
    allowed = extract_numbers_from_facts(facts)
    found = extract_numbers_from_text(scrubbed)
    if not allowed and found:
        return False
    for num in found:
        if not any(abs(num - f) <= 1e-2 for f in allowed):
            return False
    return True


def _call_llm_api(
    facts: Dict[str, Any],
    lang: str = "en",
    client_override: Optional[Any] = None,
) -> Optional[str]:
    """Call configured OpenAI-compatible LLM (NVIDIA NIM) with strict JSON-facts-only prompt."""
    api_key = settings.resolved_llm_api_key
    if client_override is None and not api_key:
        return None

    lang_name = {"en": "English", "hi": "Hindi (Devanagari)", "or": "Odia"}.get(lang, "English")
    system_prompt = (
        "You are StockSaathi's retail inventory advisor. "
        f"Write 1 to 2 concise sentences in {lang_name} explaining the inventory decision using ONLY "
        "the numbers provided in the JSON facts. Never invent, round differently, estimate, or "
        "calculate new numbers. Write all quantities and amounts as digits copied directly from facts, "
        "and never use number words like hundred, thousand, lakh, crore, or dozen."
    )
    user_prompt = f"Facts JSON:\n{json.dumps(facts, ensure_ascii=False)}"

    try:
        if client_override is not None:
            client = client_override
        else:
            from openai import OpenAI

            client = OpenAI(
                base_url=settings.llm_base_url,
                api_key=api_key,
                timeout=settings.llm_timeout_seconds,
            )

        completion = client.chat.completions.create(
            model=settings.llm_model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0.2,
            top_p=0.9,
            max_tokens=220,
            extra_body={"chat_template_kwargs": {"enable_thinking": settings.llm_enable_thinking}},
        )
        content = completion.choices[0].message.content if completion.choices else None
        return content.strip() if content else None
    except Exception:
        return None


def generate_verified_explanation(
    facts: Dict[str, Any],
    *,
    is_unknown_product: bool = False,
    use_llm: bool = False,
    lang: str = "en",
    client_override: Optional[Any] = None,
) -> Tuple[str, str]:
    """Return (explanation_text, source) where source is 'llm' or 'template'."""
    fallback = build_template_explanation(
        facts, is_unknown_product=is_unknown_product, lang=lang
    )
    if not use_llm:
        return fallback, "template"

    reply = _call_llm_api(facts, lang=lang, client_override=client_override)
    if reply and verify_llm_reply_numbers(reply, facts):
        return reply, "llm"

    return fallback, "template"
