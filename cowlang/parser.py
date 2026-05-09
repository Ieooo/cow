"""
CowLang 语法分析器 (Parser)
将 Token 流转换为 AST
"""

from cowlang.lexer import Token, TokenType, Lexer
from cowlang.ast import *


class ParserError(Exception):
    def __init__(self, message: str, token: Token):
        super().__init__(f"Parse error at line {token.line}, column {token.column}: {message} (got {token.type.name} '{token.value}')")
        self.token = token


class Parser:
    def __init__(self, tokens: list[Token]):
        self.tokens = tokens
        self.pos = 0

    def _current(self) -> Token:
        return self.tokens[self.pos]

    def _peek(self) -> Token:
        if self.pos + 1 < len(self.tokens):
            return self.tokens[self.pos + 1]
        return self.tokens[self.pos]

    def _advance(self) -> Token:
        token = self.tokens[self.pos]
        if self.pos < len(self.tokens) - 1:
            self.pos += 1
        return token

    def _expect(self, token_type: TokenType) -> Token:
        token = self._current()
        if token.type != token_type:
            raise ParserError(f"Expected {token_type.name}", token)
        return self._advance()

    def _match(self, *types: TokenType) -> Optional[Token]:
        if self._current().type in types:
            return self._advance()
        return None

    def _check(self, token_type: TokenType) -> bool:
        return self._current().type == token_type

    # ─── 类型解析 ───

    def _parse_type(self) -> TypeAnnotation:
        token = self._current()
        base_type_map = {
            TokenType.INT_TYPE: CowType.INT,
            TokenType.FLOAT_TYPE: CowType.FLOAT,
            TokenType.BOOL_TYPE: CowType.BOOL,
            TokenType.STRING_TYPE: CowType.STRING,
            TokenType.VOID_TYPE: CowType.VOID,
        }
        if token.type in base_type_map:
            self._advance()
            base_type = base_type_map[token.type]

            # 检查是否是数组类型：int[]
            if self._check(TokenType.LBRACKET) and self._peek().type == TokenType.RBRACKET:
                self._advance()  # [
                self._advance()  # ]
                return ArrayType(element_type=base_type)

            # 检查是否是字典类型：string:int
            if self._check(TokenType.COLON):
                self._advance()  # :
                value_type_token = self._current()
                if value_type_token.type in base_type_map:
                    self._advance()
                    value_type = base_type_map[value_type_token.type]
                    # 检查 value_type 后是否也有 []
                    if self._check(TokenType.LBRACKET) and self._peek().type == TokenType.RBRACKET:
                        self._advance()  # [
                        self._advance()  # ]
                        return DictType(key_type=base_type, value_type=ArrayType(element_type=value_type))
                    return DictType(key_type=base_type, value_type=value_type)
                raise ParserError("Expected value type after ':' in dict type", value_type_token)

            return base_type
        raise ParserError("Expected type (int, float, bool, string, void)", token)

    # ─── 表达式解析 ───

    def _parse_expression(self) -> Expr:
        return self._parse_or()

    def _parse_or(self) -> Expr:
        left = self._parse_and()
        while self._check(TokenType.OR):
            op = self._advance().value
            right = self._parse_and()
            left = BinaryExpr(op='||', left=left, right=right)
        return left

    def _parse_and(self) -> Expr:
        left = self._parse_equality()
        while self._check(TokenType.AND):
            op = self._advance().value
            right = self._parse_equality()
            left = BinaryExpr(op='&&', left=left, right=right)
        return left

    def _parse_equality(self) -> Expr:
        left = self._parse_comparison()
        while True:
            if self._check(TokenType.EQ):
                op = self._advance().value
                right = self._parse_comparison()
                left = BinaryExpr(op='==', left=left, right=right)
            elif self._check(TokenType.NEQ):
                op = self._advance().value
                right = self._parse_comparison()
                left = BinaryExpr(op='!=', left=left, right=right)
            else:
                break
        return left

    def _parse_comparison(self) -> Expr:
        left = self._parse_additive()
        while True:
            if self._check(TokenType.LT):
                op = self._advance().value
                right = self._parse_additive()
                left = BinaryExpr(op='<', left=left, right=right)
            elif self._check(TokenType.GT):
                op = self._advance().value
                right = self._parse_additive()
                left = BinaryExpr(op='>', left=left, right=right)
            elif self._check(TokenType.LTE):
                op = self._advance().value
                right = self._parse_additive()
                left = BinaryExpr(op='<=', left=left, right=right)
            elif self._check(TokenType.GTE):
                op = self._advance().value
                right = self._parse_additive()
                left = BinaryExpr(op='>=', left=left, right=right)
            else:
                break
        return left

    def _parse_additive(self) -> Expr:
        left = self._parse_multiplicative()
        while True:
            if self._check(TokenType.PLUS):
                op = self._advance().value
                right = self._parse_multiplicative()
                left = BinaryExpr(op='+', left=left, right=right)
            elif self._check(TokenType.MINUS):
                op = self._advance().value
                right = self._parse_multiplicative()
                left = BinaryExpr(op='-', left=left, right=right)
            else:
                break
        return left

    def _parse_multiplicative(self) -> Expr:
        left = self._parse_unary()
        while True:
            if self._check(TokenType.STAR):
                op = self._advance().value
                right = self._parse_unary()
                left = BinaryExpr(op='*', left=left, right=right)
            elif self._check(TokenType.SLASH):
                op = self._advance().value
                right = self._parse_unary()
                left = BinaryExpr(op='/', left=left, right=right)
            elif self._check(TokenType.PERCENT):
                op = self._advance().value
                right = self._parse_unary()
                left = BinaryExpr(op='%', left=left, right=right)
            else:
                break
        return left

    def _parse_unary(self) -> Expr:
        if self._check(TokenType.MINUS):
            self._advance()
            operand = self._parse_unary()
            return UnaryExpr(op='-', operand=operand)
        if self._check(TokenType.NOT):
            self._advance()
            operand = self._parse_unary()
            return UnaryExpr(op='!', operand=operand)
        return self._parse_postfix()

    def _parse_postfix(self) -> Expr:
        """解析后缀表达式（索引访问）"""
        expr = self._parse_primary()
        while self._check(TokenType.LBRACKET):
            self._advance()  # [
            index = self._parse_expression()
            self._expect(TokenType.RBRACKET)
            expr = IndexAccessExpr(obj=expr, index=index)
        return expr

    def _parse_primary(self) -> Expr:
        token = self._current()

        if token.type == TokenType.INT_LITERAL:
            self._advance()
            return IntLiteralExpr(value=int(token.value))

        if token.type == TokenType.FLOAT_LITERAL:
            self._advance()
            return FloatLiteralExpr(value=float(token.value))

        if token.type == TokenType.BOOL_LITERAL:
            self._advance()
            return BoolLiteralExpr(value=(token.value == 'true'))

        if token.type == TokenType.STRING_LITERAL:
            self._advance()
            return StringLiteralExpr(value=token.value)

        if token.type == TokenType.IDENTIFIER:
            self._advance()
            # 函数调用
            if self._check(TokenType.LPAREN):
                return self._parse_call(token.value)
            return IdentifierExpr(name=token.value)

        if token.type == TokenType.LPAREN:
            self._advance()
            expr = self._parse_expression()
            self._expect(TokenType.RPAREN)
            return expr

        # 数组字面量 [1, 2, 3]
        if token.type == TokenType.LBRACKET:
            return self._parse_array_literal()

        # 字典字面量 {"key": value}
        if token.type == TokenType.LBRACE:
            return self._parse_dict_literal()

        raise ParserError("Expected expression", token)

    def _parse_array_literal(self) -> ArrayLiteralExpr:
        self._expect(TokenType.LBRACKET)
        elements = []
        if not self._check(TokenType.RBRACKET):
            elements.append(self._parse_expression())
            while self._match(TokenType.COMMA):
                elements.append(self._parse_expression())
        self._expect(TokenType.RBRACKET)
        return ArrayLiteralExpr(elements=elements)

    def _parse_dict_literal(self) -> DictLiteralExpr:
        self._expect(TokenType.LBRACE)
        pairs = []
        if not self._check(TokenType.RBRACE):
            key = self._parse_expression()
            self._expect(TokenType.COLON)
            value = self._parse_expression()
            pairs.append((key, value))
            while self._match(TokenType.COMMA):
                key = self._parse_expression()
                self._expect(TokenType.COLON)
                value = self._parse_expression()
                pairs.append((key, value))
        self._expect(TokenType.RBRACE)
        return DictLiteralExpr(pairs=pairs)

    def _parse_call(self, name: str) -> CallExpr:
        self._expect(TokenType.LPAREN)
        args = []
        if not self._check(TokenType.RPAREN):
            args.append(self._parse_expression())
            while self._match(TokenType.COMMA):
                args.append(self._parse_expression())
        self._expect(TokenType.RPAREN)
        return CallExpr(callee=name, args=args)

    # ─── 语句解析 ───

    def _parse_statement(self) -> Stmt:
        if self._check(TokenType.LET):
            return self._parse_let()
        if self._check(TokenType.IF):
            return self._parse_if()
        if self._check(TokenType.WHILE):
            return self._parse_while()
        if self._check(TokenType.RETURN):
            return self._parse_return()
        if self._check(TokenType.INCLUDE):
            return self._parse_include()

        # 赋值或表达式语句
        return self._parse_assign_or_expr()

    def _parse_let(self) -> LetStmt:
        self._expect(TokenType.LET)
        name_token = self._expect(TokenType.IDENTIFIER)
        self._expect(TokenType.COLON)
        type_annotation = self._parse_type()

        init = None
        if self._match(TokenType.ASSIGN):
            init = self._parse_expression()

        self._expect(TokenType.SEMICOLON)
        return LetStmt(name=name_token.value, type_annotation=type_annotation, init=init)

    def _parse_if(self) -> IfStmt:
        self._expect(TokenType.IF)
        # 括号是可选的
        has_paren = self._match(TokenType.LPAREN) is not None
        condition = self._parse_expression()
        if has_paren:
            self._expect(TokenType.RPAREN)

        then_block = self._parse_block()

        else_block = None
        if self._match(TokenType.ELSE):
            else_block = self._parse_block()

        return IfStmt(condition=condition, then_block=then_block, else_block=else_block)

    def _parse_while(self) -> WhileStmt:
        self._expect(TokenType.WHILE)
        # 括号是可选的
        has_paren = self._match(TokenType.LPAREN) is not None
        condition = self._parse_expression()
        if has_paren:
            self._expect(TokenType.RPAREN)

        body = self._parse_block()
        return WhileStmt(condition=condition, body=body)

    def _parse_return(self) -> ReturnStmt:
        self._expect(TokenType.RETURN)
        value = None
        if not self._check(TokenType.SEMICOLON):
            value = self._parse_expression()
        self._expect(TokenType.SEMICOLON)
        return ReturnStmt(value=value)

    def _parse_include(self) -> IncludeStmt:
        self._expect(TokenType.INCLUDE)
        path_token = self._expect(TokenType.STRING_LITERAL)
        self._expect(TokenType.SEMICOLON)
        return IncludeStmt(path=path_token.value)

    def _parse_assign_or_expr(self) -> Stmt:
        # 解析表达式（可能包含索引访问）
        expr = self._parse_expression()

        # 检查是否是赋值
        if self._check(TokenType.ASSIGN):
            self._advance()  # 跳过 =
            value = self._parse_expression()
            self._expect(TokenType.SEMICOLON)

            # 简单变量赋值
            if isinstance(expr, IdentifierExpr):
                return AssignStmt(name=expr.name, value=value)

            # 索引赋值 arr[i] = val  或  dict["key"] = val
            if isinstance(expr, IndexAccessExpr):
                return IndexAssignStmt(obj=expr.obj, index=expr.index, value=value)

            raise ParserError("Invalid assignment target", self._current())

        # 否则就是表达式语句
        self._expect(TokenType.SEMICOLON)
        return ExprStmt(expr=expr)

    def _parse_block(self) -> list[Stmt]:
        self._expect(TokenType.LBRACE)
        stmts = []
        while not self._check(TokenType.RBRACE) and not self._check(TokenType.EOF):
            stmts.append(self._parse_statement())
        self._expect(TokenType.RBRACE)
        return stmts

    # ─── 函数解析 ───

    def _parse_function(self) -> FuncDef:
        self._expect(TokenType.FN)
        name_token = self._expect(TokenType.IDENTIFIER)
        self._expect(TokenType.LPAREN)

        params = []
        if not self._check(TokenType.RPAREN):
            param_name = self._expect(TokenType.IDENTIFIER)
            self._expect(TokenType.COLON)
            param_type = self._parse_type()
            params.append(Param(name=param_name.value, type_annotation=param_type))
            while self._match(TokenType.COMMA):
                param_name = self._expect(TokenType.IDENTIFIER)
                self._expect(TokenType.COLON)
                param_type = self._parse_type()
                params.append(Param(name=param_name.value, type_annotation=param_type))

        self._expect(TokenType.RPAREN)

        # 返回类型
        return_type = CowType.VOID
        if self._match(TokenType.COLON):
            return_type = self._parse_type()

        body = self._parse_block()
        return FuncDef(name=name_token.value, params=params, return_type=return_type, body=body)

    # ─── 程序解析 ───

    def parse(self) -> Program:
        program = Program()
        while not self._check(TokenType.EOF):
            if self._check(TokenType.INCLUDE):
                program.includes.append(self._parse_include())
            elif self._check(TokenType.FN):
                program.functions.append(self._parse_function())
            else:
                raise ParserError("Expected function definition or include", self._current())
        return program
