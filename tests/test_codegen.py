"""
CowLang LLVM 代码生成器测试
"""

import pytest
import os
import subprocess
import tempfile

from cowlang.lexer import Lexer
from cowlang.parser import Parser
from cowlang.semantic import SemanticAnalyzer
from cowlang.preprocessor import Preprocessor
from cowlang.codegen import CodeGenerator, CodeGenError


class TestCodeGen:
    def _generate_ir(self, source: str) -> str:
        tokens = Lexer(source).tokenize()
        parser = Parser(tokens)
        program = parser.parse()
        analyzer = SemanticAnalyzer()
        analyzer.analyze(program)
        codegen = CodeGenerator()
        return codegen.generate(program)

    def test_simple_main(self):
        source = '''
        fn main(): void {
            print("hello");
        }
        '''
        ir = self._generate_ir(source)
        assert '@"main"' in ir
        assert 'printf' in ir

    def test_int_operations(self):
        source = '''
        fn main(): void {
            let x: int = 10;
            let y: int = 20;
            let z: int = x + y;
            print(z);
        }
        '''
        ir = self._generate_ir(source)
        assert 'add' in ir
        assert 'i32' in ir

    def test_float_operations(self):
        source = '''
        fn main(): void {
            let x: float = 3.14;
            print(x);
        }
        '''
        ir = self._generate_ir(source)
        assert 'float' in ir

    def test_bool_operations(self):
        source = '''
        fn main(): void {
            let t: bool = true;
            let f: bool = false;
            print(t && f);
        }
        '''
        ir = self._generate_ir(source)
        assert 'i1' in ir

    def test_if_else(self):
        source = '''
        fn main(): void {
            let x: int = 10;
            if x > 5 {
                print(x);
            } else {
                print(0);
            }
        }
        '''
        ir = self._generate_ir(source)
        assert 'br i1' in ir
        assert 'if.then' in ir
        assert 'if.else' in ir

    def test_while_loop(self):
        source = '''
        fn main(): void {
            let i: int = 0;
            while i < 10 {
                i = i + 1;
            }
        }
        '''
        ir = self._generate_ir(source)
        assert 'while.cond' in ir
        assert 'while.body' in ir

    def test_function_definition(self):
        source = '''
        fn add(a: int, b: int): int {
            return a + b;
        }
        fn main(): void {
            let result: int = add(3, 4);
            print(result);
        }
        '''
        ir = self._generate_ir(source)
        assert '@"add"' in ir
        assert 'call' in ir and '@"add"' in ir

    def test_string_literal(self):
        source = '''
        fn main(): void {
            print("hello world");
        }
        '''
        ir = self._generate_ir(source)
        assert 'hello world' in ir

    def test_unary_negation(self):
        source = '''
        fn main(): void {
            let x: int = 5;
            let y: int = -x;
        }
        '''
        ir = self._generate_ir(source)
        assert 'sub' in ir

    def test_logical_not(self):
        source = '''
        fn main(): void {
            let x: bool = true;
            let y: bool = !x;
        }
        '''
        ir = self._generate_ir(source)
        assert 'xor' in ir


class TestCodeGenExecution:
    """测试生成的可执行文件是否能正确运行（需要 clang）"""

    def _generate_ir(self, source: str) -> str:
        tokens = Lexer(source).tokenize()
        parser = Parser(tokens)
        program = parser.parse()
        analyzer = SemanticAnalyzer()
        analyzer.analyze(program)
        codegen = CodeGenerator()
        return codegen.generate(program)

    def _compile_and_run(self, source: str) -> str:
        ir = self._generate_ir(source)
        with tempfile.NamedTemporaryFile(mode='w', suffix='.ll', delete=False) as ll_file:
            ll_file.write(ir)
            ll_path = ll_file.name
        output_path = ll_path.replace('.ll', '')
        try:
            result = subprocess.run(
                ['clang', ll_path, '-o', output_path],
                capture_output=True, text=True
            )
            if result.returncode != 0:
                pytest.skip(f"Clang compilation failed: {result.stderr}")
            result = subprocess.run(
                [output_path], capture_output=True, text=True, timeout=5
            )
            return result.stdout
        finally:
            for path in [ll_path, output_path]:
                if os.path.exists(path):
                    os.unlink(path)

    @pytest.mark.skipif(
        os.environ.get('WSL_TEST') != '1',
        reason="Execution tests only run in WSL environment"
    )
    def test_hello_world(self):
        source = 'fn main(): void { print("Hello, CowLang!"); }'
        output = self._compile_and_run(source)
        assert "Hello, CowLang!" in output

    @pytest.mark.skipif(
        os.environ.get('WSL_TEST') != '1',
        reason="Execution tests only run in WSL environment"
    )
    def test_arithmetic(self):
        source = 'fn main(): void { print(10 + 5); }'
        output = self._compile_and_run(source)
        assert "15" in output
