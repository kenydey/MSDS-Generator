# -*- coding: utf-8 -*-
"""
语法检查工具
使用多种方法检查Python文件的语法错误
"""

import ast
import sys
import traceback
from pathlib import Path

def _safe_print(text: str) -> None:
    """Windows GBK 控制台兼容输出（避免 Unicode 符号导致崩溃）。"""
    try:
        print(text)
    except UnicodeEncodeError:
        enc = getattr(sys.stdout, "encoding", None) or "utf-8"
        print(text.encode(enc, errors="replace").decode(enc, errors="replace"))

def check_with_ast(file_path):
    """使用AST解析器检查语法"""
    errors = []
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            source = f.read()
        
        try:
            ast.parse(source, filename=str(file_path))
            return []
        except SyntaxError as e:
            errors.append({
                'method': 'ast.parse',
                'line': e.lineno,
                'offset': e.offset,
                'message': e.msg,
                'text': e.text,
            })
    except Exception as e:
        errors.append({
            'method': 'ast.parse',
            'error': str(e),
        })
    
    return errors

def check_with_compile(file_path):
    """使用compile函数检查语法"""
    errors = []
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            source = f.read()
        
        try:
            compile(source, str(file_path), 'exec')
            return []
        except SyntaxError as e:
            errors.append({
                'method': 'compile',
                'line': e.lineno,
                'offset': e.offset,
                'message': e.msg,
                'text': e.text,
            })
    except Exception as e:
        errors.append({
            'method': 'compile',
            'error': str(e),
        })
    
    return errors

def check_with_import(file_path):
    """尝试导入模块检查语法和导入错误"""
    errors = []
    module_name = file_path.stem
    
    # 添加文件所在目录到sys.path
    sys.path.insert(0, str(file_path.parent))
    
    try:
        # 尝试导入模块
        if module_name in sys.modules:
            del sys.modules[module_name]
        
        __import__(module_name)
        return []
    except SyntaxError as e:
        errors.append({
            'method': 'import',
            'line': e.lineno,
            'offset': e.offset,
            'message': e.msg,
            'text': e.text,
        })
    except Exception as e:
        # 导入错误（可能是依赖问题，不是语法错误）
        error_str = str(e)
        if 'SyntaxError' in error_str or 'invalid syntax' in error_str.lower():
            errors.append({
                'method': 'import',
                'error': error_str,
            })
    finally:
        # 清理
        if module_name in sys.modules:
            del sys.modules[module_name]
        if str(file_path.parent) in sys.path:
            sys.path.remove(str(file_path.parent))
    
    return errors

def main():
    """主函数"""
    file_path = Path(__file__).parent / "gui_pyside6" / "main_window.py"
    
    if not file_path.exists():
        _safe_print(f"[X] 文件不存在: {file_path}")
        sys.exit(1)
    
    print("=" * 70)
    print(f"检查文件: {file_path.name}")
    print("=" * 70)
    
    all_errors = []
    
    # 方法1: AST解析
    print("\n[1/3] 使用AST解析器检查...")
    ast_errors = check_with_ast(file_path)
    if ast_errors:
        _safe_print(f"  [X] 发现 {len(ast_errors)} 个语法错误")
        all_errors.extend(ast_errors)
    else:
        _safe_print("  [OK] AST解析通过")
    
    # 方法2: compile函数
    print("\n[2/3] 使用compile函数检查...")
    compile_errors = check_with_compile(file_path)
    if compile_errors:
        _safe_print(f"  [X] 发现 {len(compile_errors)} 个语法错误")
        all_errors.extend(compile_errors)
    else:
        _safe_print("  [OK] compile检查通过")
    
    # 方法3: 尝试导入
    print("\n[3/3] 尝试导入模块...")
    import_errors = check_with_import(file_path)
    if import_errors:
        _safe_print(f"  [X] 发现 {len(import_errors)} 个错误")
        all_errors.extend(import_errors)
    else:
        _safe_print("  [OK] 模块导入成功")
    
    # 汇总结果
    print("\n" + "=" * 70)
    if all_errors:
        # 去重（相同行号的错误只保留一个）
        unique_errors = []
        seen_lines = set()
        for err in all_errors:
            line = err.get('line')
            if line and line not in seen_lines:
                unique_errors.append(err)
                seen_lines.add(line)
            elif not line:
                unique_errors.append(err)
        
        print(f"发现 {len(unique_errors)} 个语法错误：\n")
        for i, err in enumerate(unique_errors, 1):
            print(f"错误 {i} ({err.get('method', 'unknown')}):")
            if 'line' in err:
                print(f"  行号: {err['line']}")
                if 'offset' in err:
                    print(f"  位置: {err['offset']}")
                print(f"  消息: {err['message']}")
                if 'text' in err and err['text']:
                    print(f"  代码: {err['text'].rstrip()}")
                    if 'offset' in err:
                        print(f"        {' ' * (err['offset'] - 1)}^")
            elif 'error' in err:
                print(f"  错误: {err['error']}")
            print()
        
        sys.exit(1)
    else:
        _safe_print("[OK] 所有语法检查通过！")
        sys.exit(0)

if __name__ == "__main__":
    main()
