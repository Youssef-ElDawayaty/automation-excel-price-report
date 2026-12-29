from dataclasses import dataclass
from unicodedata import name

from bidi.algorithm import (
    apply_mirroring,
    explicit_embed_and_overrides,
    get_empty_storage,
    get_embedding_levels,
    reorder_resolved_levels,
    resolve_implicit_levels,
    resolve_neutral_types,
    resolve_weak_types,
)
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import shapeStr


@dataclass(frozen=True)
class VisualTextRun:
    font_name: str
    text: str
    width: float


def visual_text_runs(
    text: str,
    arabic_font: str,
    latin_font: str,
    font_size: float,
    base_dir: str = "R",
) -> list[VisualTextRun]:
    if not text:
        return []

    storage = get_empty_storage()
    storage["base_dir"] = base_dir
    storage["base_level"] = 1 if base_dir == "R" else 0
    get_embedding_levels(text, storage)
    explicit_embed_and_overrides(storage)
    resolve_weak_types(storage)
    resolve_neutral_types(storage, False)
    resolve_implicit_levels(storage, False)
    reorder_resolved_levels(storage, False)
    apply_mirroring(storage, False)

    runs: list[VisualTextRun] = []
    current_font: str | None = None
    current_level: int | None = None
    current_characters: list[str] = []

    def append_run() -> None:
        if not current_characters or current_font is None or current_level is None:
            return
        visual_text = "".join(current_characters)
        logical_text = visual_text[::-1] if current_level % 2 else visual_text
        if current_font == arabic_font and current_level % 2 and any(
            _is_arabic(character) for character in logical_text
        ):
            shaped_text = shapeStr(logical_text, current_font, font_size)
        else:
            shaped_text = visual_text
        shaped_data = getattr(shaped_text, "__shapeData__", None)
        if shaped_data is None:
            width = pdfmetrics.stringWidth(shaped_text, current_font, font_size)
        else:
            width = sum(position.x_advance for position in shaped_data) * font_size / 1000
        runs.append(VisualTextRun(current_font, shaped_text, width))

    for character_data in storage["chars"]:
        character = character_data["ch"]
        level = character_data["level"]
        if _is_arabic(character):
            font_name = arabic_font
        elif character.isascii() and (
            character.isalnum() or character in ".,/%:+-()"
        ):
            font_name = latin_font
        else:
            font_name = current_font or arabic_font

        if current_characters and (
            font_name != current_font or level != current_level
        ):
            append_run()
            current_characters = []
        current_font = font_name
        current_level = level
        current_characters.append(character)

    append_run()
    return runs


def _is_arabic(character: str) -> bool:
    return name(character, "").startswith("ARABIC")
