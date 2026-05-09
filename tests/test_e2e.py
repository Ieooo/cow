"""
CowLang 端到端编译执行测试
编译源代码为可执行文件并运行，验证输出结果
"""

import os
import subprocess
import tempfile

import pytest

from cowlang.compiler import Compiler, CompilerError


def _compile_and_run(source: str, search_paths: list[str] = None) -> str:
    """编译源代码为可执行文件并运行，返回 stdout"""
    cow_path = None
    output_path = None
    try:
        with tempfile.NamedTemporaryFile(mode='w', suffix='.cow', delete=False) as f:
            f.write(source)
            cow_path = f.name
        output_path = cow_path.replace('.cow', '')

        compiler = Compiler(search_paths=search_paths or ['.'], verbose=False)
        compiler.compile_to_executable(cow_path, output_path)

        result = subprocess.run([output_path], capture_output=True, text=True, timeout=5)
        return result.stdout.strip()
    finally:
        for path in [cow_path, output_path]:
            if path and os.path.exists(path):
                os.unlink(path)


def _compile_to_ir(source: str) -> str:
    """编译源代码为 LLVM IR，返回 IR 字符串"""
    compiler = Compiler()
    return compiler.compile_source(source)


class TestE2EHelloWorld:
    """Hello World 端到端测试"""

    def test_hello_world(self):
        source = 'fn main(): void { print("Hello, CowLang!"); }'
        output = _compile_and_run(source)
        assert "Hello, CowLang!" in output


class TestE2EArithmetic:
    """整数算术运算端到端测试"""

    def test_addition(self):
        source = '''
        fn main(): void {
            let a: int = 10;
            let b: int = 5;
            print(a + b);
        }
        '''
        output = _compile_and_run(source)
        assert "15" in output

    def test_subtraction(self):
        source = '''
        fn main(): void {
            let a: int = 10;
            let b: int = 5;
            print(a - b);
        }
        '''
        output = _compile_and_run(source)
        assert "5" in output

    def test_multiplication(self):
        source = '''
        fn main(): void {
            let a: int = 10;
            let b: int = 5;
            print(a * b);
        }
        '''
        output = _compile_and_run(source)
        assert "50" in output

    def test_division(self):
        source = '''
        fn main(): void {
            let a: int = 10;
            let b: int = 5;
            print(a / b);
        }
        '''
        output = _compile_and_run(source)
        assert "2" in output

    def test_modulo(self):
        source = '''
        fn main(): void {
            let a: int = 10;
            let b: int = 3;
            print(a % b);
        }
        '''
        output = _compile_and_run(source)
        assert "1" in output


class TestE2EControlFlow:
    """控制流端到端测试"""

    def test_if_true_branch(self):
        source = '''
        fn main(): void {
            let x: int = 10;
            if x > 5 {
                print("big");
            } else {
                print("small");
            }
        }
        '''
        output = _compile_and_run(source)
        assert "big" in output

    def test_if_false_branch(self):
        source = '''
        fn main(): void {
            let x: int = 3;
            if x > 5 {
                print("big");
            } else {
                print("small");
            }
        }
        '''
        output = _compile_and_run(source)
        assert "small" in output

    def test_nested_if(self):
        source = '''
        fn main(): void {
            let score: int = 85;
            if score >= 90 {
                print("A");
            } else {
                if score >= 80 {
                    print("B");
                } else {
                    print("C");
                }
            }
        }
        '''
        output = _compile_and_run(source)
        assert "B" in output

    def test_while_loop_sum(self):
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
        output = _compile_and_run(source)
        assert "55" in output

    def test_while_loop_countdown(self):
        source = '''
        fn main(): void {
            let n: int = 5;
            while n > 0 {
                print(n);
                n = n - 1;
            }
        }
        '''
        output = _compile_and_run(source)
        assert "5" in output
        assert "1" in output


class TestE2EFunctions:
    """函数端到端测试"""

    def test_simple_function_call(self):
        source = '''
        fn add(a: int, b: int): int {
            return a + b;
        }
        fn main(): void {
            let x: int = add(20, 22);
            print(x);
        }
        '''
        output = _compile_and_run(source)
        assert "42" in output

    def test_recursive_factorial(self):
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
        output = _compile_and_run(source)
        assert "120" in output

    def test_recursive_fibonacci(self):
        source = '''
        fn fibonacci(n: int): int {
            if n <= 1 {
                return n;
            }
            return fibonacci(n - 1) + fibonacci(n - 2);
        }
        fn main(): void {
            print(fibonacci(10));
        }
        '''
        output = _compile_and_run(source)
        assert "55" in output

    def test_multiple_functions(self):
        source = '''
        fn double(x: int): int {
            return x + x;
        }
        fn square(x: int): int {
            return x * x;
        }
        fn main(): void {
            print(double(5));
            print(square(7));
        }
        '''
        output = _compile_and_run(source)
        assert "10" in output
        assert "49" in output

    def test_boolean_return_function(self):
        source = '''
        fn is_even(n: int): bool {
            if n % 2 == 0 {
                return true;
            }
            return false;
        }
        fn main(): void {
            print(is_even(4));
            print(is_even(7));
        }
        '''
        output = _compile_and_run(source)
        assert "true" in output
        assert "false" in output


class TestE2ETypes:
    """类型端到端测试"""

    def test_bool_true(self):
        source = '''
        fn main(): void {
            let t: bool = true;
            print(t);
        }
        '''
        output = _compile_and_run(source)
        assert "true" in output

    def test_bool_false(self):
        source = '''
        fn main(): void {
            let f: bool = false;
            print(f);
        }
        '''
        output = _compile_and_run(source)
        assert "false" in output

    def test_bool_or(self):
        source = '''
        fn main(): void {
            let t: bool = true;
            let f: bool = false;
            print(t || f);
        }
        '''
        output = _compile_and_run(source)
        assert "true" in output

    def test_bool_and(self):
        source = '''
        fn main(): void {
            let t: bool = true;
            let f: bool = false;
            print(t && f);
        }
        '''
        output = _compile_and_run(source)
        assert "false" in output

    def test_bool_not(self):
        source = '''
        fn main(): void {
            let f: bool = false;
            print(!f);
        }
        '''
        output = _compile_and_run(source)
        assert "true" in output

    def test_float_print(self):
        source = '''
        fn main(): void {
            let x: float = 3.14;
            print(x);
        }
        '''
        output = _compile_and_run(source)
        assert "3.14" in output

    def test_string_print(self):
        source = 'fn main(): void { print("hello world"); }'
        output = _compile_and_run(source)
        assert "hello world" in output

    def test_unary_negation(self):
        source = '''
        fn main(): void {
            let x: int = 5;
            let y: int = -x;
            print(y);
        }
        '''
        output = _compile_and_run(source)
        assert "-5" in output


class TestE2EComparison:
    """比较运算端到端测试"""

    def test_equal(self):
        source = '''
        fn main(): void {
            let a: int = 10;
            print(a == 10);
        }
        '''
        output = _compile_and_run(source)
        assert "true" in output

    def test_not_equal(self):
        source = '''
        fn main(): void {
            let a: int = 10;
            print(a != 5);
        }
        '''
        output = _compile_and_run(source)
        assert "true" in output

    def test_less_than(self):
        source = '''
        fn main(): void {
            let a: int = 3;
            let b: int = 5;
            print(a < b);
        }
        '''
        output = _compile_and_run(source)
        assert "true" in output

    def test_greater_than(self):
        source = '''
        fn main(): void {
            let a: int = 10;
            let b: int = 5;
            print(a > b);
        }
        '''
        output = _compile_and_run(source)
        assert "true" in output


class TestE2EInclude:
    """include 功能端到端测试"""

    def test_include_simple(self):
        tmpdir = tempfile.mkdtemp()
        try:
            math_path = os.path.join(tmpdir, 'math.cow')
            with open(math_path, 'w') as f:
                f.write('fn double(x: int): int { return x + x; }')

            source = 'include "math.cow"; fn main(): void { print(double(21)); }'
            output = _compile_and_run(source, search_paths=[tmpdir])
            assert "42" in output
        finally:
            import shutil
            shutil.rmtree(tmpdir, ignore_errors=True)

    def test_include_multiple_functions(self):
        tmpdir = tempfile.mkdtemp()
        try:
            lib_path = os.path.join(tmpdir, 'lib.cow')
            with open(lib_path, 'w') as f:
                f.write('''
                fn add(a: int, b: int): int { return a + b; }
                fn mul(a: int, b: int): int { return a * b; }
                ''')

            source = '''
            include "lib.cow";
            fn main(): void {
                print(add(3, 4));
                print(mul(3, 4));
            }
            '''
            output = _compile_and_run(source, search_paths=[tmpdir])
            assert "7" in output
            assert "12" in output
        finally:
            import shutil
            shutil.rmtree(tmpdir, ignore_errors=True)


class TestE2EIRGeneration:
    """LLVM IR 生成测试（不需要 clang）"""

    def test_hello_world_ir(self):
        source = 'fn main(): void { print("Hello!"); }'
        ir = _compile_to_ir(source)
        assert '@"main"' in ir
        assert 'printf' in ir

    def test_arithmetic_ir(self):
        source = '''
        fn main(): void {
            let x: int = 10 + 5;
            print(x);
        }
        '''
        ir = _compile_to_ir(source)
        assert 'add' in ir
        assert 'i32' in ir

    def test_recursive_function_ir(self):
        source = '''
        fn fibonacci(n: int): int {
            if n <= 1 {
                return n;
            }
            return fibonacci(n - 1) + fibonacci(n - 2);
        }
        fn main(): void {
            print(fibonacci(10));
        }
        '''
        ir = _compile_to_ir(source)
        assert '@"fibonacci"' in ir
        assert '@"main"' in ir

    def test_complex_program_ir(self):
        source = '''
        fn factorial(n: int): int {
            if n <= 1 {
                return 1;
            }
            return n * factorial(n - 1);
        }
        fn main(): void {
            let result: int = factorial(10);
            print(result);
        }
        '''
        ir = _compile_to_ir(source)
        assert '@"factorial"' in ir
        assert '@"main"' in ir
        assert 'ret' in ir


class TestE2EArray:
    """数组端到端测试"""

    def test_array_literal_and_print(self):
        source = '''
        fn main(): void {
            let arr: int[] = [1, 2, 3];
            print(arr);
        }
        '''
        output = _compile_and_run(source)
        assert output == '[1, 2, 3]'

    def test_array_index_access(self):
        source = '''
        fn main(): void {
            let arr: int[] = [10, 20, 30];
            print(arr[0]);
            print(arr[2]);
        }
        '''
        output = _compile_and_run(source)
        lines = output.split('\n')
        assert lines[0] == '10'
        assert lines[1] == '30'

    def test_array_index_assign(self):
        source = '''
        fn main(): void {
            let arr: int[] = [10, 20, 30];
            arr[1] = 99;
            print(arr[1]);
        }
        '''
        output = _compile_and_run(source)
        assert output == '99'

    def test_array_len(self):
        source = '''
        fn main(): void {
            let arr: int[] = [10, 20, 30, 40, 50];
            print(len(arr));
        }
        '''
        output = _compile_and_run(source)
        assert output == '5'

    def test_array_empty(self):
        source = '''
        fn main(): void {
            let arr: int[];
            print(len(arr));
        }
        '''
        output = _compile_and_run(source)
        assert output == '0'

    def test_array_while_loop(self):
        source = '''
        fn main(): void {
            let arr: int[] = [1, 2, 3, 4, 5];
            let sum: int = 0;
            let i: int = 0;
            while i < len(arr) {
                sum = sum + arr[i];
                i = i + 1;
            }
            print(sum);
        }
        '''
        output = _compile_and_run(source)
        assert output == '15'

    def test_array_float(self):
        source = '''
        fn main(): void {
            let arr: float[] = [1.5, 2.5, 3.5];
            print(arr[1]);
        }
        '''
        output = _compile_and_run(source)
        assert '2.5' in output


class TestE2EDict:
    """字典端到端测试"""

    def test_dict_literal_and_print(self):
        source = '''
        fn main(): void {
            let d: string:int = {"a": 1, "b": 2};
            print(d);
        }
        '''
        output = _compile_and_run(source)
        assert 'a' in output
        assert 'b' in output

    def test_dict_index_access(self):
        source = '''
        fn main(): void {
            let d: string:int = {"x": 10, "y": 20};
            print(d["x"]);
            print(d["y"]);
        }
        '''
        output = _compile_and_run(source)
        lines = output.split('\n')
        assert lines[0] == '10'
        assert lines[1] == '20'

    def test_dict_index_assign(self):
        source = '''
        fn main(): void {
            let d: string:int = {"a": 1};
            d["b"] = 42;
            print(d["b"]);
        }
        '''
        output = _compile_and_run(source)
        assert output == '42'

    def test_dict_update_existing_key(self):
        source = '''
        fn main(): void {
            let d: string:int = {"key": 10};
            d["key"] = 99;
            print(d["key"]);
        }
        '''
        output = _compile_and_run(source)
        assert output == '99'

    def test_dict_len(self):
        source = '''
        fn main(): void {
            let d: string:int = {"a": 1, "b": 2, "c": 3};
            print(len(d));
        }
        '''
        output = _compile_and_run(source)
        assert output == '3'

    def test_dict_has(self):
        source = '''
        fn main(): void {
            let d: string:int = {"hello": 1, "world": 2};
            print(has(d, "hello"));
            print(has(d, "missing"));
        }
        '''
        output = _compile_and_run(source)
        lines = output.split('\n')
        assert lines[0] == 'true'
        assert lines[1] == 'false'

    def test_dict_empty(self):
        source = '''
        fn main(): void {
            let d: string:int;
            print(len(d));
        }
        '''
        output = _compile_and_run(source)
        assert output == '0'

    def test_dict_int_keys(self):
        source = '''
        fn main(): void {
            let d: int:string = {1: "one", 2: "two"};
            print(d[1]);
            print(d[2]);
        }
        '''
        output = _compile_and_run(source)
        lines = output.split('\n')
        assert lines[0] == 'one'
        assert lines[1] == 'two'
