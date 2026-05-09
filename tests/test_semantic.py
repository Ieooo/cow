"""
CowLang 语义分析器测试
"""

import pytest
from cowlang.lexer import Lexer
from cowlang.parser import Parser
from cowlang.semantic import SemanticAnalyzer, SemanticError
from cowlang.ast import *


class TestSemantic:
    def _analyze(self, source: str):
        tokens = Lexer(source).tokenize()
        parser = Parser(tokens)
        program = parser.parse()
        analyzer = SemanticAnalyzer()
        analyzer.analyze(program)
        return program

    def test_valid_program(self):
        source = '''
        fn main(): void {
            let x: int = 42;
            print(x);
        }
        '''
        program = self._analyze(source)
        assert len(program.functions) == 1

    def test_undefined_variable(self):
        source = '''
        fn main(): void {
            print(undefined_var);
        }
        '''
        with pytest.raises(SemanticError):
            self._analyze(source)

    def test_type_mismatch_in_let(self):
        source = '''
        fn main(): void {
            let x: int = 3.14;
        }
        '''
        with pytest.raises(SemanticError):
            self._analyze(source)

    def test_type_mismatch_in_assign(self):
        source = '''
        fn main(): void {
            let x: int = 1;
            x = 3.14;
        }
        '''
        with pytest.raises(SemanticError):
            self._analyze(source)

    def test_if_condition_must_be_bool(self):
        source = '''
        fn main(): void {
            if 42 {
                let x: int = 1;
            }
        }
        '''
        with pytest.raises(SemanticError):
            self._analyze(source)

    def test_while_condition_must_be_bool(self):
        source = '''
        fn main(): void {
            while 42 {
                let x: int = 1;
            }
        }
        '''
        with pytest.raises(SemanticError):
            self._analyze(source)

    def test_undefined_function(self):
        source = '''
        fn main(): void {
            let x: int = undefined_func(1);
        }
        '''
        with pytest.raises(SemanticError):
            self._analyze(source)

    def test_wrong_argument_count(self):
        source = '''
        fn add(a: int, b: int): int {
            return a + b;
        }
        fn main(): void {
            let x: int = add(1);
        }
        '''
        with pytest.raises(SemanticError):
            self._analyze(source)

    def test_duplicate_variable(self):
        source = '''
        fn main(): void {
            let x: int = 1;
            let x: int = 2;
        }
        '''
        with pytest.raises(SemanticError):
            self._analyze(source)

    def test_valid_function_call(self):
        source = '''
        fn add(a: int, b: int): int {
            return a + b;
        }
        fn main(): void {
            let result: int = add(1, 2);
        }
        '''
        program = self._analyze(source)
        assert len(program.functions) == 2

    def test_duplicate_function(self):
        source = '''
        fn foo(): void { }
        fn foo(): void { }
        '''
        with pytest.raises(SemanticError):
            self._analyze(source)

    def test_return_type_mismatch(self):
        source = '''
        fn foo(): int {
            return 3.14;
        }
        '''
        with pytest.raises(SemanticError):
            self._analyze(source)

    def test_logical_operators_require_bool(self):
        source = '''
        fn main(): void {
            let x: bool = 1 && 2;
        }
        '''
        with pytest.raises(SemanticError):
            self._analyze(source)
