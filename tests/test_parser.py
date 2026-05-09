"""
CowLang 语法分析器测试
"""

import pytest
from cowlang.lexer import Lexer
from cowlang.parser import Parser, ParserError
from cowlang.ast import *


class TestParser:
    def _parse(self, source: str) -> Program:
        tokens = Lexer(source).tokenize()
        parser = Parser(tokens)
        return parser.parse()

    def test_empty_program(self):
        program = self._parse("")
        assert len(program.functions) == 0

    def test_simple_function(self):
        program = self._parse("fn main(): void { }")
        assert len(program.functions) == 1
        assert program.functions[0].name == "main"
        assert program.functions[0].return_type == CowType.VOID

    def test_function_with_params(self):
        program = self._parse("fn add(a: int, b: int): int { return a + b; }")
        func = program.functions[0]
        assert func.name == "add"
        assert len(func.params) == 2
        assert func.params[0].name == "a"
        assert func.params[0].type_annotation == CowType.INT
        assert func.params[1].name == "b"
        assert func.params[1].type_annotation == CowType.INT
        assert func.return_type == CowType.INT

    def test_let_statement(self):
        program = self._parse('fn main(): void { let x: int = 42; }')
        func = program.functions[0]
        assert len(func.body) == 1
        stmt = func.body[0]
        assert isinstance(stmt, LetStmt)
        assert stmt.name == "x"
        assert stmt.type_annotation == CowType.INT
        assert isinstance(stmt.init, IntLiteralExpr)
        assert stmt.init.value == 42

    def test_let_without_init(self):
        program = self._parse('fn main(): void { let x: int; }')
        stmt = program.functions[0].body[0]
        assert isinstance(stmt, LetStmt)
        assert stmt.init is None

    def test_let_types(self):
        source = '''
        fn main(): void {
            let a: int = 1;
            let b: float = 2.0;
            let c: bool = true;
            let d: string = "hello";
        }
        '''
        program = self._parse(source)
        body = program.functions[0].body
        assert body[0].type_annotation == CowType.INT
        assert body[1].type_annotation == CowType.FLOAT
        assert body[2].type_annotation == CowType.BOOL
        assert body[3].type_annotation == CowType.STRING

    def test_assign_statement(self):
        program = self._parse('fn main(): void { let x: int = 1; x = 42; }')
        stmt = program.functions[0].body[1]
        assert isinstance(stmt, AssignStmt)
        assert stmt.name == "x"
        assert isinstance(stmt.value, IntLiteralExpr)

    def test_if_statement(self):
        source = '''
        fn main(): void {
            if true {
                let x: int = 1;
            }
        }
        '''
        program = self._parse(source)
        stmt = program.functions[0].body[0]
        assert isinstance(stmt, IfStmt)
        assert len(stmt.then_block) == 1
        assert stmt.else_block is None

    def test_if_else_statement(self):
        source = '''
        fn main(): void {
            if true {
                let x: int = 1;
            } else {
                let y: int = 2;
            }
        }
        '''
        program = self._parse(source)
        stmt = program.functions[0].body[0]
        assert isinstance(stmt, IfStmt)
        assert len(stmt.then_block) == 1
        assert stmt.else_block is not None
        assert len(stmt.else_block) == 1

    def test_while_statement(self):
        source = '''
        fn main(): void {
            let i: int = 0;
            while i < 10 {
                i = i + 1;
            }
        }
        '''
        program = self._parse(source)
        stmt = program.functions[0].body[1]
        assert isinstance(stmt, WhileStmt)
        assert isinstance(stmt.condition, BinaryExpr)
        assert len(stmt.body) == 1

    def test_return_statement(self):
        program = self._parse('fn foo(): int { return 42; }')
        stmt = program.functions[0].body[0]
        assert isinstance(stmt, ReturnStmt)
        assert isinstance(stmt.value, IntLiteralExpr)

    def test_return_void(self):
        program = self._parse('fn foo(): void { return; }')
        stmt = program.functions[0].body[0]
        assert isinstance(stmt, ReturnStmt)
        assert stmt.value is None

    def test_include_statement(self):
        program = self._parse('include "math.cow"; fn main(): void { }')
        assert len(program.includes) == 1
        assert program.includes[0].path == "math.cow"

    def test_binary_expressions(self):
        source = 'fn main(): void { let x: int = 1 + 2 * 3 - 4 / 2; }'
        program = self._parse(source)
        stmt = program.functions[0].body[0]
        assert isinstance(stmt, LetStmt)
        # 1 + (2 * 3) - (4 / 2)
        expr = stmt.init
        assert isinstance(expr, BinaryExpr)
        assert expr.op == '-'

    def test_comparison_expressions(self):
        source = 'fn main(): void { let b: bool = 1 < 2; }'
        program = self._parse(source)
        stmt = program.functions[0].body[0]
        assert isinstance(stmt.init, BinaryExpr)
        assert stmt.init.op == '<'

    def test_logical_expressions(self):
        source = 'fn main(): void { let b: bool = true && false || true; }'
        program = self._parse(source)
        stmt = program.functions[0].body[0]
        assert isinstance(stmt.init, BinaryExpr)

    def test_unary_expressions(self):
        source = 'fn main(): void { let x: int = -5; let b: bool = !true; }'
        program = self._parse(source)
        body = program.functions[0].body
        assert isinstance(body[0].init, UnaryExpr)
        assert body[0].init.op == '-'
        assert isinstance(body[1].init, UnaryExpr)
        assert body[1].init.op == '!'

    def test_call_expression(self):
        source = 'fn main(): void { print(42); }'
        program = self._parse(source)
        stmt = program.functions[0].body[0]
        assert isinstance(stmt, ExprStmt)
        assert isinstance(stmt.expr, CallExpr)
        assert stmt.expr.callee == "print"
        assert len(stmt.expr.args) == 1

    def test_parenthesized_expression(self):
        source = 'fn main(): void { let x: int = (1 + 2) * 3; }'
        program = self._parse(source)
        stmt = program.functions[0].body[0]
        assert isinstance(stmt.init, BinaryExpr)
        assert stmt.init.op == '*'
        assert isinstance(stmt.init.left, BinaryExpr)
        assert stmt.init.left.op == '+'

    def test_parser_error(self):
        with pytest.raises(ParserError):
            self._parse("fn : void { }")

    def test_multiple_functions(self):
        source = '''
        fn add(a: int, b: int): int { return a + b; }
        fn main(): void { let x: int = add(1, 2); }
        '''
        program = self._parse(source)
        assert len(program.functions) == 2
