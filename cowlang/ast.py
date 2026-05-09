"""
CowLang 抽象语法树 (AST) 定义
"""

from dataclasses import dataclass, field
from typing import Optional, Union
from enum import Enum, auto


class CowType(Enum):
    INT = auto()
    FLOAT = auto()
    BOOL = auto()
    STRING = auto()
    VOID = auto()

    def __repr__(self):
        return f"CowType.{self.name}"


@dataclass
class ArrayType:
    """数组类型，如 int[]"""
    element_type: CowType

    def __repr__(self):
        return f"ArrayType({self.element_type})"

    def __eq__(self, other):
        if isinstance(other, ArrayType):
            return self.element_type == other.element_type
        return False

    def __hash__(self):
        return hash(('array', self.element_type))


@dataclass
class DictType:
    """字典类型，如 string:int"""
    key_type: CowType
    value_type: CowType

    def __repr__(self):
        return f"DictType({self.key_type}:{self.value_type})"

    def __eq__(self, other):
        if isinstance(other, DictType):
            return self.key_type == other.key_type and self.value_type == other.value_type
        return False

    def __hash__(self):
        return hash(('dict', self.key_type, self.value_type))


# 类型注解可以是 CowType, ArrayType 或 DictType
TypeAnnotation = Union[CowType, ArrayType, DictType]


# ─── 表达式 ───

@dataclass
class Expr:
    pass


@dataclass
class IntLiteralExpr(Expr):
    value: int


@dataclass
class FloatLiteralExpr(Expr):
    value: float


@dataclass
class BoolLiteralExpr(Expr):
    value: bool


@dataclass
class StringLiteralExpr(Expr):
    value: str


@dataclass
class IdentifierExpr(Expr):
    name: str


@dataclass
class BinaryExpr(Expr):
    op: str
    left: Expr
    right: Expr


@dataclass
class UnaryExpr(Expr):
    op: str
    operand: Expr


@dataclass
class CallExpr(Expr):
    callee: str
    args: list[Expr]


@dataclass
class ArrayLiteralExpr(Expr):
    """数组字面量，如 [1, 2, 3]"""
    elements: list[Expr]


@dataclass
class IndexAccessExpr(Expr):
    """索引访问表达式，如 arr[0] 或 dict["key"]"""
    obj: Expr
    index: Expr


@dataclass
class DictLiteralExpr(Expr):
    """字典字面量，如 {"a": 1, "b": 2}"""
    pairs: list


# ─── 语句 ───

@dataclass
class Stmt:
    pass


@dataclass
class LetStmt(Stmt):
    name: str
    type_annotation: TypeAnnotation
    init: Optional[Expr]


@dataclass
class AssignStmt(Stmt):
    name: str
    value: Expr


@dataclass
class IndexAssignStmt(Stmt):
    """索引赋值语句，如 arr[0] = 10 或 dict["key"] = 20"""
    obj: Expr
    index: Expr
    value: Expr


@dataclass
class ExprStmt(Stmt):
    expr: Expr


@dataclass
class IfStmt(Stmt):
    condition: Expr
    then_block: list[Stmt]
    else_block: Optional[list[Stmt]]


@dataclass
class WhileStmt(Stmt):
    condition: Expr
    body: list[Stmt]


@dataclass
class ReturnStmt(Stmt):
    value: Optional[Expr]


@dataclass
class IncludeStmt(Stmt):
    path: str


# ─── 函数定义 ───

@dataclass
class Param:
    name: str
    type_annotation: TypeAnnotation


@dataclass
class FuncDef:
    name: str
    params: list[Param]
    return_type: TypeAnnotation
    body: list[Stmt]


# ─── 程序 ───

@dataclass
class Program:
    functions: list[FuncDef] = field(default_factory=list)
    includes: list[IncludeStmt] = field(default_factory=list)
