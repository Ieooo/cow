"""
CowLang 语义分析器
进行类型检查和作用域解析
"""

from cowlang.ast import *


class SemanticError(Exception):
    def __init__(self, message: str, node=None):
        super().__init__(f"Semantic error: {message}")
        self.node = node


class SymbolTable:
    """简单的符号表，支持作用域嵌套"""

    def __init__(self, parent=None):
        self.symbols: dict[str, TypeAnnotation] = {}
        self.parent = parent

    def define(self, name: str, type_annotation: TypeAnnotation):
        if name in self.symbols:
            raise SemanticError(f"Variable '{name}' already defined in this scope")
        self.symbols[name] = type_annotation

    def lookup(self, name: str) -> Optional[TypeAnnotation]:
        if name in self.symbols:
            return self.symbols[name]
        if self.parent:
            return self.parent.lookup(name)
        return None

    def child(self) -> 'SymbolTable':
        return SymbolTable(parent=self)


class SemanticAnalyzer:
    def __init__(self):
        self.global_scope = SymbolTable()
        self.current_scope = self.global_scope
        self.functions: dict[str, FuncDef] = {}
        self.errors: list[str] = []

    def error(self, message: str):
        self.errors.append(message)

    def analyze(self, program: Program):
        # 注册内置函数
        self._register_builtins()

        # 注册所有函数
        for func in program.functions:
            if func.name in self.functions:
                self.error(f"Function '{func.name}' already defined")
            self.functions[func.name] = func

        # 分析每个函数
        for func in program.functions:
            self._analyze_function(func)

        if self.errors:
            raise SemanticError("\n".join(self.errors))

    def _register_builtins(self):
        """注册内置函数"""
        # print 函数 - 接受任意基本类型参数，返回 void
        print_func = FuncDef(
            name='print',
            params=[Param(name='value', type_annotation=CowType.INT)],
            return_type=CowType.VOID,
            body=[]
        )
        self.functions['print'] = print_func

        # len 函数 - 返回数组或字典的长度
        len_func = FuncDef(
            name='len',
            params=[Param(name='collection', type_annotation=ArrayType(element_type=CowType.INT))],
            return_type=CowType.INT,
            body=[]
        )
        self.functions['len'] = len_func

        # has 函数 - 检查字典是否包含某个键
        has_func = FuncDef(
            name='has',
            params=[
                Param(name='dict', type_annotation=DictType(key_type=CowType.STRING, value_type=CowType.INT)),
                Param(name='key', type_annotation=CowType.STRING),
            ],
            return_type=CowType.BOOL,
            body=[]
        )
        self.functions['has'] = has_func

    def _analyze_function(self, func: FuncDef):
        # 创建函数作用域
        func_scope = self.global_scope.child()
        self.current_scope = func_scope

        # 注册参数
        for param in func.params:
            func_scope.define(param.name, param.type_annotation)

        # 分析函数体
        for stmt in func.body:
            self._analyze_stmt(stmt, func.return_type)

        self.current_scope = self.global_scope

    def _analyze_stmt(self, stmt: Stmt, return_type: TypeAnnotation):
        if isinstance(stmt, LetStmt):
            if stmt.init:
                init_type = self._analyze_expr(stmt.init)
                if init_type and init_type != stmt.type_annotation:
                    self.error(f"Type mismatch in let statement: expected {stmt.type_annotation}, got {init_type}")
            self.current_scope.define(stmt.name, stmt.type_annotation)

        elif isinstance(stmt, AssignStmt):
            var_type = self.current_scope.lookup(stmt.name)
            if var_type is None:
                self.error(f"Undefined variable '{stmt.name}'")
            value_type = self._analyze_expr(stmt.value)
            if var_type and value_type and var_type != value_type:
                self.error(f"Type mismatch in assignment to '{stmt.name}': expected {var_type}, got {value_type}")

        elif isinstance(stmt, IndexAssignStmt):
            obj_type = self._analyze_expr(stmt.obj)
            index_type = self._analyze_expr(stmt.index)
            value_type = self._analyze_expr(stmt.value)

            if isinstance(obj_type, ArrayType):
                if index_type != CowType.INT:
                    self.error(f"Array index must be int, got {index_type}")
                if value_type and value_type != obj_type.element_type:
                    self.error(f"Array element type mismatch: expected {obj_type.element_type}, got {value_type}")
            elif isinstance(obj_type, DictType):
                if index_type and index_type != obj_type.key_type:
                    self.error(f"Dict key type mismatch: expected {obj_type.key_type}, got {index_type}")
                if value_type and value_type != obj_type.value_type:
                    self.error(f"Dict value type mismatch: expected {obj_type.value_type}, got {value_type}")
            else:
                self.error(f"Cannot index-assign to type {obj_type}")

        elif isinstance(stmt, ExprStmt):
            self._analyze_expr(stmt.expr)

        elif isinstance(stmt, IfStmt):
            cond_type = self._analyze_expr(stmt.condition)
            if cond_type and cond_type != CowType.BOOL:
                self.error(f"If condition must be bool, got {cond_type}")
            for s in stmt.then_block:
                self._analyze_stmt(s, return_type)
            if stmt.else_block:
                for s in stmt.else_block:
                    self._analyze_stmt(s, return_type)

        elif isinstance(stmt, WhileStmt):
            cond_type = self._analyze_expr(stmt.condition)
            if cond_type and cond_type != CowType.BOOL:
                self.error(f"While condition must be bool, got {cond_type}")
            for s in stmt.body:
                self._analyze_stmt(s, return_type)

        elif isinstance(stmt, ReturnStmt):
            if stmt.value:
                value_type = self._analyze_expr(stmt.value)
                if value_type and return_type != CowType.VOID and value_type != return_type:
                    self.error(f"Return type mismatch: expected {return_type}, got {value_type}")

        elif isinstance(stmt, IncludeStmt):
            pass  # include 在预处理阶段处理

    def _analyze_expr(self, expr: Expr) -> Optional[TypeAnnotation]:
        if isinstance(expr, IntLiteralExpr):
            return CowType.INT

        if isinstance(expr, FloatLiteralExpr):
            return CowType.FLOAT

        if isinstance(expr, BoolLiteralExpr):
            return CowType.BOOL

        if isinstance(expr, StringLiteralExpr):
            return CowType.STRING

        if isinstance(expr, IdentifierExpr):
            var_type = self.current_scope.lookup(expr.name)
            if var_type is None:
                self.error(f"Undefined variable '{expr.name}'")
                return None
            return var_type

        if isinstance(expr, ArrayLiteralExpr):
            if not expr.elements:
                self.error("Cannot determine type of empty array literal")
                return None
            element_types = [self._analyze_expr(e) for e in expr.elements]
            first_type = element_types[0]
            if first_type is None:
                return None
            for i, et in enumerate(element_types[1:], 1):
                if et and et != first_type:
                    self.error(f"Array element type mismatch at index {i}: expected {first_type}, got {et}")
                    return None
            return ArrayType(element_type=first_type)

        if isinstance(expr, DictLiteralExpr):
            if not expr.pairs:
                self.error("Cannot determine type of empty dict literal")
                return None
            key_types = [self._analyze_expr(k) for k, v in expr.pairs]
            value_types = [self._analyze_expr(v) for k, v in expr.pairs]
            first_key = key_types[0]
            first_val = value_types[0]
            if first_key is None or first_val is None:
                return None
            for i, (kt, vt) in enumerate(zip(key_types[1:], value_types[1:])):
                if kt and kt != first_key:
                    self.error(f"Dict key type mismatch at pair {i+1}: expected {first_key}, got {kt}")
                    return None
                if vt and vt != first_val:
                    self.error(f"Dict value type mismatch at pair {i+1}: expected {first_val}, got {vt}")
                    return None
            return DictType(key_type=first_key, value_type=first_val)

        if isinstance(expr, IndexAccessExpr):
            obj_type = self._analyze_expr(expr.obj)
            index_type = self._analyze_expr(expr.index)
            if obj_type is None:
                return None
            if isinstance(obj_type, ArrayType):
                if index_type and index_type != CowType.INT:
                    self.error(f"Array index must be int, got {index_type}")
                return obj_type.element_type
            if isinstance(obj_type, DictType):
                if index_type and index_type != obj_type.key_type:
                    self.error(f"Dict key type mismatch: expected {obj_type.key_type}, got {index_type}")
                return obj_type.value_type
            self.error(f"Cannot index into type {obj_type}")
            return None

        if isinstance(expr, BinaryExpr):
            left_type = self._analyze_expr(expr.left)
            right_type = self._analyze_expr(expr.right)

            if left_type is None or right_type is None:
                return None

            # 算术运算
            if expr.op in ('+', '-', '*', '/', '%'):
                if left_type == CowType.STRING and right_type == CowType.STRING and expr.op == '+':
                    return CowType.STRING  # 字符串拼接
                if left_type in (CowType.INT, CowType.FLOAT) and right_type in (CowType.INT, CowType.FLOAT):
                    if left_type == CowType.FLOAT or right_type == CowType.FLOAT:
                        return CowType.FLOAT
                    return CowType.INT
                self.error(f"Cannot apply '{expr.op}' to {left_type} and {right_type}")
                return None

            # 比较运算
            if expr.op in ('==', '!=', '<', '>', '<=', '>='):
                if left_type == CowType.STRING and right_type == CowType.STRING:
                    if expr.op in ('==', '!='):
                        return CowType.BOOL
                    self.error(f"Cannot apply '{expr.op}' to string types")
                    return None
                if left_type in (CowType.INT, CowType.FLOAT) and right_type in (CowType.INT, CowType.FLOAT):
                    return CowType.BOOL
                if left_type == CowType.BOOL and right_type == CowType.BOOL:
                    if expr.op in ('==', '!='):
                        return CowType.BOOL
                self.error(f"Cannot compare {left_type} and {right_type}")
                return None

            # 逻辑运算
            if expr.op in ('&&', '||'):
                if left_type == CowType.BOOL and right_type == CowType.BOOL:
                    return CowType.BOOL
                self.error(f"Logical operator '{expr.op}' requires bool operands, got {left_type} and {right_type}")
                return None

        if isinstance(expr, UnaryExpr):
            operand_type = self._analyze_expr(expr.operand)
            if operand_type is None:
                return None
            if expr.op == '-':
                if operand_type in (CowType.INT, CowType.FLOAT):
                    return operand_type
                self.error(f"Cannot negate {operand_type}")
                return None
            if expr.op == '!':
                if operand_type == CowType.BOOL:
                    return CowType.BOOL
                self.error(f"Cannot apply '!' to {operand_type}")
                return None

        if isinstance(expr, CallExpr):
            # 内置函数 print 放宽类型检查
            if expr.callee == 'print':
                if len(expr.args) != 1:
                    self.error(f"Function 'print' expects 1 argument, got {len(expr.args)}")
                    return None
                self._analyze_expr(expr.args[0])
                return CowType.VOID

            # 内置函数 len
            if expr.callee == 'len':
                if len(expr.args) != 1:
                    self.error(f"Function 'len' expects 1 argument, got {len(expr.args)}")
                    return None
                arg_type = self._analyze_expr(expr.args[0])
                if arg_type and not isinstance(arg_type, (ArrayType, DictType)):
                    self.error(f"Function 'len' expects array or dict, got {arg_type}")
                return CowType.INT

            # 内置函数 has
            if expr.callee == 'has':
                if len(expr.args) != 2:
                    self.error(f"Function 'has' expects 2 arguments, got {len(expr.args)}")
                    return None
                dict_type = self._analyze_expr(expr.args[0])
                key_type = self._analyze_expr(expr.args[1])
                if dict_type and not isinstance(dict_type, DictType):
                    self.error(f"Function 'has' expects dict as first argument, got {dict_type}")
                if dict_type and key_type and isinstance(dict_type, DictType) and key_type != dict_type.key_type:
                    self.error(f"Function 'has' key type mismatch: expected {dict_type.key_type}, got {key_type}")
                return CowType.BOOL

            if expr.callee not in self.functions:
                self.error(f"Undefined function '{expr.callee}'")
                return None
            func = self.functions[expr.callee]
            if len(expr.args) != len(func.params):
                self.error(f"Function '{expr.callee}' expects {len(func.params)} arguments, got {len(expr.args)}")
                return None
            for i, (arg, param) in enumerate(zip(expr.args, func.params)):
                arg_type = self._analyze_expr(arg)
                if arg_type and arg_type != param.type_annotation:
                    self.error(f"Argument {i+1} of '{expr.callee}': expected {param.type_annotation}, got {arg_type}")
            return func.return_type

        return None
