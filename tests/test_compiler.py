"""
CowLang 编译器集成测试
"""

import pytest
import os
import subprocess
import tempfile

from cowlang.compiler import Compiler, CompilerError


class TestCompilerIntegration:
    def test_compile_source_to_ir(self):
        source = '''
        fn main(): void {
            print("Hello!");
        }
        '''
        compiler = Compiler()
        ir = compiler.compile_source(source)
        assert '@"main"' in ir
        assert 'printf' in ir

    def test_compile_source_type_error(self):
        source = '''
        fn main(): void {
            let x: int = 3.14;
        }
        '''
        compiler = Compiler()
        with pytest.raises(CompilerError):
            compiler.compile_source(source)

    def test_compile_source_undefined_var(self):
        source = '''
        fn main(): void {
            print(undefined);
        }
        '''
        compiler = Compiler()
        with pytest.raises(CompilerError):
            compiler.compile_source(source)

    def test_compile_file(self):
        with tempfile.NamedTemporaryFile(mode='w', suffix='.cow', delete=False) as f:
            f.write('fn main(): void { print(42); }')
            f.flush()
            path = f.name
        try:
            compiler = Compiler()
            ir = compiler.compile_file(path)
            assert '@"main"' in ir
        finally:
            os.unlink(path)

    def test_compile_file_not_found(self):
        compiler = Compiler()
        with pytest.raises(CompilerError):
            compiler.compile_file("/nonexistent/file.cow")


class TestCompilerExecution:
    """端到端编译执行测试，仅在 WSL 环境下运行"""

    @pytest.mark.skipif(
        os.environ.get('WSL_TEST') != '1',
        reason="Execution tests only run in WSL environment"
    )
    def test_basic_execution(self):
        source = '''
        fn main(): void {
            print("Hello, CowLang!");
        }
        '''
        with tempfile.NamedTemporaryFile(mode='w', suffix='.cow', delete=False) as f:
            f.write(source)
            cow_path = f.name
        output_path = cow_path.replace('.cow', '')
        try:
            compiler = Compiler()
            compiler.compile_to_executable(cow_path, output_path)
            result = subprocess.run([output_path], capture_output=True, text=True, timeout=5)
            assert "Hello, CowLang!" in result.stdout
        finally:
            for path in [cow_path, output_path]:
                if os.path.exists(path):
                    os.unlink(path)

    @pytest.mark.skipif(
        os.environ.get('WSL_TEST') != '1',
        reason="Execution tests only run in WSL environment"
    )
    def test_arithmetic_execution(self):
        source = '''
        fn main(): void {
            let a: int = 10;
            let b: int = 5;
            print(a + b);
            print(a - b);
            print(a * b);
            print(a / b);
        }
        '''
        with tempfile.NamedTemporaryFile(mode='w', suffix='.cow', delete=False) as f:
            f.write(source)
            cow_path = f.name
        output_path = cow_path.replace('.cow', '')
        try:
            compiler = Compiler()
            compiler.compile_to_executable(cow_path, output_path)
            result = subprocess.run([output_path], capture_output=True, text=True, timeout=5)
            assert "15" in result.stdout   # 10 + 5
            assert "5" in result.stdout    # 10 - 5
            assert "50" in result.stdout   # 10 * 5
            assert "2" in result.stdout    # 10 / 5
        finally:
            for path in [cow_path, output_path]:
                if os.path.exists(path):
                    os.unlink(path)

    @pytest.mark.skipif(
        os.environ.get('WSL_TEST') != '1',
        reason="Execution tests only run in WSL environment"
    )
    def test_factorial_execution(self):
        source = '''
        fn factorial(n: int): int {
            if n <= 1 {
                return 1;
            }
            return n * factorial(n - 1);
        }
        fn main(): void {
            print(factorial(5));
        }
        '''
        with tempfile.NamedTemporaryFile(mode='w', suffix='.cow', delete=False) as f:
            f.write(source)
            cow_path = f.name
        output_path = cow_path.replace('.cow', '')
        try:
            compiler = Compiler()
            compiler.compile_to_executable(cow_path, output_path)
            result = subprocess.run([output_path], capture_output=True, text=True, timeout=5)
            assert "120" in result.stdout
        finally:
            for path in [cow_path, output_path]:
                if os.path.exists(path):
                    os.unlink(path)

    @pytest.mark.skipif(
        os.environ.get('WSL_TEST') != '1',
        reason="Execution tests only run in WSL environment"
    )
    def test_while_loop_execution(self):
        source = '''
        fn main(): void {
            let sum: int = 0;
            let i: int = 1;
            while i <= 10 {
                sum = sum + i;
                i = i + 1;
            }
            print(sum);
        }
        '''
        with tempfile.NamedTemporaryFile(mode='w', suffix='.cow', delete=False) as f:
            f.write(source)
            cow_path = f.name
        output_path = cow_path.replace('.cow', '')
        try:
            compiler = Compiler()
            compiler.compile_to_executable(cow_path, output_path)
            result = subprocess.run([output_path], capture_output=True, text=True, timeout=5)
            assert "55" in result.stdout  # 1+2+...+10 = 55
        finally:
            for path in [cow_path, output_path]:
                if os.path.exists(path):
                    os.unlink(path)

    @pytest.mark.skipif(
        os.environ.get('WSL_TEST') != '1',
        reason="Execution tests only run in WSL environment"
    )
    def test_include_execution(self):
        """测试 include 功能的端到端执行"""
        with tempfile.TemporaryDirectory() as tmpdir:
            # 创建被 include 的文件
            math_path = os.path.join(tmpdir, 'math.cow')
            with open(math_path, 'w') as f:
                f.write('''
                fn double(x: int): int {
                    return x + x;
                }
                ''')

            # 创建主文件
            main_path = os.path.join(tmpdir, 'main.cow')
            with open(main_path, 'w') as f:
                f.write('''
                include "math.cow";
                fn main(): void {
                    print(double(21));
                }
                ''')

            output_path = os.path.join(tmpdir, 'main')
            compiler = Compiler(search_paths=[tmpdir])
            compiler.compile_to_executable(main_path, output_path)
            result = subprocess.run([output_path], capture_output=True, text=True, timeout=5)
            assert "42" in result.stdout

    @pytest.mark.skipif(
        os.environ.get('WSL_TEST') != '1',
        reason="Execution tests only run in WSL environment"
    )
    def test_bool_and_float_execution(self):
        source = '''
        fn main(): void {
            let x: float = 3.14;
            let b: bool = true;
            print(x);
            print(b);
        }
        '''
        with tempfile.NamedTemporaryFile(mode='w', suffix='.cow', delete=False) as f:
            f.write(source)
            cow_path = f.name
        output_path = cow_path.replace('.cow', '')
        try:
            compiler = Compiler()
            compiler.compile_to_executable(cow_path, output_path)
            result = subprocess.run([output_path], capture_output=True, text=True, timeout=5)
            assert "3.14" in result.stdout
            assert "true" in result.stdout
        finally:
            for path in [cow_path, output_path]:
                if os.path.exists(path):
                    os.unlink(path)
