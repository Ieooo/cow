"""
CowLang LLVM IR 代码生成器
使用 llvmlite 将 AST 编译为 LLVM IR
支持数组（动态分配）和字典（简单线性搜索哈希表实现）
"""

from llvmlite import ir, binding
from cowlang.ast import *


class CodeGenError(Exception):
    pass


class CodeGenerator:
    def __init__(self):
        self.module = ir.Module(name='cowlang_module')
        self.module.triple = binding.get_default_triple()

        self.builder: ir.IRBuilder = None
        self.func: ir.Function = None
        self.variables: dict[str, ir.AllocaInstr] = {}
        self._func_defs: dict[str, FuncDef] = {}
        self._struct_types: dict[str, ir.IdentifiedStructType] = {}

        # 类型映射
        self.type_map = {
            CowType.INT: ir.IntType(32),
            CowType.FLOAT: ir.FloatType(),
            CowType.BOOL: ir.IntType(1),
            CowType.STRING: ir.IntType(8).as_pointer(),
            CowType.VOID: ir.VoidType(),
        }

        self._declare_c_functions()

    def _declare_c_functions(self):
        # printf
        printf_ty = ir.FunctionType(ir.IntType(32), [ir.IntType(8).as_pointer()], var_arg=True)
        self.printf = ir.Function(self.module, printf_ty, name='printf')

        # puts
        puts_ty = ir.FunctionType(ir.IntType(32), [ir.IntType(8).as_pointer()])
        self.puts = ir.Function(self.module, puts_ty, name='puts')

        # malloc
        malloc_ty = ir.FunctionType(ir.IntType(8).as_pointer(), [ir.IntType(32)])
        self.malloc = ir.Function(self.module, malloc_ty, name='malloc')

        # free
        free_ty = ir.FunctionType(ir.VoidType(), [ir.IntType(8).as_pointer()])
        self.free = ir.Function(self.module, free_ty, name='free')

        # strcmp
        strcmp_ty = ir.FunctionType(ir.IntType(32), [ir.IntType(8).as_pointer(), ir.IntType(8).as_pointer()])
        self.strcmp = ir.Function(self.module, strcmp_ty, name='strcmp')

    def _cowtype_to_llvm(self, cow_type: TypeAnnotation) -> ir.Type:
        if isinstance(cow_type, CowType):
            return self.type_map[cow_type]
        if isinstance(cow_type, ArrayType):
            return self._get_array_struct_type(cow_type).as_pointer()
        if isinstance(cow_type, DictType):
            return self._get_dict_struct_type(cow_type).as_pointer()
        raise CodeGenError(f"Unknown type: {cow_type}")

    def _get_element_llvm_type(self, cow_type: CowType) -> ir.Type:
        if cow_type == CowType.STRING:
            return ir.IntType(8).as_pointer()
        return self.type_map[cow_type]

    def _sizeof_llvm_type(self, llvm_type: ir.Type) -> int:
        if isinstance(llvm_type, ir.IntType):
            return max(llvm_type.width // 8, 1)
        if isinstance(llvm_type, ir.FloatType):
            return 4
        if isinstance(llvm_type, ir.PointerType):
            return 8
        return 8

    def _get_array_struct_type(self, array_type: ArrayType) -> ir.IdentifiedStructType:
        key = f'array_{array_type.element_type.name}'
        if key in self._struct_types:
            return self._struct_types[key]

        struct_type = ir.global_context.get_identified_type(f'cow.array.{array_type.element_type.name}')
        if not struct_type.elements:
            elem_llvm = self._get_element_llvm_type(array_type.element_type)
            struct_type.set_body(ir.IntType(32), ir.IntType(32), elem_llvm.as_pointer())
        self._struct_types[key] = struct_type
        return struct_type

    def _get_dict_struct_type(self, dict_type: DictType) -> ir.IdentifiedStructType:
        key = f'dict_{dict_type.key_type.name}_{dict_type.value_type.name}'
        if key in self._struct_types:
            return self._struct_types[key]

        struct_type = ir.global_context.get_identified_type(f'cow.dict.{dict_type.key_type.name}.{dict_type.value_type.name}')
        if not struct_type.elements:
            key_llvm = self._get_element_llvm_type(dict_type.key_type)
            val_llvm = self._get_element_llvm_type(dict_type.value_type)
            struct_type.set_body(ir.IntType(32), ir.IntType(32), key_llvm.as_pointer(), val_llvm.as_pointer())
        self._struct_types[key] = struct_type
        return struct_type

    def _collect_local_vars(self, stmts: list) -> list[tuple[str, TypeAnnotation]]:
        vars_list = []
        for stmt in stmts:
            if isinstance(stmt, LetStmt):
                vars_list.append((stmt.name, stmt.type_annotation))
            if isinstance(stmt, IfStmt):
                vars_list.extend(self._collect_local_vars(stmt.then_block))
                if stmt.else_block:
                    vars_list.extend(self._collect_local_vars(stmt.else_block))
            if isinstance(stmt, WhileStmt):
                vars_list.extend(self._collect_local_vars(stmt.body))
        return vars_list

    def generate(self, program: Program) -> str:
        for func_def in program.functions:
            self._func_defs[func_def.name] = func_def
        for func_def in program.functions:
            self._codegen_function(func_def)
        return str(self.module)

    def _codegen_function(self, func_def: FuncDef):
        param_types = [self._cowtype_to_llvm(p.type_annotation) for p in func_def.params]
        return_type = self._cowtype_to_llvm(func_def.return_type)
        func_type = ir.FunctionType(return_type, param_types)

        existing = self.module.globals.get(func_def.name)
        if existing is not None:
            if not existing.is_declaration:
                # Already has a full definition, skip
                return
            # Has a forward declaration - verify type matches
            existing_type = existing.function_type
            if existing_type == func_type:
                self.func = existing
            else:
                # Type mismatch - this shouldn't happen in well-typed programs
                # but handle gracefully by creating a new function with modified name
                self.func = ir.Function(self.module, func_type, name=func_def.name + '.impl')
        else:
            self.func = ir.Function(self.module, func_type, name=func_def.name)

        for i, param in enumerate(func_def.params):
            self.func.args[i].name = param.name

        entry_block = self.func.append_basic_block(name='entry')
        self.builder = ir.IRBuilder(entry_block)

        old_vars = self.variables.copy()
        self.variables = {}

        # Alloca for params
        for i, param in enumerate(func_def.params):
            alloca = self.builder.alloca(self._cowtype_to_llvm(param.type_annotation), name=param.name)
            self.variables[param.name] = alloca

        # Alloca for local vars
        local_vars = self._collect_local_vars(func_def.body)
        for var_name, var_type in local_vars:
            if var_name not in self.variables:
                alloca = self.builder.alloca(self._cowtype_to_llvm(var_type), name=var_name)
                self.variables[var_name] = alloca

        # Store params
        for i, param in enumerate(func_def.params):
            self.builder.store(self.func.args[i], self.variables[param.name])

        # Generate body
        for stmt in func_def.body:
            self._codegen_stmt(stmt)

        if not self.builder.block.is_terminated:
            if func_def.return_type == CowType.VOID:
                self.builder.ret_void()
            else:
                self.builder.ret(ir.Constant(self._cowtype_to_llvm(func_def.return_type), 0))

        self.variables = old_vars

    # ─── 语句代码生成 ───

    def _codegen_stmt(self, stmt: Stmt):
        if isinstance(stmt, LetStmt):
            self._codegen_let(stmt)
        elif isinstance(stmt, AssignStmt):
            self._codegen_assign(stmt)
        elif isinstance(stmt, IndexAssignStmt):
            self._codegen_index_assign(stmt)
        elif isinstance(stmt, ExprStmt):
            self._codegen_expr(stmt.expr)
        elif isinstance(stmt, IfStmt):
            self._codegen_if(stmt)
        elif isinstance(stmt, WhileStmt):
            self._codegen_while(stmt)
        elif isinstance(stmt, ReturnStmt):
            self._codegen_return(stmt)
        elif isinstance(stmt, IncludeStmt):
            pass
        else:
            raise CodeGenError(f"Unknown statement type: {type(stmt)}")

    def _codegen_let(self, stmt: LetStmt):
        llvm_type = self._cowtype_to_llvm(stmt.type_annotation)
        alloca = self.variables.get(stmt.name)
        if alloca is None:
            alloca = self.builder.alloca(llvm_type, name=stmt.name)
            self.variables[stmt.name] = alloca
        if stmt.init:
            value = self._codegen_expr(stmt.init)
            value = self._coerce_value(value, llvm_type)
            self.builder.store(value, alloca)
        else:
            if isinstance(stmt.type_annotation, ArrayType):
                self.builder.store(self._codegen_array_empty(stmt.type_annotation), alloca)
            elif isinstance(stmt.type_annotation, DictType):
                self.builder.store(self._codegen_dict_empty(stmt.type_annotation), alloca)
            elif llvm_type == ir.FloatType():
                self.builder.store(ir.Constant(llvm_type, 0.0), alloca)
            else:
                self.builder.store(ir.Constant(llvm_type, 0), alloca)

    def _coerce_value(self, value: ir.Value, target_type: ir.Type) -> ir.Value:
        if value.type == target_type:
            return value
        if isinstance(value.type, ir.PointerType) and isinstance(target_type, ir.PointerType):
            return self.builder.bitcast(value, target_type, name='coerce')
        return value

    def _codegen_assign(self, stmt: AssignStmt):
        if stmt.name not in self.variables:
            raise CodeGenError(f"Undefined variable '{stmt.name}'")
        value = self._codegen_expr(stmt.value)
        target_type = self.variables[stmt.name].type.pointee
        value = self._coerce_value(value, target_type)
        self.builder.store(value, self.variables[stmt.name])

    def _codegen_index_assign(self, stmt: IndexAssignStmt):
        obj = self._codegen_expr(stmt.obj)
        index = self._codegen_expr(stmt.index)
        value = self._codegen_expr(stmt.value)

        struct_type = self._get_pointee_struct(obj)
        if struct_type is None:
            raise CodeGenError(f"Cannot index-assign to type {obj.type}")

        if struct_type.name.startswith('cow.array.'):
            # arr[i] = value
            data_ptr = self._struct_field_load(obj, 2)
            elem_ptr = self.builder.gep(data_ptr, [index], name='arr.elem.ptr')
            self.builder.store(value, elem_ptr)
        elif struct_type.name.startswith('cow.dict.'):
            # dict[key] = value: 线性搜索 key, 如果找到就替换，否则追加
            self._codegen_dict_set(obj, index, value, struct_type)
        else:
            raise CodeGenError(f"Cannot index-assign to struct {struct_type.name}")

    def _codegen_dict_set(self, dict_ptr: ir.Value, key: ir.Value, value: ir.Value, struct_type: ir.IdentifiedStructType):
        """字典赋值: dict[key] = value，线性搜索 + 替换或追加"""
        length = self._struct_field_load(dict_ptr, 1)
        keys = self._struct_field_load(dict_ptr, 2)
        vals = self._struct_field_load(dict_ptr, 3)

        # 线性搜索循环
        loop_bb = self.func.append_basic_block('dict.set.loop')
        body_bb = self.func.append_basic_block('dict.set.body')
        found_bb = self.func.append_basic_block('dict.set.found')
        not_found_bb = self.func.append_basic_block('dict.set.notfound')
        end_bb = self.func.append_basic_block('dict.set.end')

        entry_bb = self.builder.block
        self.builder.branch(loop_bb)

        # Loop header
        self.builder.position_at_start(loop_bb)
        i_phi = self.builder.phi(ir.IntType(32), 'dict.set.i')
        i_phi.add_incoming(ir.Constant(ir.IntType(32), 0), entry_bb)
        loop_cond = self.builder.icmp_signed('<', i_phi, length, name='dict.set.loop.cond')
        self.builder.cbranch(loop_cond, body_bb, not_found_bb)

        # Body: check if keys[i] == key
        self.builder.position_at_start(body_bb)
        key_at_i = self.builder.load(self.builder.gep(keys, [i_phi], name='dict.set.key.ptr'), name='dict.set.key.val')
        match = self._codegen_key_compare(key_at_i, key)
        next_i = self.builder.add(i_phi, ir.Constant(ir.IntType(32), 1), name='dict.set.next.i')
        self.builder.cbranch(match, found_bb, loop_bb)
        i_phi.add_incoming(next_i, body_bb)

        # Found: replace value
        self.builder.position_at_start(found_bb)
        val_ptr = self.builder.gep(vals, [i_phi], name='dict.set.val.ptr')
        self.builder.store(value, val_ptr)
        self.builder.branch(end_bb)

        # Not found: append key-value pair
        self.builder.position_at_start(not_found_bb)
        new_key_ptr = self.builder.gep(keys, [length], name='dict.set.new.key.ptr')
        self.builder.store(key, new_key_ptr)
        new_val_ptr = self.builder.gep(vals, [length], name='dict.set.new.val.ptr')
        self.builder.store(value, new_val_ptr)
        new_len = self.builder.add(length, ir.Constant(ir.IntType(32), 1), name='dict.set.new.len')
        self._struct_field_store(dict_ptr, 1, new_len)
        self.builder.branch(end_bb)

        self.builder.position_at_start(end_bb)

    def _codegen_key_compare(self, key1: ir.Value, key2: ir.Value) -> ir.Value:
        """比较两个 key 是否相等"""
        if isinstance(key1.type, ir.IntType):
            return self.builder.icmp_signed('==', key1, key2, name='key.eq')
        elif isinstance(key1.type, ir.PointerType):
            # 字符串比较: 用 strcmp
            cmp_result = self.builder.call(self.strcmp, [key1, key2], name='key.strcmp')
            return self.builder.icmp_signed('==', cmp_result, ir.Constant(ir.IntType(32), 0), name='key.eq')
        else:
            return self.builder.icmp_signed('==', key1, key2, name='key.eq')

    def _codegen_if(self, stmt: IfStmt):
        condition = self._codegen_expr(stmt.condition)
        then_bb = self.func.append_basic_block('if.then')
        else_bb = self.func.append_basic_block('if.else') if stmt.else_block else None
        merge_bb = self.func.append_basic_block('if.merge')

        if else_bb:
            self.builder.cbranch(condition, then_bb, else_bb)
        else:
            self.builder.cbranch(condition, then_bb, merge_bb)

        self.builder.position_at_start(then_bb)
        for s in stmt.then_block:
            self._codegen_stmt(s)
        if not self.builder.block.is_terminated:
            self.builder.branch(merge_bb)

        if else_bb:
            self.builder.position_at_start(else_bb)
            for s in stmt.else_block:
                self._codegen_stmt(s)
            if not self.builder.block.is_terminated:
                self.builder.branch(merge_bb)

        self.builder.position_at_start(merge_bb)

    def _codegen_while(self, stmt: WhileStmt):
        cond_bb = self.func.append_basic_block('while.cond')
        body_bb = self.func.append_basic_block('while.body')
        end_bb = self.func.append_basic_block('while.end')

        self.builder.branch(cond_bb)

        self.builder.position_at_start(cond_bb)
        condition = self._codegen_expr(stmt.condition)
        self.builder.cbranch(condition, body_bb, end_bb)

        self.builder.position_at_start(body_bb)
        for s in stmt.body:
            self._codegen_stmt(s)
        if not self.builder.block.is_terminated:
            self.builder.branch(cond_bb)

        self.builder.position_at_start(end_bb)

    def _codegen_return(self, stmt: ReturnStmt):
        if stmt.value:
            value = self._codegen_expr(stmt.value)
            self.builder.ret(value)
        else:
            self.builder.ret_void()

    # ─── 表达式代码生成 ───

    def _codegen_expr(self, expr: Expr) -> ir.Value:
        if isinstance(expr, IntLiteralExpr):
            return ir.Constant(ir.IntType(32), expr.value)
        if isinstance(expr, FloatLiteralExpr):
            return ir.Constant(ir.FloatType(), expr.value)
        if isinstance(expr, BoolLiteralExpr):
            return ir.Constant(ir.IntType(1), 1 if expr.value else 0)
        if isinstance(expr, StringLiteralExpr):
            return self._codegen_string(expr.value)
        if isinstance(expr, IdentifierExpr):
            if expr.name not in self.variables:
                raise CodeGenError(f"Undefined variable '{expr.name}'")
            return self.builder.load(self.variables[expr.name], name=expr.name)
        if isinstance(expr, BinaryExpr):
            return self._codegen_binary(expr)
        if isinstance(expr, UnaryExpr):
            return self._codegen_unary(expr)
        if isinstance(expr, CallExpr):
            return self._codegen_call(expr)
        if isinstance(expr, ArrayLiteralExpr):
            return self._codegen_array_literal(expr)
        if isinstance(expr, IndexAccessExpr):
            return self._codegen_index_access(expr)
        if isinstance(expr, DictLiteralExpr):
            return self._codegen_dict_literal(expr)
        raise CodeGenError(f"Unknown expression type: {type(expr)}")

    def _codegen_string(self, value: str) -> ir.Value:
        encoded = value.encode('utf-8') + b'\x00'
        str_type = ir.ArrayType(ir.IntType(8), len(encoded))
        global_name = f'.str.{len(self.module.global_values)}'
        global_var = ir.GlobalVariable(self.module, str_type, name=global_name)
        global_var.global_constant = True
        global_var.linkage = 'private'
        global_var.initializer = ir.Constant(str_type, bytearray(encoded))
        zero = ir.Constant(ir.IntType(32), 0)
        return self.builder.gep(global_var, [zero, zero], name='str.ptr')

    def _codegen_binary(self, expr: BinaryExpr) -> ir.Value:
        if expr.op == '&&':
            left = self._codegen_expr(expr.left)
            right_bb = self.func.append_basic_block('and.rhs')
            merge_bb = self.func.append_basic_block('and.merge')
            current_bb = self.builder.block
            self.builder.cbranch(left, right_bb, merge_bb)
            self.builder.position_at_start(right_bb)
            right = self._codegen_expr(expr.right)
            right_bb = self.builder.block
            self.builder.branch(merge_bb)
            self.builder.position_at_start(merge_bb)
            phi = self.builder.phi(ir.IntType(1), 'and.result')
            phi.add_incoming(ir.Constant(ir.IntType(1), 0), current_bb)
            phi.add_incoming(right, right_bb)
            return phi

        if expr.op == '||':
            left = self._codegen_expr(expr.left)
            right_bb = self.func.append_basic_block('or.rhs')
            merge_bb = self.func.append_basic_block('or.merge')
            current_bb = self.builder.block
            self.builder.cbranch(left, merge_bb, right_bb)
            self.builder.position_at_start(right_bb)
            right = self._codegen_expr(expr.right)
            right_bb = self.builder.block
            self.builder.branch(merge_bb)
            self.builder.position_at_start(merge_bb)
            phi = self.builder.phi(ir.IntType(1), 'or.result')
            phi.add_incoming(ir.Constant(ir.IntType(1), 1), current_bb)
            phi.add_incoming(right, right_bb)
            return phi

        left = self._codegen_expr(expr.left)
        right = self._codegen_expr(expr.right)

        if expr.op == '+':
            if isinstance(left.type, ir.FloatType) or isinstance(right.type, ir.FloatType):
                left = self._to_float(left)
                right = self._to_float(right)
                return self.builder.fadd(left, right, name='add.tmp')
            return self.builder.add(left, right, name='add.tmp')
        if expr.op == '-':
            if isinstance(left.type, ir.FloatType) or isinstance(right.type, ir.FloatType):
                left = self._to_float(left)
                right = self._to_float(right)
                return self.builder.fsub(left, right, name='sub.tmp')
            return self.builder.sub(left, right, name='sub.tmp')
        if expr.op == '*':
            if isinstance(left.type, ir.FloatType) or isinstance(right.type, ir.FloatType):
                left = self._to_float(left)
                right = self._to_float(right)
                return self.builder.fmul(left, right, name='mul.tmp')
            return self.builder.mul(left, right, name='mul.tmp')
        if expr.op == '/':
            if isinstance(left.type, ir.FloatType) or isinstance(right.type, ir.FloatType):
                left = self._to_float(left)
                right = self._to_float(right)
                return self.builder.fdiv(left, right, name='div.tmp')
            return self.builder.sdiv(left, right, name='div.tmp')
        if expr.op == '%':
            if isinstance(left.type, ir.FloatType) or isinstance(right.type, ir.FloatType):
                left = self._to_float(left)
                right = self._to_float(right)
                return self.builder.frem(left, right, name='mod.tmp')
            return self.builder.srem(left, right, name='mod.tmp')

        if expr.op == '==':
            if isinstance(left.type, ir.FloatType):
                return self.builder.fcmp_ordered('==', left, right, name='eq.tmp')
            return self.builder.icmp_signed('==', left, right, name='eq.tmp')
        if expr.op == '!=':
            if isinstance(left.type, ir.FloatType):
                return self.builder.fcmp_ordered('!=', left, right, name='neq.tmp')
            return self.builder.icmp_signed('!=', left, right, name='neq.tmp')
        if expr.op == '<':
            if isinstance(left.type, ir.FloatType):
                return self.builder.fcmp_ordered('<', left, right, name='lt.tmp')
            return self.builder.icmp_signed('<', left, right, name='lt.tmp')
        if expr.op == '>':
            if isinstance(left.type, ir.FloatType):
                return self.builder.fcmp_ordered('>', left, right, name='gt.tmp')
            return self.builder.icmp_signed('>', left, right, name='gt.tmp')
        if expr.op == '<=':
            if isinstance(left.type, ir.FloatType):
                return self.builder.fcmp_ordered('<=', left, right, name='lte.tmp')
            return self.builder.icmp_signed('<=', left, right, name='lte.tmp')
        if expr.op == '>=':
            if isinstance(left.type, ir.FloatType):
                return self.builder.fcmp_ordered('>=', left, right, name='gte.tmp')
            return self.builder.icmp_signed('>=', left, right, name='gte.tmp')

        raise CodeGenError(f"Unknown binary operator: {expr.op}")

    def _codegen_unary(self, expr: UnaryExpr) -> ir.Value:
        operand = self._codegen_expr(expr.operand)
        if expr.op == '-':
            if isinstance(operand.type, ir.FloatType):
                return self.builder.fneg(operand, name='neg.tmp')
            return self.builder.neg(operand, name='neg.tmp')
        if expr.op == '!':
            return self.builder.not_(operand, name='not.tmp')
        raise CodeGenError(f"Unknown unary operator: {expr.op}")

    def _codegen_call(self, expr: CallExpr) -> ir.Value:
        if expr.callee == 'print':
            return self._codegen_print(expr.args)
        if expr.callee == 'len':
            return self._codegen_len(expr.args)
        if expr.callee == 'has':
            return self._codegen_has(expr.args)

        callee_func = self.module.globals.get(expr.callee)
        if callee_func is None:
            if expr.callee in self._func_defs:
                func_def = self._func_defs[expr.callee]
                param_types = [self._cowtype_to_llvm(p.type_annotation) for p in func_def.params]
                return_type = self._cowtype_to_llvm(func_def.return_type)
                func_type = ir.FunctionType(return_type, param_types)
                callee_func = ir.Function(self.module, func_type, name=func_def.name)
            else:
                raise CodeGenError(f"Undefined function '{expr.callee}'")

        args = [self._codegen_expr(arg) for arg in expr.args]
        return self.builder.call(callee_func, args, name='call.tmp')

    # ─── 辅助方法 ───

    def _get_pointee_struct(self, ptr: ir.Value) -> Optional[ir.IdentifiedStructType]:
        """如果指针指向一个已识别的结构体，返回其类型"""
        if isinstance(ptr.type, ir.PointerType) and isinstance(ptr.type.pointee, ir.IdentifiedStructType):
            return ptr.type.pointee
        return None

    def _struct_field_ptr(self, struct_ptr: ir.Value, field_index: int) -> ir.Value:
        """获取结构体字段的指针"""
        return self.builder.gep(struct_ptr, [
            ir.Constant(ir.IntType(32), 0),
            ir.Constant(ir.IntType(32), field_index),
        ], name=f'field.{field_index}.ptr')

    def _struct_field_load(self, struct_ptr: ir.Value, field_index: int) -> ir.Value:
        """加载结构体字段"""
        ptr = self._struct_field_ptr(struct_ptr, field_index)
        return self.builder.load(ptr, name=f'field.{field_index}.val')

    def _struct_field_store(self, struct_ptr: ir.Value, field_index: int, value: ir.Value):
        """存储到结构体字段"""
        ptr = self._struct_field_ptr(struct_ptr, field_index)
        self.builder.store(value, ptr)

    # ─── 数组代码生成 ───

    def _codegen_array_empty(self, array_type: ArrayType) -> ir.Value:
        struct_type = self._get_array_struct_type(array_type)
        elem_llvm = self._get_element_llvm_type(array_type.element_type)
        elem_size = self._sizeof_llvm_type(elem_llvm)
        default_capacity = 16

        # Allocate struct
        struct_size = self._sizeof_llvm_type(struct_type)
        raw = self.builder.call(self.malloc, [ir.Constant(ir.IntType(32), max(struct_size, 48))], name='arr.malloc')
        struct_ptr = self.builder.bitcast(raw, struct_type.as_pointer(), name='arr.struct')

        # capacity
        self._struct_field_store(struct_ptr, 0, ir.Constant(ir.IntType(32), default_capacity))
        # length = 0
        self._struct_field_store(struct_ptr, 1, ir.Constant(ir.IntType(32), 0))
        # data
        data_raw = self.builder.call(self.malloc, [ir.Constant(ir.IntType(32), default_capacity * elem_size)], name='arr.data.malloc')
        data_ptr = self.builder.bitcast(data_raw, elem_llvm.as_pointer(), name='arr.data')
        self._struct_field_store(struct_ptr, 2, data_ptr)

        return struct_ptr

    def _codegen_array_literal(self, expr: ArrayLiteralExpr) -> ir.Value:
        if not expr.elements:
            raise CodeGenError("Empty array literal needs type annotation")

        elem_values = [self._codegen_expr(e) for e in expr.elements]
        count = len(elem_values)
        elem_llvm_type = elem_values[0].type
        capacity = max(count, 16)

        # We need to find or create the matching struct type
        # Find by element type
        struct_type = None
        for key, st in self._struct_types.items():
            if key.startswith('array_') and st.elements[2] == elem_llvm_type.as_pointer():
                struct_type = st
                break

        if struct_type is None:
            # Create a generic one
            struct_type = ir.global_context.get_identified_type(f'cow.array.anon.{len(self._struct_types)}')
            struct_type.set_body(ir.IntType(32), ir.IntType(32), elem_llvm_type.as_pointer())
            self._struct_types[f'array_anon_{len(self._struct_types)}'] = struct_type

        # Allocate struct
        raw = self.builder.call(self.malloc, [ir.Constant(ir.IntType(32), 48)], name='arr.malloc')
        struct_ptr = self.builder.bitcast(raw, struct_type.as_pointer(), name='arr.struct')

        self._struct_field_store(struct_ptr, 0, ir.Constant(ir.IntType(32), capacity))
        self._struct_field_store(struct_ptr, 1, ir.Constant(ir.IntType(32), count))

        elem_size = self._sizeof_llvm_type(elem_llvm_type)
        data_raw = self.builder.call(self.malloc, [ir.Constant(ir.IntType(32), capacity * elem_size)], name='arr.data.malloc')
        data_ptr = self.builder.bitcast(data_raw, elem_llvm_type.as_pointer(), name='arr.data')
        self._struct_field_store(struct_ptr, 2, data_ptr)

        for i, val in enumerate(elem_values):
            elem_ptr = self.builder.gep(data_ptr, [ir.Constant(ir.IntType(32), i)], name=f'arr.elem.{i}')
            self.builder.store(val, elem_ptr)

        return struct_ptr

    # ─── 字典代码生成 ───

    def _codegen_dict_empty(self, dict_type: DictType) -> ir.Value:
        struct_type = self._get_dict_struct_type(dict_type)
        key_llvm = self._get_element_llvm_type(dict_type.key_type)
        val_llvm = self._get_element_llvm_type(dict_type.value_type)
        default_capacity = 16

        raw = self.builder.call(self.malloc, [ir.Constant(ir.IntType(32), 48)], name='dict.malloc')
        struct_ptr = self.builder.bitcast(raw, struct_type.as_pointer(), name='dict.struct')

        self._struct_field_store(struct_ptr, 0, ir.Constant(ir.IntType(32), default_capacity))
        self._struct_field_store(struct_ptr, 1, ir.Constant(ir.IntType(32), 0))

        key_size = self._sizeof_llvm_type(key_llvm)
        keys_raw = self.builder.call(self.malloc, [ir.Constant(ir.IntType(32), default_capacity * key_size)], name='dict.keys.malloc')
        keys_ptr = self.builder.bitcast(keys_raw, key_llvm.as_pointer(), name='dict.keys')
        self._struct_field_store(struct_ptr, 2, keys_ptr)

        val_size = self._sizeof_llvm_type(val_llvm)
        vals_raw = self.builder.call(self.malloc, [ir.Constant(ir.IntType(32), default_capacity * val_size)], name='dict.vals.malloc')
        vals_ptr = self.builder.bitcast(vals_raw, val_llvm.as_pointer(), name='dict.vals')
        self._struct_field_store(struct_ptr, 3, vals_ptr)

        return struct_ptr

    def _codegen_dict_literal(self, expr: DictLiteralExpr) -> ir.Value:
        if not expr.pairs:
            raise CodeGenError("Empty dict literal needs type annotation")

        key_values = []
        for key_expr, val_expr in expr.pairs:
            k = self._codegen_expr(key_expr)
            v = self._codegen_expr(val_expr)
            key_values.append((k, v))

        count = len(key_values)
        key_llvm_type = key_values[0][0].type
        val_llvm_type = key_values[0][1].type
        capacity = max(count, 16)

        # Find matching struct type
        struct_type = None
        for key, st in self._struct_types.items():
            if key.startswith('dict_') and len(st.elements) == 4:
                if st.elements[2] == key_llvm_type.as_pointer() and st.elements[3] == val_llvm_type.as_pointer():
                    struct_type = st
                    break

        if struct_type is None:
            struct_type = ir.global_context.get_identified_type(f'cow.dict.anon.{len(self._struct_types)}')
            struct_type.set_body(ir.IntType(32), ir.IntType(32), key_llvm_type.as_pointer(), val_llvm_type.as_pointer())
            self._struct_types[f'dict_anon_{len(self._struct_types)}'] = struct_type

        raw = self.builder.call(self.malloc, [ir.Constant(ir.IntType(32), 48)], name='dict.malloc')
        struct_ptr = self.builder.bitcast(raw, struct_type.as_pointer(), name='dict.struct')

        self._struct_field_store(struct_ptr, 0, ir.Constant(ir.IntType(32), capacity))
        self._struct_field_store(struct_ptr, 1, ir.Constant(ir.IntType(32), count))

        key_size = self._sizeof_llvm_type(key_llvm_type)
        keys_raw = self.builder.call(self.malloc, [ir.Constant(ir.IntType(32), capacity * key_size)], name='dict.keys.malloc')
        keys_ptr = self.builder.bitcast(keys_raw, key_llvm_type.as_pointer(), name='dict.keys')
        self._struct_field_store(struct_ptr, 2, keys_ptr)

        val_size = self._sizeof_llvm_type(val_llvm_type)
        vals_raw = self.builder.call(self.malloc, [ir.Constant(ir.IntType(32), capacity * val_size)], name='dict.vals.malloc')
        vals_ptr = self.builder.bitcast(vals_raw, val_llvm_type.as_pointer(), name='dict.vals')
        self._struct_field_store(struct_ptr, 3, vals_ptr)

        for i, (key_val, val_val) in enumerate(key_values):
            k_ptr = self.builder.gep(keys_ptr, [ir.Constant(ir.IntType(32), i)], name=f'dict.key.{i}')
            self.builder.store(key_val, k_ptr)
            v_ptr = self.builder.gep(vals_ptr, [ir.Constant(ir.IntType(32), i)], name=f'dict.val.{i}')
            self.builder.store(val_val, v_ptr)

        return struct_ptr

    # ─── 索引访问代码生成 ───

    def _codegen_index_access(self, expr: IndexAccessExpr) -> ir.Value:
        obj = self._codegen_expr(expr.obj)
        index = self._codegen_expr(expr.index)

        struct_type = self._get_pointee_struct(obj)
        if struct_type is None:
            raise CodeGenError(f"Cannot index into type {obj.type}")

        if struct_type.name.startswith('cow.array.'):
            data_ptr = self._struct_field_load(obj, 2)
            elem_ptr = self.builder.gep(data_ptr, [index], name='arr.elem')
            return self.builder.load(elem_ptr, name='arr.elem.val')

        elif struct_type.name.startswith('cow.dict.'):
            # 字典线性搜索
            return self._codegen_dict_get(obj, index, struct_type)

        raise CodeGenError(f"Cannot index into struct {struct_type.name}")

    def _codegen_dict_get(self, dict_ptr: ir.Value, key: ir.Value, struct_type: ir.IdentifiedStructType) -> ir.Value:
        """字典索引访问: 线性搜索 key"""
        length = self._struct_field_load(dict_ptr, 1)
        keys = self._struct_field_load(dict_ptr, 2)
        vals = self._struct_field_load(dict_ptr, 3)

        # Value type from struct
        val_ptr_type = struct_type.elements[3]  # value array pointer type
        val_elem_type = val_ptr_type.pointee     # value element type

        loop_bb = self.func.append_basic_block('dict.get.loop')
        body_bb = self.func.append_basic_block('dict.get.body')
        found_bb = self.func.append_basic_block('dict.get.found')
        not_found_bb = self.func.append_basic_block('dict.get.notfound')
        end_bb = self.func.append_basic_block('dict.get.end')

        entry_bb = self.builder.block
        self.builder.branch(loop_bb)

        # Loop header
        self.builder.position_at_start(loop_bb)
        i_phi = self.builder.phi(ir.IntType(32), 'dict.get.i')
        i_phi.add_incoming(ir.Constant(ir.IntType(32), 0), entry_bb)
        loop_cond = self.builder.icmp_signed('<', i_phi, length, name='dict.get.cond')
        self.builder.cbranch(loop_cond, body_bb, not_found_bb)

        # Body: compare key
        self.builder.position_at_start(body_bb)
        current_key = self.builder.load(
            self.builder.gep(keys, [i_phi], name='dict.get.key.ptr'),
            name='dict.get.key.val'
        )
        match = self._codegen_key_compare(current_key, key)
        next_i = self.builder.add(i_phi, ir.Constant(ir.IntType(32), 1), name='dict.get.next')
        self.builder.cbranch(match, found_bb, loop_bb)
        i_phi.add_incoming(next_i, body_bb)

        # Found: return value at index i
        self.builder.position_at_start(found_bb)
        val_ptr = self.builder.gep(vals, [i_phi], name='dict.get.val.ptr')
        found_val = self.builder.load(val_ptr, name='dict.get.val')
        self.builder.branch(end_bb)

        # Not found: return default value
        self.builder.position_at_start(not_found_bb)
        if isinstance(val_elem_type, ir.PointerType):
            default_val = ir.Constant(val_elem_type, None)
        else:
            default_val = ir.Constant(val_elem_type, 0)
        self.builder.branch(end_bb)

        # End: phi merge
        self.builder.position_at_start(end_bb)
        result_phi = self.builder.phi(val_elem_type, 'dict.get.result')
        result_phi.add_incoming(found_val, found_bb)
        result_phi.add_incoming(default_val, not_found_bb)

        return result_phi

    # ─── 内置函数 ───

    def _codegen_len(self, args: list[Expr]) -> ir.Value:
        if not args:
            raise CodeGenError("len() requires 1 argument")
        obj = self._codegen_expr(args[0])
        struct_type = self._get_pointee_struct(obj)
        if struct_type is None:
            raise CodeGenError(f"len() not supported for type {obj.type}")
        return self._struct_field_load(obj, 1)

    def _codegen_has(self, args: list[Expr]) -> ir.Value:
        if len(args) != 2:
            raise CodeGenError("has() requires 2 arguments")
        dict_obj = self._codegen_expr(args[0])
        search_key = self._codegen_expr(args[1])

        struct_type = self._get_pointee_struct(dict_obj)
        if struct_type is None or not struct_type.name.startswith('cow.dict.'):
            raise CodeGenError(f"has() requires dict argument")

        length = self._struct_field_load(dict_obj, 1)
        keys = self._struct_field_load(dict_obj, 2)

        loop_bb = self.func.append_basic_block('has.loop')
        body_bb = self.func.append_basic_block('has.body')
        found_bb = self.func.append_basic_block('has.found')
        not_found_bb = self.func.append_basic_block('has.notfound')
        end_bb = self.func.append_basic_block('has.end')

        entry_bb = self.builder.block
        self.builder.branch(loop_bb)

        self.builder.position_at_start(loop_bb)
        i_phi = self.builder.phi(ir.IntType(32), 'has.i')
        i_phi.add_incoming(ir.Constant(ir.IntType(32), 0), entry_bb)
        loop_cond = self.builder.icmp_signed('<', i_phi, length, name='has.cond')
        self.builder.cbranch(loop_cond, body_bb, not_found_bb)

        self.builder.position_at_start(body_bb)
        current_key = self.builder.load(
            self.builder.gep(keys, [i_phi], name='has.key.ptr'),
            name='has.key.val'
        )
        match = self._codegen_key_compare(current_key, search_key)
        next_i = self.builder.add(i_phi, ir.Constant(ir.IntType(32), 1), name='has.next')
        self.builder.cbranch(match, found_bb, loop_bb)
        i_phi.add_incoming(next_i, body_bb)

        self.builder.position_at_start(found_bb)
        self.builder.branch(end_bb)

        self.builder.position_at_start(not_found_bb)
        self.builder.branch(end_bb)

        self.builder.position_at_start(end_bb)
        result_phi = self.builder.phi(ir.IntType(1), 'has.result')
        result_phi.add_incoming(ir.Constant(ir.IntType(1), 1), found_bb)
        result_phi.add_incoming(ir.Constant(ir.IntType(1), 0), not_found_bb)

        return result_phi

    def _codegen_print(self, args: list[Expr]) -> ir.Value:
        if not args:
            raise CodeGenError("print() requires at least one argument")

        value = self._codegen_expr(args[0])

        if isinstance(value.type, ir.IntType) and value.type.width == 32:
            fmt = self._codegen_string("%d\n")
            return self.builder.call(self.printf, [fmt, value], name='print.int')

        elif isinstance(value.type, ir.FloatType):
            double_val = self.builder.fpext(value, ir.DoubleType(), name='dbl')
            fmt = self._codegen_string("%f\n")
            return self.builder.call(self.printf, [fmt, double_val], name='print.float')

        elif isinstance(value.type, ir.IntType) and value.type.width == 1:
            true_str = self._codegen_string("true\n")
            false_str = self._codegen_string("false\n")
            result = self.builder.select(value, true_str, false_str, name='bool.str')
            return self.builder.call(self.printf, [result], name='print.bool')

        elif isinstance(value.type, ir.PointerType):
            if isinstance(value.type.pointee, ir.IntType) and value.type.pointee.width == 8:
                fmt = self._codegen_string("%s\n")
                return self.builder.call(self.printf, [fmt, value], name='print.str')
            elif isinstance(value.type.pointee, ir.IdentifiedStructType):
                struct_name = value.type.pointee.name
                if struct_name.startswith('cow.array'):
                    return self._codegen_print_array(value)
                elif struct_name.startswith('cow.dict'):
                    return self._codegen_print_dict(value)
                else:
                    fmt = self._codegen_string("<struct>\n")
                    return self.builder.call(self.printf, [fmt], name='print.struct')

        raise CodeGenError(f"Cannot print type: {value.type}")

    def _codegen_print_array(self, arr_ptr: ir.Value) -> ir.Value:
        length = self._struct_field_load(arr_ptr, 1)
        data_ptr = self._struct_field_load(arr_ptr, 2)

        fmt = self._codegen_string("[")
        self.builder.call(self.printf, [fmt], name='parr.lbracket')

        cond_bb = self.func.append_basic_block('parr.cond')
        body_bb = self.func.append_basic_block('parr.body')
        end_bb = self.func.append_basic_block('parr.end')

        entry_bb = self.builder.block
        self.builder.branch(cond_bb)

        self.builder.position_at_start(cond_bb)
        i_phi = self.builder.phi(ir.IntType(32), 'parr.i')
        i_phi.add_incoming(ir.Constant(ir.IntType(32), 0), entry_bb)
        cond = self.builder.icmp_signed('<', i_phi, length, name='parr.cond')
        self.builder.cbranch(cond, body_bb, end_bb)

        self.builder.position_at_start(body_bb)
        is_first = self.builder.icmp_signed('==', i_phi, ir.Constant(ir.IntType(32), 0), name='parr.isfirst')
        comma_fmt = self._codegen_string(", ")
        empty_fmt = self._codegen_string("")
        sep = self.builder.select(is_first, empty_fmt, comma_fmt, name='parr.sep')
        self.builder.call(self.printf, [sep], name='parr.comma')

        elem_ptr = self.builder.gep(data_ptr, [i_phi], name='parr.elem')
        elem_val = self.builder.load(elem_ptr, name='parr.elem.val')

        # Determine element type from data pointer
        elem_type = data_ptr.type.pointee
        if isinstance(elem_type, ir.IntType) and elem_type.width == 32:
            elem_fmt = self._codegen_string("%d")
            self.builder.call(self.printf, [elem_fmt, elem_val], name='parr.elem.print')
        elif isinstance(elem_type, ir.FloatType):
            dbl = self.builder.fpext(elem_val, ir.DoubleType(), name='parr.dbl')
            elem_fmt = self._codegen_string("%f")
            self.builder.call(self.printf, [elem_fmt, dbl], name='parr.elem.print')
        elif isinstance(elem_type, ir.IntType) and elem_type.width == 1:
            t_str = self._codegen_string("true")
            f_str = self._codegen_string("false")
            s = self.builder.select(elem_val, t_str, f_str, name='parr.bool')
            self.builder.call(self.printf, [s], name='parr.elem.print')
        elif isinstance(elem_type, ir.PointerType):
            elem_fmt = self._codegen_string("%s")
            self.builder.call(self.printf, [elem_fmt, elem_val], name='parr.elem.print')

        next_i = self.builder.add(i_phi, ir.Constant(ir.IntType(32), 1), name='parr.next')
        i_phi.add_incoming(next_i, body_bb)
        self.builder.branch(cond_bb)

        self.builder.position_at_start(end_bb)
        fmt = self._codegen_string("]\n")
        return self.builder.call(self.printf, [fmt], name='parr.rbracket')

    def _codegen_print_dict(self, dict_ptr: ir.Value) -> ir.Value:
        length = self._struct_field_load(dict_ptr, 1)
        keys_ptr = self._struct_field_load(dict_ptr, 2)
        vals_ptr = self._struct_field_load(dict_ptr, 3)

        fmt = self._codegen_string("{")
        self.builder.call(self.printf, [fmt], name='pdict.lbrace')

        cond_bb = self.func.append_basic_block('pdict.cond')
        body_bb = self.func.append_basic_block('pdict.body')
        end_bb = self.func.append_basic_block('pdict.end')

        entry_bb = self.builder.block
        self.builder.branch(cond_bb)

        self.builder.position_at_start(cond_bb)
        i_phi = self.builder.phi(ir.IntType(32), 'pdict.i')
        i_phi.add_incoming(ir.Constant(ir.IntType(32), 0), entry_bb)
        cond = self.builder.icmp_signed('<', i_phi, length, name='pdict.cond')
        self.builder.cbranch(cond, body_bb, end_bb)

        self.builder.position_at_start(body_bb)
        is_first = self.builder.icmp_signed('==', i_phi, ir.Constant(ir.IntType(32), 0), name='pdict.isfirst')
        comma_fmt = self._codegen_string(", ")
        empty_fmt = self._codegen_string("")
        sep = self.builder.select(is_first, empty_fmt, comma_fmt, name='pdict.sep')
        self.builder.call(self.printf, [sep], name='pdict.comma')

        # Print key
        key_ptr = self.builder.gep(keys_ptr, [i_phi], name='pdict.key')
        key_val = self.builder.load(key_ptr, name='pdict.key.val')
        key_type = keys_ptr.type.pointee
        if isinstance(key_type, ir.IntType) and key_type.width == 32:
            key_fmt = self._codegen_string("%d")
            self.builder.call(self.printf, [key_fmt, key_val], name='pdict.key.print')
        elif isinstance(key_type, ir.PointerType):
            key_fmt = self._codegen_string("%s")
            self.builder.call(self.printf, [key_fmt, key_val], name='pdict.key.print')

        colon_fmt = self._codegen_string(": ")
        self.builder.call(self.printf, [colon_fmt], name='pdict.colon')

        # Print value
        val_ptr = self.builder.gep(vals_ptr, [i_phi], name='pdict.val')
        val_val = self.builder.load(val_ptr, name='pdict.val.val')
        val_type = vals_ptr.type.pointee
        if isinstance(val_type, ir.IntType) and val_type.width == 32:
            val_fmt = self._codegen_string("%d")
            self.builder.call(self.printf, [val_fmt, val_val], name='pdict.val.print')
        elif isinstance(val_type, ir.FloatType):
            dbl = self.builder.fpext(val_val, ir.DoubleType(), name='pdict.dbl')
            val_fmt = self._codegen_string("%f")
            self.builder.call(self.printf, [val_fmt, dbl], name='pdict.val.print')
        elif isinstance(val_type, ir.IntType) and val_type.width == 1:
            t_str = self._codegen_string("true")
            f_str = self._codegen_string("false")
            s = self.builder.select(val_val, t_str, f_str, name='pdict.bool')
            self.builder.call(self.printf, [s], name='pdict.val.print')
        elif isinstance(val_type, ir.PointerType):
            val_fmt = self._codegen_string("%s")
            self.builder.call(self.printf, [val_fmt, val_val], name='pdict.val.print')

        next_i = self.builder.add(i_phi, ir.Constant(ir.IntType(32), 1), name='pdict.next')
        i_phi.add_incoming(next_i, body_bb)
        self.builder.branch(cond_bb)

        self.builder.position_at_start(end_bb)
        fmt = self._codegen_string("}\n")
        return self.builder.call(self.printf, [fmt], name='pdict.rbrace')

    def _to_float(self, value: ir.Value) -> ir.Value:
        if isinstance(value.type, ir.FloatType):
            return value
        if isinstance(value.type, ir.IntType):
            return self.builder.sitofp(value, ir.FloatType(), name='to.float')
        return value

    def get_llvm_ir(self) -> str:
        return str(self.module)

    def compile_to_object(self) -> bytes:
        llvm_ir = str(self.module)
        mod = binding.parse_assembly(llvm_ir)
        mod.verify()
        target = binding.Target.from_default_triple()
        target_machine = target.create_target_machine()
        obj = target_machine.emit_object(mod)
        return obj
