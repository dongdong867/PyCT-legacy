# Copyright: see copyright.txt

import logging
from typing import Any, Optional, Union

from libct.concolic import Concolic, MetaFinal
from libct.utils import ConcolicObject, unwrap

log = logging.getLogger("ct.con.bool")


class ExpressionBuilder:
    """Handles building symbolic expressions for boolean operations."""

    @staticmethod
    def create_xor_expr(left: "ConcolicBool", right: "ConcolicBool") -> list:
        """Create XOR expression between two concolic booleans."""
        return ["xor", left, right]

    @staticmethod
    def create_ite_expr(condition: "ConcolicBool", true_val: str, false_val: str) -> list:
        """Create if-then-else expression."""
        return ["ite", condition, true_val, false_val]


class TypeConverter:
    """Handles type conversions for concolic booleans."""

    # Constants for better readability
    FALSE_VALUE = 0
    TRUE_VALUE = 1

    @classmethod
    def normalize_bool_value(cls, value: Any) -> bool:
        """Convert input value to proper boolean, handling special cases."""
        if value == cls.FALSE_VALUE:
            return False
        if value == cls.TRUE_VALUE:
            return True
        if not isinstance(value, bool):
            raise TypeError(f"Expected boolean value, got {type(value)}")
        return value

    @classmethod
    def convert_to_concolic_bool(cls, value: Any, bool_class: type) -> "ConcolicBool":
        """Convert value to ConcolicBool instance."""
        try:
            bool_value = bool(value)
        except Exception:
            bool_value = False
        return bool_class(bool_value)


class ConcolicBool(int, Concolic, metaclass=MetaFinal):
    """
    Concolic Boolean class that supports symbolic execution.

    Inherits from int for compatibility while providing boolean semantics
    with symbolic expression tracking.
    """

    def __new__(
        cls, value: Any, expr: Optional[Any] = None, engine: Optional[Any] = None
    ) -> "ConcolicBool":
        """Create new ConcolicBool instance with proper initialization."""
        normalized_value = TypeConverter.normalize_bool_value(value)
        obj: ConcolicBool = super().__new__(cls, normalized_value)
        obj._initialize_concolic_properties(normalized_value, expr, engine)
        return obj

    def _initialize_concolic_properties(
        self, value: bool, expr: Optional[Any], engine: Optional[Any]
    ) -> None:
        """Initialize concolic-specific properties."""
        Concolic.__init2__(self, value, expr, engine)
        log.debug(f"ConcolicBool created - value: {value}, expr: {self.expr}")

    def __bool__(self) -> bool:
        """
        Convert to boolean, adding branch information for symbolic execution.

        This is the primary point where execution branches are tracked.
        """
        log.debug("ConcolicBool.__bool__ called")
        self._register_branch_if_needed()
        return super().__bool__()

    def _register_branch_if_needed(self) -> None:
        """Register branch with engine if available."""
        if self.engine:
            self.engine.path.add_branch(self)

    def __xor__(self, other: Any) -> ConcolicObject:
        """Implement XOR operation with symbolic expression support."""
        log.debug("ConcolicBool.__xor__ called")

        concrete_result = self._compute_concrete_xor(other)
        symbolic_other = self._prepare_symbolic_operand(other)
        symbolic_expr = ExpressionBuilder.create_xor_expr(self, symbolic_other)

        return ConcolicObject(concrete_result, symbolic_expr)

    def _compute_concrete_xor(self, other: Any) -> bool:
        """Compute concrete XOR result."""
        return unwrap(self).__xor__(unwrap(other))

    def _prepare_symbolic_operand(self, other: Any) -> "ConcolicBool":
        """Prepare operand for symbolic computation."""
        if isinstance(other, Concolic):
            return other.__bool2__() if hasattr(other, "__bool2__") else other
        return TypeConverter.convert_to_concolic_bool(other, self.__class__)

    def __add__(self, other: Any) -> Union[int, Any]:
        """Handle addition, delegating to other's __radd__ if it's Concolic."""
        if isinstance(other, Concolic):
            return other.__radd__(self)
        return super().__add__(other)

    # Type conversion methods
    def __bool2__(self) -> "ConcolicBool":
        """Convert to boolean (identity for ConcolicBool)."""
        log.debug("ConcolicBool.__bool2__ called")
        return self

    def __float2__(self): 
        """Convert to float with symbolic expression."""
        log.debug("ConcolicBool.__float2__ called")
        concrete_value = super().__float__()
        symbolic_expr = ExpressionBuilder.create_ite_expr(self, "1.0", "0.0")
        return ConcolicObject(concrete_value, symbolic_expr)

    def __int2__(self) -> ConcolicObject:
        """Convert to int with symbolic expression."""
        log.debug("ConcolicBool.__int2__ called")
        concrete_value = super().__int__()
        symbolic_expr = ExpressionBuilder.create_ite_expr(self, "1", "0")
        return ConcolicObject(concrete_value, symbolic_expr)
