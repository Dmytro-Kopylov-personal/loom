#!/usr/bin/env python3
"""Polish spice: believable sentence boundaries, capitals, spacing.

Snake-pit-style spice rack module. Applied at assembly time unless the
assembler is run with --raw. Turns the lowercase corpus blob into pages
that read like real prose:
  - every sentence unit starts with a capital letter
  - every unit ends with a terminator (. ! ?) unless it already ends with ,
  - " ," / " ." spacing artifacts from the corpus are fixed
"""
import re

_SPACE_BEFORE_PUNCT = re.compile(r"\s+([,.;:!?])")

def title_case(s):
    """Proper-noun capitalization: 'the beatles' -> 'The Beatles'."""
    return " ".join(w.capitalize() for w in s.split())

def polish_piece(unit):
    """One sentence unit: strip, fix spacing, capitalize, guarantee terminator."""
    unit = unit.strip()
    if not unit:
        return ""
    unit = _SPACE_BEFORE_PUNCT.sub(r"\1", unit)
    if unit[0].isalpha():
        unit = unit[0].upper() + unit[1:]
    if unit[-1] not in ".!?,":
        unit += "."
    return unit

def polish_page(units):
    """Join polished units into a page."""
    return " ".join(p for p in (polish_piece(u) for u in units) if p)
