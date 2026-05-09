"""
CowLang 词法分析器 (Lexer)
将源代码字符串转换为 Token 流
"""

from enum import Enum, auto
from dataclasses import dataclass


class TokenType(Enum):
    # 字面量
    INT_LITERAL = auto()
    FLOAT_LITERAL = auto()
    BOOL_LITERAL = auto()
    STRING_LITERAL = auto()

    # 标识符和关键字
    IDENTIFIER = auto()

    # 关键字
    LET = auto()        # let
    IF = auto()         # if
    ELSE = auto()       # else
    WHILE = auto()      # while
    FN = auto()         # fn
    RETURN = auto()     # return
    INCLUDE = auto()    # include

    # 类型关键字
    INT_TYPE = auto()     # int
    FLOAT_TYPE = auto()   # float
    BOOL_TYPE = auto()    # bool
    STRING_TYPE = auto()  # string
    VOID_TYPE = auto()    # void
    ARRAY_TYPE = auto()   # [] (数组类型后缀)
    DICT_TYPE = auto()    # : (字典类型分隔符，如 string:int)

    # 运算符
    PLUS = auto()        # +
    MINUS = auto()       # -
    STAR = auto()        # *
    SLASH = auto()       # /
    PERCENT = auto()     # %
    ASSIGN = auto()      # =
    EQ = auto()          # ==
    NEQ = auto()         # !=
    LT = auto()          # <
    GT = auto()          # >
    LTE = auto()         # <=
    GTE = auto()         # >=
    AND = auto()         # &&
    OR = auto()          # ||
    NOT = auto()         # !

    # 分隔符
    LPAREN = auto()     # (
    RPAREN = auto()     # )
    LBRACE = auto()     # {
    RBRACE = auto()     # }
    LBRACKET = auto()   # [
    RBRACKET = auto()   # ]
    COMMA = auto()      # ,
    COLON = auto()      # :
    SEMICOLON = auto()  # ;

    # 特殊
    EOF = auto()


@dataclass
class Token:
    type: TokenType
    value: str
    line: int
    column: int

    def __repr__(self):
        return f"Token({self.type.name}, {self.value!r}, line={self.line}, col={self.column})"


# 关键字映射表
KEYWORDS = {
    'let': TokenType.LET,
    'if': TokenType.IF,
    'else': TokenType.ELSE,
    'while': TokenType.WHILE,
    'fn': TokenType.FN,
    'return': TokenType.RETURN,
    'include': TokenType.INCLUDE,
    'int': TokenType.INT_TYPE,
    'float': TokenType.FLOAT_TYPE,
    'bool': TokenType.BOOL_TYPE,
    'string': TokenType.STRING_TYPE,
    'void': TokenType.VOID_TYPE,
    'true': TokenType.BOOL_LITERAL,
    'false': TokenType.BOOL_LITERAL,
}


class LexerError(Exception):
    def __init__(self, message: str, line: int, column: int):
        super().__init__(f"Lexer error at line {line}, column {column}: {message}")
        self.line = line
        self.column = column


class Lexer:
    def __init__(self, source: str):
        self.source = source
        self.pos = 0
        self.line = 1
        self.column = 1
        self.tokens: list[Token] = []

    def _peek(self) -> str:
        if self.pos < len(self.source):
            return self.source[self.pos]
        return '\0'

    def _advance(self) -> str:
        ch = self.source[self.pos]
        self.pos += 1
        if ch == '\n':
            self.line += 1
            self.column = 1
        else:
            self.column += 1
        return ch

    def _match(self, expected: str) -> bool:
        if self.pos < len(self.source) and self.source[self.pos] == expected:
            self._advance()
            return True
        return False

    def _skip_whitespace_and_comments(self):
        while self.pos < len(self.source):
            ch = self._peek()
            if ch in (' ', '\t', '\r', '\n'):
                self._advance()
            elif ch == '/' and self.pos + 1 < len(self.source) and self.source[self.pos + 1] == '/':
                # 单行注释
                self._advance()  # /
                self._advance()  # /
                while self.pos < len(self.source) and self._peek() != '\n':
                    self._advance()
            elif ch == '/' and self.pos + 1 < len(self.source) and self.source[self.pos + 1] == '*':
                # 多行注释
                self._advance()  # /
                self._advance()  # *
                while self.pos + 1 < len(self.source):
                    if self._peek() == '*' and self.source[self.pos + 1] == '/':
                        self._advance()  # *
                        self._advance()  # /
                        break
                    self._advance()
            else:
                break

    def _read_string(self) -> Token:
        line, col = self.line, self.column
        self._advance()  # 跳过开头的 "
        result = []
        while self.pos < len(self.source) and self._peek() != '"':
            ch = self._advance()
            if ch == '\\':
                if self.pos < len(self.source):
                    escape = self._advance()
                    escape_map = {
                        'n': '\n', 't': '\t', 'r': '\r',
                        '\\': '\\', '"': '"', '0': '\0'
                    }
                    result.append(escape_map.get(escape, escape))
            else:
                result.append(ch)
        if self.pos >= len(self.source):
            raise LexerError("Unterminated string literal", line, col)
        self._advance()  # 跳过结尾的 "
        return Token(TokenType.STRING_LITERAL, ''.join(result), line, col)

    def _read_number(self) -> Token:
        line, col = self.line, self.column
        result = []
        is_float = False

        while self.pos < len(self.source) and (self._peek().isdigit() or self._peek() == '.'):
            ch = self._peek()
            if ch == '.':
                if is_float:
                    break  # 第二个小数点，停止
                # 检查后面是否有数字
                if self.pos + 1 < len(self.source) and self.source[self.pos + 1].isdigit():
                    is_float = True
                else:
                    break  # 可能是方法调用等，不作为小数点
            result.append(self._advance())

        value = ''.join(result)
        if is_float:
            return Token(TokenType.FLOAT_LITERAL, value, line, col)
        else:
            return Token(TokenType.INT_LITERAL, value, line, col)

    def _read_identifier(self) -> Token:
        line, col = self.line, self.column
        result = []
        while self.pos < len(self.source) and (self._peek().isalnum() or self._peek() == '_'):
            result.append(self._advance())
        value = ''.join(result)
        token_type = KEYWORDS.get(value, TokenType.IDENTIFIER)
        return Token(token_type, value, line, col)

    def tokenize(self) -> list[Token]:
        self.tokens = []
        while self.pos < len(self.source):
            self._skip_whitespace_and_comments()
            if self.pos >= len(self.source):
                break

            ch = self._peek()
            line, col = self.line, self.column

            if ch == '"':
                self.tokens.append(self._read_string())
            elif ch.isdigit():
                self.tokens.append(self._read_number())
            elif ch.isalpha() or ch == '_':
                self.tokens.append(self._read_identifier())
            elif ch == '+':
                self._advance()
                self.tokens.append(Token(TokenType.PLUS, '+', line, col))
            elif ch == '-':
                self._advance()
                self.tokens.append(Token(TokenType.MINUS, '-', line, col))
            elif ch == '*':
                self._advance()
                self.tokens.append(Token(TokenType.STAR, '*', line, col))
            elif ch == '/':
                self._advance()
                self.tokens.append(Token(TokenType.SLASH, '/', line, col))
            elif ch == '%':
                self._advance()
                self.tokens.append(Token(TokenType.PERCENT, '%', line, col))
            elif ch == '=':
                self._advance()
                if self._match('='):
                    self.tokens.append(Token(TokenType.EQ, '==', line, col))
                else:
                    self.tokens.append(Token(TokenType.ASSIGN, '=', line, col))
            elif ch == '!':
                self._advance()
                if self._match('='):
                    self.tokens.append(Token(TokenType.NEQ, '!=', line, col))
                else:
                    self.tokens.append(Token(TokenType.NOT, '!', line, col))
            elif ch == '<':
                self._advance()
                if self._match('='):
                    self.tokens.append(Token(TokenType.LTE, '<=', line, col))
                else:
                    self.tokens.append(Token(TokenType.LT, '<', line, col))
            elif ch == '>':
                self._advance()
                if self._match('='):
                    self.tokens.append(Token(TokenType.GTE, '>=', line, col))
                else:
                    self.tokens.append(Token(TokenType.GT, '>', line, col))
            elif ch == '&':
                self._advance()
                if self._match('&'):
                    self.tokens.append(Token(TokenType.AND, '&&', line, col))
                else:
                    raise LexerError("Expected '&&' for logical AND", line, col)
            elif ch == '|':
                self._advance()
                if self._match('|'):
                    self.tokens.append(Token(TokenType.OR, '||', line, col))
                else:
                    raise LexerError("Expected '||' for logical OR", line, col)
            elif ch == '(':
                self._advance()
                self.tokens.append(Token(TokenType.LPAREN, '(', line, col))
            elif ch == ')':
                self._advance()
                self.tokens.append(Token(TokenType.RPAREN, ')', line, col))
            elif ch == '{':
                self._advance()
                self.tokens.append(Token(TokenType.LBRACE, '{', line, col))
            elif ch == '}':
                self._advance()
                self.tokens.append(Token(TokenType.RBRACE, '}', line, col))
            elif ch == '[':
                self._advance()
                self.tokens.append(Token(TokenType.LBRACKET, '[', line, col))
            elif ch == ']':
                self._advance()
                self.tokens.append(Token(TokenType.RBRACKET, ']', line, col))
            elif ch == ',':
                self._advance()
                self.tokens.append(Token(TokenType.COMMA, ',', line, col))
            elif ch == ':':
                self._advance()
                self.tokens.append(Token(TokenType.COLON, ':', line, col))
            elif ch == ';':
                self._advance()
                self.tokens.append(Token(TokenType.SEMICOLON, ';', line, col))
            else:
                raise LexerError(f"Unexpected character: {ch!r}", line, col)

        self.tokens.append(Token(TokenType.EOF, '', self.line, self.column))
        return self.tokens
