"""
Utilities for concolic execution including type conversions, object wrapping,
and dynamic module loading.
"""

import importlib.util
import inspect
import os
from contextlib import contextmanager
from enum import Enum
from types import ModuleType
from typing import (
    Any,
    Callable,
    Dict,
    Iterator,
    List,
    Optional,
    Protocol,
    Type,
    TypeVar,
    Union,
    runtime_checkable,
)

# Type aliases for better readability
ConcolicExpression = Union[List[Any], str, None]
ConcolicEngine = Any  # Engine type is not clearly defined in the original code
PrimitiveValue = Union[bool, int, float, str]
ConcolicValue = Any  # Base concolic type
ConversionResult = Union[PrimitiveValue, List["ConversionResult"]]

# Type variables
T = TypeVar("T")
ConcolicT = TypeVar("ConcolicT", bound="ConcolicProtocol")


@runtime_checkable
class ConcolicProtocol(Protocol):
    """Protocol for concolic objects."""

    def __int2__(self) -> int: ...
    def __str2__(self) -> str: ...


class SupportedTypes(Enum):
    """Enumeration of supported concolic types."""

    BOOL = bool
    INT = int
    FLOAT = float
    STR = str


class SMTConstants:
    """Constants for SMT-LIB2 format conversion."""

    TRUE: str = "true"
    FALSE: str = "false"
    NEGATIVE_PREFIX: str = "(- "
    NEGATIVE_SUFFIX: str = ")"
    UNICODE_PREFIX: str = "\\u{"
    UNICODE_SUFFIX: str = "}"

    # String escape mappings
    ESCAPE_MAPPINGS: Dict[str, str] = {
        "\\": "\\\\",
        "\r": "\\r",
        "\n": "\\n",
        "\t": "\\t",
        '"': '""',
    }


class ConcolicTypeConverter:
    """Handles conversion of objects to their concolic counterparts."""

    def __init__(self) -> None:
        self._concolic_classes: Optional[Dict[Type[PrimitiveValue], Type[ConcolicValue]]] = None

    def _get_concolic_classes(self) -> Dict[Type[PrimitiveValue], Type[ConcolicValue]]:
        """Lazy loading of concolic classes to avoid circular imports."""
        if self._concolic_classes is None:
            from libct.concolic.bool import ConcolicBool
            from libct.concolic.float import ConcolicFloat
            from libct.concolic.int import ConcolicInt
            from libct.concolic.str import ConcolicStr

            self._concolic_classes = {
                bool: ConcolicBool,
                float: ConcolicFloat,
                int: ConcolicInt,
                str: ConcolicStr,
            }
        return self._concolic_classes

    def convert_to_int(self, obj: Any) -> int:
        """Convert object to int, handling concolic objects."""
        if self._is_concolic(obj):
            int2_method: Optional[Callable[[], int]] = getattr(obj, "__int2__", None)
            if int2_method is not None:
                return int2_method()
        return int(obj)

    def convert_to_str(self, obj: Any) -> str:
        """Convert object to str, handling concolic objects."""
        if self._is_concolic(obj) and hasattr(obj, "__str2__"):
            str2_method: Callable[[], str] = getattr(obj, "__str2__")
            return str2_method()
        return str(obj)

    def create_concolic_object(
        self,
        value: Any,
        expr: Optional[ConcolicExpression] = None,
        engine: Optional[ConcolicEngine] = None,
    ) -> Any:
        """Factory method to create appropriate concolic object."""
        value_type: Type[Any] = type(value)
        concolic_classes: Dict[Type[PrimitiveValue], Type[ConcolicValue]] = (
            self._get_concolic_classes()
        )

        if value_type in concolic_classes:
            concolic_class: Type[ConcolicValue] = concolic_classes[value_type]
            return concolic_class(value, expr, engine)

        if isinstance(value, list):
            return [self.create_concolic_object(item) for item in value]

        return value

    def unwrap_object(self, obj: Any) -> ConversionResult:
        """Unwrap concolic object to its primitive value."""
        obj_type: Type[Any] = type(obj)

        # Use primitive casting to avoid issues with modified concolic functions
        unwrap_mappings: Dict[str, Callable[[Any], PrimitiveValue]] = {
            "ConcolicBool": lambda x: bool.__bool__(x),
            "ConcolicFloat": lambda x: float.__float__(x),
            "ConcolicInt": lambda x: int.__int__(x),
            "ConcolicStr": lambda x: str.__str__(x),
        }

        type_name: str = obj_type.__name__
        if type_name in unwrap_mappings:
            unwrap_func: Callable[[Any], PrimitiveValue] = unwrap_mappings[type_name]
            return unwrap_func(obj)

        if isinstance(obj, list):
            return [self.unwrap_object(item) for item in obj]

        return obj

    def _is_concolic(self, obj: Any) -> bool:
        """Check if object is a concolic type."""
        from libct.concolic import Concolic

        return isinstance(obj, Concolic)


class ObjectIdentityChecker:
    """Handles identity comparison for concolic objects."""

    def __init__(self, converter: ConcolicTypeConverter) -> None:
        self.converter: ConcolicTypeConverter = converter

    def is_identical(self, obj1: Any, obj2: Any) -> bool:
        """Check if two objects are identical, handling concolic types."""
        if obj1 is obj2:
            return True

        # Unwrap concolic objects for comparison
        unwrapped_obj1: ConversionResult = obj1
        unwrapped_obj2: ConversionResult = obj2

        if self.converter._is_concolic(obj1):
            unwrapped_obj1 = self.converter.unwrap_object(obj1)
        if self.converter._is_concolic(obj2):
            unwrapped_obj2 = self.converter.unwrap_object(obj2)

        return unwrapped_obj1 is unwrapped_obj2


class SMTConverter:
    """Converts Python objects to SMT-LIB2 format."""

    def convert(self, obj: Union[bool, int, float, str]) -> str:
        """Convert Python object to SMT-LIB2 string representation."""
        obj_type: Type[Union[bool, int, float, str]] = type(obj)

        if obj_type is bool:
            return self._convert_bool(obj)
        elif obj_type in (int, float):
            return self._convert_number(obj)
        elif obj_type is str:
            return self._convert_string(obj)
        else:
            raise NotImplementedError(f"SMT conversion not implemented for type {obj_type}")

    def _convert_bool(self, value: bool) -> str:
        """Convert boolean to SMT format."""
        return SMTConstants.TRUE if value else SMTConstants.FALSE

    def _convert_number(self, value: Union[int, float]) -> str:
        """Convert number to SMT format."""
        if value < 0:
            return f"{SMTConstants.NEGATIVE_PREFIX}{-value}{SMTConstants.NEGATIVE_SUFFIX}"
        return str(value)

    def _convert_string(self, value: str) -> str:
        """Convert string to SMT format with proper escaping."""
        # Apply escape mappings
        escaped: str = value
        for char, replacement in SMTConstants.ESCAPE_MAPPINGS.items():
            escaped = escaped.replace(char, replacement)

        # Handle unicode characters
        unicode_escaped: str = ""
        for char in escaped:
            char_code: int = ord(char)
            if char_code > 127:
                hex_value: str = hex(char_code)[2:]
                unicode_escaped += (
                    f"{SMTConstants.UNICODE_PREFIX}{hex_value}{SMTConstants.UNICODE_SUFFIX}"
                )
            else:
                unicode_escaped += char

        return f'"{unicode_escaped}"'


class ModuleLoader:
    """Handles dynamic module loading and function retrieval."""

    @contextmanager
    def _safe_directory_change(self, new_dir: str) -> Iterator[None]:
        """Safely change directory with automatic restoration."""
        original_dir: str = os.getcwd()
        try:
            os.chdir(new_dir)
            yield
        finally:
            os.chdir(original_dir)

    def load_module_from_path(self, root_dir: str, module_path: str) -> Optional[ModuleType]:
        """
        Load module from root directory and module path.

        Args:
            root_dir: Root directory containing the module
            module_path: Dot-separated module path (e.g., 'package.module')

        Returns:
            Loaded module or None if loading fails
        """
        try:
            file_path: str = os.path.join(root_dir, module_path.replace(".", "/") + ".py")
            abs_file_path: str = os.path.abspath(file_path)

            spec: Optional[importlib.machinery.ModuleSpec] = importlib.util.spec_from_file_location(
                module_path, abs_file_path
            )
            if spec is None or spec.loader is None:
                return None

            module: ModuleType = importlib.util.module_from_spec(spec)

            with self._safe_directory_change(os.path.dirname(abs_file_path)):
                spec.loader.exec_module(module)  # type: ignore

            return module

        except Exception as e:
            print(f"Failed to load module {module_path}: {e}")
            return None

    def get_function_from_module(
        self, module: ModuleType, function_name: str, enforce: bool = True
    ) -> Optional[Callable[..., Any]]:
        """
        Get function from module by name, supporting nested attributes.

        Args:
            module: Module to search in
            function_name: Function name (supports dot notation for nested attributes)
            enforce: If True, return function regardless of parameters

        Returns:
            Function object or None if not found/invalid
        """
        try:
            # Navigate through nested attributes
            current_obj: Any = module
            name_parts: List[str] = function_name.split(".")

            for part in name_parts[:-1]:
                current_obj = getattr(current_obj, part)

            func: Callable[..., Any] = getattr(current_obj, name_parts[-1])

            if enforce:
                return func

            return self._validate_function_signature(func)

        except Exception as e:
            print(f"Failed to get function {function_name}: {e}")
            import traceback

            traceback.print_exc()
            return None

    def _validate_function_signature(
        self, func: Callable[..., Any]
    ) -> Optional[Callable[..., Any]]:
        """
        Validate function signature for supported parameter types.

        Args:
            func: Function to validate

        Returns:
            Function if valid, None otherwise
        """
        try:
            signature: inspect.Signature = inspect.signature(func)
            parameters: List[inspect.Parameter] = list(signature.parameters.values())

            if not parameters:
                return None

            # Check if all parameters have supported annotations
            supported_types: set[Type[Union[int, str]]] = {int, str}
            for param in parameters:
                if param.annotation not in supported_types:
                    return None

            return func

        except Exception:
            return None


# Global instances for backward compatibility and ease of use
_type_converter: ConcolicTypeConverter = ConcolicTypeConverter()
_identity_checker: ObjectIdentityChecker = ObjectIdentityChecker(_type_converter)
_smt_converter: SMTConverter = SMTConverter()
_module_loader: ModuleLoader = ModuleLoader()


# Public API functions
def _int(obj: Any) -> int:
    """Convert object to int, handling concolic objects."""
    return _type_converter.convert_to_int(obj)


def _str(obj: Any) -> str:
    """Convert object to str, handling concolic objects."""
    return _type_converter.convert_to_str(obj)


def _is(obj1: Any, obj2: Any) -> bool:
    """Check if two objects are identical, handling concolic types."""
    return _identity_checker.is_identical(obj1, obj2)


def ConcolicObject(
    value: Any, expr: Optional[ConcolicExpression] = None, engine: Optional[ConcolicEngine] = None
) -> Any:
    """
    Factory function to create appropriate concolic object.

    Args:
        value: The concrete value
        expr: Symbolic expression (optional)
        engine: Concolic execution engine (optional)

    Returns:
        Appropriate concolic object or original value
    """
    return _type_converter.create_concolic_object(value, expr, engine)


def unwrap(obj: Any) -> ConversionResult:
    """
    Unwrap concolic object to its primitive value.

    Args:
        obj: Object to unwrap

    Returns:
        Primitive value or original object
    """
    return _type_converter.unwrap_object(obj)


def py2smt(obj: Union[bool, int, float, str]) -> str:
    """
    Convert Python object to SMT-LIB2 string representation.

    Args:
        obj: Python object to convert

    Returns:
        SMT-LIB2 format string

    Raises:
        NotImplementedError: If type is not supported
    """
    return _smt_converter.convert(obj)


def get_module_from_rootdir_and_modpath(root_dir: str, module_path: str) -> Optional[ModuleType]:
    """
    Load module from root directory and module path.

    Args:
        root_dir: Root directory containing the module
        module_path: Dot-separated module path

    Returns:
        Loaded module or None if loading fails
    """
    return _module_loader.load_module_from_path(root_dir, module_path)


def get_function_from_module_and_funcname(
    module: ModuleType, function_name: str, enforce: bool = True
) -> Optional[Callable[..., Any]]:
    """
    Get function from module by name.

    Args:
        module: Module to search in
        function_name: Function name (supports dot notation)
        enforce: If True, return function regardless of parameters

    Returns:
        Function object or None if not found/invalid
    """
    return _module_loader.get_function_from_module(module, function_name, enforce)
