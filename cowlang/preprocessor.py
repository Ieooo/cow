"""
CowLang 预处理器
处理 include 指令，将引用的文件内容合并到主文件中
"""

import os
from cowlang.lexer import Lexer, TokenType
from cowlang.parser import Parser
from cowlang.ast import Program, FuncDef


class PreprocessError(Exception):
    pass


class Preprocessor:
    def __init__(self, search_paths: list[str] = None):
        self.search_paths = search_paths or ['.']
        self.included_files: set[str] = set()  # 防止循环引用

    def process(self, source: str, file_path: str = None) -> Program:
        """
        处理 include 指令，返回合并后的 Program AST
        """
        if file_path:
            abs_path = os.path.abspath(file_path)
            self.included_files.add(abs_path)

        # 先解析当前文件
        lexer = Lexer(source)
        tokens = lexer.tokenize()
        parser = Parser(tokens)
        program = parser.parse()

        # 处理 include 语句
        merged_functions = list(program.functions)
        for include_stmt in program.includes:
            included_program = self._include_file(include_stmt.path, file_path)
            # 合并函数，避免重复
            for func in included_program.functions:
                if any(f.name == func.name for f in merged_functions):
                    raise PreprocessError(f"Duplicate function '{func.name}' from include '{include_stmt.path}'")
                merged_functions.append(func)

        return Program(functions=merged_functions, includes=[])

    def _include_file(self, include_path: str, current_file: str = None) -> Program:
        """加载并解析 include 文件"""
        # 查找文件
        resolved_path = self._resolve_path(include_path, current_file)

        abs_path = os.path.abspath(resolved_path)
        if abs_path in self.included_files:
            return Program()  # 已经 include 过，跳过
        self.included_files.add(abs_path)

        # 读取文件
        try:
            with open(resolved_path, 'r', encoding='utf-8') as f:
                source = f.read()
        except FileNotFoundError:
            raise PreprocessError(f"Include file not found: {include_path}")
        except IOError as e:
            raise PreprocessError(f"Error reading include file '{include_path}': {e}")

        # 解析
        lexer = Lexer(source)
        tokens = lexer.tokenize()
        parser = Parser(tokens)
        program = parser.parse()

        # 递归处理 include
        merged_functions = list(program.functions)
        for inc in program.includes:
            included_program = self._include_file(inc.path, resolved_path)
            for func in included_program.functions:
                if any(f.name == func.name for f in merged_functions):
                    raise PreprocessError(f"Duplicate function '{func.name}' from include '{inc.path}'")
                merged_functions.append(func)

        return Program(functions=merged_functions, includes=[])

    def _resolve_path(self, include_path: str, current_file: str = None) -> str:
        """解析 include 路径"""
        # 如果是绝对路径
        if os.path.isabs(include_path):
            return include_path

        # 相对于当前文件目录
        if current_file:
            current_dir = os.path.dirname(os.path.abspath(current_file))
            candidate = os.path.join(current_dir, include_path)
            if os.path.exists(candidate):
                return candidate

        # 在搜索路径中查找
        for search_path in self.search_paths:
            candidate = os.path.join(search_path, include_path)
            if os.path.exists(candidate):
                return candidate

        raise PreprocessError(f"Cannot resolve include path: {include_path}")
