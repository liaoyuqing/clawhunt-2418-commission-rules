"""提成规则表试算器（虚构样例，全部金额以『分』为单位的整数）。"""

from .rules import RuleSet, validate_ruleset
from .calculator import calculate, SettlementInput

__all__ = ["RuleSet", "validate_ruleset", "calculate", "SettlementInput"]
