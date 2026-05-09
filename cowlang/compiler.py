"""
CowLang 编译器主模块
协调词法分析、语法分析、语义分析、代码生成的完整编译流程
"""

import os
import sys
import subprocess
import tempfile

from cowlang.lexer import Lexer, LexerError
from cowlang.parser import Parser, ParserError
from cowlang.semantic import SemanticAnalyzer, SemanticError
from cowlang.preprocessor import Preprocessor, PreprocessError
from cowlang.codegen import CodeGenerator, CodeGenError


class CompilerError(Exception):
    pass


class Compiler:
    def __init__(self, search_paths: list[str] = None, verbose: bool = False):
        self.search_paths = search_paths or ['.']
        self.verbose = verbose

    def compile_source(self, source: str, file_path: str = None) -> str:
        """编译源代码，返回 LLVM IR"""
        try:
            # 1. 预处理（处理 include）
            if self.verbose:
                print("[1/4] Preprocessing...")
            preprocessor = Preprocessor(search_paths=self.search_paths)
            program = preprocessor.process(source, file_path)

            # 2. 语义分析
            if self.verbose:
                print("[2/4] Semantic analysis...")
            analyzer = SemanticAnalyzer()
            analyzer.analyze(program)

            # 3. 代码生成
            if self.verbose:
                print("[3/4] Code generation...")
            codegen = CodeGenerator()
            llvm_ir = codegen.generate(program)

            if self.verbose:
                print("[4/4] Done!")

            return llvm_ir

        except LexerError as e:
            raise CompilerError(f"Lexer error: {e}")
        except ParserError as e:
            raise CompilerError(f"Parser error: {e}")
        except SemanticError as e:
            raise CompilerError(f"Semantic error: {e}")
        except PreprocessError as e:
            raise CompilerError(f"Preprocess error: {e}")
        except CodeGenError as e:
            raise CompilerError(f"Code generation error: {e}")

    def compile_file(self, file_path: str) -> str:
        """编译文件，返回 LLVM IR"""
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                source = f.read()
        except FileNotFoundError:
            raise CompilerError(f"File not found: {file_path}")
        except IOError as e:
            raise CompilerError(f"Error reading file: {e}")

        return self.compile_source(source, file_path)

    def compile_to_executable(self, file_path: str, output_path: str = None) -> str:
        """编译文件为可执行文件"""
        if output_path is None:
            base, _ = os.path.splitext(file_path)
            output_path = base

        # 生成 LLVM IR
        llvm_ir = self.compile_file(file_path)

        # 写入临时 .ll 文件
        with tempfile.NamedTemporaryFile(mode='w', suffix='.ll', delete=False) as f:
            f.write(llvm_ir)
            ll_path = f.name

        try:
            # 使用 clang 编译为可执行文件
            result = subprocess.run(
                ['clang', ll_path, '-o', output_path, '-lm'],
                capture_output=True,
                text=True
            )
            if result.returncode != 0:
                raise CompilerError(f"Linking failed:\n{result.stderr}")

            if self.verbose:
                print(f"Executable generated: {output_path}")

            return output_path
        finally:
            # 清理临时文件
            if os.path.exists(ll_path):
                os.unlink(ll_path)

    def compile_to_object(self, file_path: str, output_path: str = None) -> str:
        """编译文件为目标文件 (.o)"""
        if output_path is None:
            base, _ = os.path.splitext(file_path)
            output_path = base + '.o'

        # 生成 LLVM IR
        llvm_ir = self.compile_file(file_path)

        # 写入临时 .ll 文件
        with tempfile.NamedTemporaryFile(mode='w', suffix='.ll', delete=False) as f:
            f.write(llvm_ir)
            ll_path = f.name

        try:
            # 使用 clang 编译为目标文件
            result = subprocess.run(
                ['clang', '-c', ll_path, '-o', output_path],
                capture_output=True,
                text=True
            )
            if result.returncode != 0:
                raise CompilerError(f"Compilation failed:\n{result.stderr}")

            return output_path
        finally:
            if os.path.exists(ll_path):
                os.unlink(ll_path)
