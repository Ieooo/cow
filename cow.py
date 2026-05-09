"""
CowLang 编译器命令行入口
"""

import sys
import argparse

from cowlang.compiler import Compiler, CompilerError


def main():
    parser = argparse.ArgumentParser(
        description='CowLang Compiler - A simple programming language with LLVM backend',
        prog='cow'
    )
    parser.add_argument('input', help='Input source file (.cow)')
    parser.add_argument('-o', '--output', help='Output file path')
    parser.add_argument('--emit-ir', action='store_true', help='Emit LLVM IR instead of executable')
    parser.add_argument('--emit-obj', action='store_true', help='Emit object file instead of executable')
    parser.add_argument('-I', '--include-dir', action='append', default=[], help='Add include search directory')
    parser.add_argument('-v', '--verbose', action='store_true', help='Verbose output')

    args = parser.parse_args()

    compiler = Compiler(search_paths=args.include_dir + ['.'], verbose=args.verbose)

    try:
        if args.emit_ir:
            llvm_ir = compiler.compile_file(args.input)
            if args.output:
                with open(args.output, 'w') as f:
                    f.write(llvm_ir)
            else:
                print(llvm_ir)
        elif args.emit_obj:
            output = compiler.compile_to_object(args.input, args.output)
            if args.verbose:
                print(f"Object file generated: {output}")
        else:
            output = compiler.compile_to_executable(args.input, args.output)
            if args.verbose:
                print(f"Executable generated: {output}")

    except CompilerError as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        print(f"Internal error: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == '__main__':
    main()
