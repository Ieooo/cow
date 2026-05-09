"""
CowLang 词法分析器测试
"""

import pytest
from cowlang.lexer import Lexer, TokenType, LexerError


class TestLexer:
    def test_int_literal(self):
        tokens = Lexer("42").tokenize()
        assert tokens[0].type == TokenType.INT_LITERAL
        assert tokens[0].value == "42"

    def test_float_literal(self):
        tokens = Lexer("3.14").tokenize()
        assert tokens[0].type == TokenType.FLOAT_LITERAL
        assert tokens[0].value == "3.14"

    def test_bool_literal(self):
        tokens = Lexer("true false").tokenize()
        assert tokens[0].type == TokenType.BOOL_LITERAL
        assert tokens[0].value == "true"
        assert tokens[1].type == TokenType.BOOL_LITERAL
        assert tokens[1].value == "false"

    def test_string_literal(self):
        tokens = Lexer('"hello world"').tokenize()
        assert tokens[0].type == TokenType.STRING_LITERAL
        assert tokens[0].value == "hello world"

    def test_string_escape(self):
        tokens = Lexer(r'"hello\nworld"').tokenize()
        assert tokens[0].type == TokenType.STRING_LITERAL
        assert tokens[0].value == "hello\nworld"

    def test_keywords(self):
        source = "let if else while fn return include int float bool string void"
        tokens = Lexer(source).tokenize()
        expected = [
            TokenType.LET, TokenType.IF, TokenType.ELSE, TokenType.WHILE,
            TokenType.FN, TokenType.RETURN, TokenType.INCLUDE,
            TokenType.INT_TYPE, TokenType.FLOAT_TYPE, TokenType.BOOL_TYPE,
            TokenType.STRING_TYPE, TokenType.VOID_TYPE,
        ]
        for i, expected_type in enumerate(expected):
            assert tokens[i].type == expected_type, f"Token {i}: expected {expected_type}, got {tokens[i].type}"

    def test_operators(self):
        source = "+ - * / % = == != < > <= >= && || !"
        tokens = Lexer(source).tokenize()
        expected = [
            TokenType.PLUS, TokenType.MINUS, TokenType.STAR, TokenType.SLASH,
            TokenType.PERCENT, TokenType.ASSIGN, TokenType.EQ, TokenType.NEQ,
            TokenType.LT, TokenType.GT, TokenType.LTE, TokenType.GTE,
            TokenType.AND, TokenType.OR, TokenType.NOT,
        ]
        for i, expected_type in enumerate(expected):
            assert tokens[i].type == expected_type

    def test_delimiters(self):
        source = "( ) { } , : ;"
        tokens = Lexer(source).tokenize()
        expected = [
            TokenType.LPAREN, TokenType.RPAREN,
            TokenType.LBRACE, TokenType.RBRACE,
            TokenType.COMMA, TokenType.COLON, TokenType.SEMICOLON,
        ]
        for i, expected_type in enumerate(expected):
            assert tokens[i].type == expected_type

    def test_identifier(self):
        tokens = Lexer("myVar _test123").tokenize()
        assert tokens[0].type == TokenType.IDENTIFIER
        assert tokens[0].value == "myVar"
        assert tokens[1].type == TokenType.IDENTIFIER
        assert tokens[1].value == "_test123"

    def test_single_line_comment(self):
        tokens = Lexer("42 // this is a comment\n43").tokenize()
        assert tokens[0].type == TokenType.INT_LITERAL
        assert tokens[0].value == "42"
        assert tokens[1].type == TokenType.INT_LITERAL
        assert tokens[1].value == "43"

    def test_multi_line_comment(self):
        tokens = Lexer("42 /* comment */ 43").tokenize()
        assert tokens[0].type == TokenType.INT_LITERAL
        assert tokens[0].value == "42"
        assert tokens[1].type == TokenType.INT_LITERAL
        assert tokens[1].value == "43"

    def test_eof(self):
        tokens = Lexer("42").tokenize()
        assert tokens[-1].type == TokenType.EOF

    def test_unexpected_character(self):
        with pytest.raises(LexerError):
            Lexer("@").tokenize()

    def test_unterminated_string(self):
        with pytest.raises(LexerError):
            Lexer('"hello').tokenize()

    def test_line_tracking(self):
        source = "a\nb\nc"
        tokens = Lexer(source).tokenize()
        assert tokens[0].line == 1
        assert tokens[1].line == 2
        assert tokens[2].line == 3

    def test_complex_expression(self):
        source = 'let x: int = 10 + 20 * 3;'
        tokens = Lexer(source).tokenize()
        assert tokens[0].type == TokenType.LET
        assert tokens[1].type == TokenType.IDENTIFIER
        assert tokens[2].type == TokenType.COLON
        assert tokens[3].type == TokenType.INT_TYPE
        assert tokens[4].type == TokenType.ASSIGN
        assert tokens[5].type == TokenType.INT_LITERAL
        assert tokens[6].type == TokenType.PLUS
        assert tokens[7].type == TokenType.INT_LITERAL
        assert tokens[8].type == TokenType.STAR
        assert tokens[9].type == TokenType.INT_LITERAL
        assert tokens[10].type == TokenType.SEMICOLON
