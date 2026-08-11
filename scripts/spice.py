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

def polish_page(units, paras=3):
    """Join polished units into a page, split into paragraphs."""
    def polish_join(group):
        return " ".join(p for p in (polish_piece(u) for u in group) if p)
    n = len(units)
    if paras > 1 and n >= paras * 3:
        cut = n // paras
        groups = [units[i * cut:(i + 1) * cut] for i in range(paras - 1)] + [units[(paras - 1) * cut:]]
        return "\n\n".join(polish_join(g) for g in groups)
    return polish_join(units)
