# CowLang - A simple programming language with LLVM backend
#
# Supported types: int, float, bool, string, void
# Supported syntax: let, if/else, while, fn, return, include
# Backend: LLVM (via llvmlite)

from cowlang.lexer import Lexer, Token, TokenType
from cowlang.parser import Parser
from cowlang.ast import *
from cowlang.semantic import SemanticAnalyzer
from cowlang.preprocessor import Preprocessor
from cowlang.codegen import CodeGenerator
from cowlang.compiler import Compiler

__version__ = "0.1.0"
