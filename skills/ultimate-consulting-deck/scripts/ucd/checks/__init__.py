"""Deck checks. Importing any module of this package runs this file first, and so registers every rule in
ucd.checks.core.REGISTRY; core itself never imports a rule module."""
from ucd.checks import rules_storyline  # noqa: F401
from ucd.checks import rules_case  # noqa: F401
from ucd.checks import rules_numbers  # noqa: F401
from ucd.checks import rules_modes  # noqa: F401
from ucd.checks import rules_restyle  # noqa: F401
from ucd.checks import rules_deep  # noqa: F401
