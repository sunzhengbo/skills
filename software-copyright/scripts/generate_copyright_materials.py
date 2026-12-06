import argparse
from collections import Counter
import math
import os
import re
import shutil
import subprocess
import sys

def get_comment_prefix(file_path):
    """Return the comment syntax for supported source file extensions."""
    ext = os.path.splitext(file_path)[1].lower()
    name = os.path.basename(file_path).lower()
    if ext in ['.py', '.sh', '.bash', '.ps1', '.rb', '.r', '.yaml', '.yml', '.toml', '.dockerfile'] or name in ['dockerfile', 'makefile']:
        return '#'
    elif ext in ['.sql', '.lua', '.hs']:
        return '--'
    elif ext in ['.bas', '.vb', '.vbs']:
        return "'"
    elif ext in ['.bat', '.cmd']:
        return 'REM'
    elif ext in ['.cs', '.java', '.c', '.cpp', '.h', '.hpp', '.ts', '.tsx', '.js', '.jsx', '.go', '.rs', '.swift', '.kt', '.kts', '.scala', '.groovy', '.dart', '.m', '.mm', '.zig', '.proto', '.sol']:
        return '//'
    return None

def normalize_display_path(file_path):
    """Normalize file path for display in copyright header, avoiding local absolute workstation path leakage."""
    norm = file_path.replace('\\', '/')
    # 1. If path is relative to current working directory, use it directly
    try:
        rel = os.path.relpath(file_path).replace('\\', '/')
        if not rel.startswith('..'):
            return rel
    except Exception:
        pass

    # 2. If path is within user home directory, display relative to home
    try:
        home = os.path.expanduser('~')
        rel_home = os.path.relpath(file_path, home).replace('\\', '/')
        if not rel_home.startswith('..'):
            return rel_home
    except Exception:
        pass

    # 3. If path contains Users/<user> or home/<user>, strip the user prefix
    parts = [p for p in norm.split('/') if p]
    lower_parts = [p.lower() for p in parts]
    if 'users' in lower_parts:
        idx = lower_parts.index('users')
        if idx + 2 < len(parts):
            return '/'.join(parts[idx + 2:])
    elif 'home' in lower_parts:
        idx = lower_parts.index('home')
        if idx + 2 < len(parts):
            return '/'.join(parts[idx + 2:])

    # 4. Fallback to last 2 components (dir/file.ext) if still absolute with drive letter
    if len(parts) >= 2 and (':' in parts[0] or parts[0] == ''):
        return '/'.join(parts[-2:])

    return '/'.join(parts)

def parse_entry_spec(entry):
    """
    Parse a file entry string that may specify line range snippet.
    Supported formats:
      - path/to/File.cs
      - path/to/File.cs#L10-L100 or path/to/File.cs#10-100
      - path/to/File.cs:10-100
      - path/to/File.cs#L10
    Returns: (file_path, start_line, end_line)
    """
    s = entry.strip()
    m = re.search(r'[#:](?:L)?(\d+)\s*[-~,]+\s*(?:L)?(\d+)$', s, re.IGNORECASE)
    if m:
        file_path = s[:m.start()].strip()
        if not file_path or '#' in file_path or re.search(r'(?<!^[A-Za-z]):', file_path):
            raise ValueError(f"无效的源文件片段行号语法 '{entry}'：请使用 path#L起始-L结束 或 path:起始-结束 格式。")
        start_line, end_line = int(m.group(1)), int(m.group(2))
        if start_line < 1 or end_line < 1 or start_line > end_line:
            raise ValueError(f"无效的源文件片段行号区间 '{entry}'：起始行 ({start_line}) 必须 >= 1 且不大于结束行 ({end_line})。")
        return file_path, start_line, end_line
    m2 = re.search(r'[#:](?:L)?(\d+)$', s, re.IGNORECASE)
    if m2:
        file_path = s[:m2.start()].strip()
        if not file_path or '#' in file_path or re.search(r'(?<!^[A-Za-z]):', file_path):
            raise ValueError(f"无效的源文件片段行号语法 '{entry}'：请使用 path#L起始-L结束 或 path:起始-结束 格式。")
        start_line = int(m2.group(1))
        if start_line < 1:
            raise ValueError(f"无效的源文件片段起始行号 '{entry}'：行号 ({start_line}) 必须 >= 1。")
        return file_path, start_line, None
    if '#' in s or re.search(r'(?<!^[A-Za-z]):[^\\/]*$', s):
        if not os.path.exists(s):
            raise ValueError(f"无效的源文件片段行号语法 '{entry}'：请使用 path#L起始-L结束 或 path:起始-结束 格式（行号必须为正整数）。")
    return s, None, None

def _format_banner_line(prefix, core, suffix="", char_limit=108):
    """Fit `[源文件: ...]` on a single visual line whenever possible by dynamically sizing `=` padding."""
    safe_target = max(40, char_limit - 4)
    base_parts = [p for p in (prefix, core, suffix) if p]
    base_line = " ".join(base_parts)
    remaining = safe_target - get_visual_char_width(base_line)
    side = min(20, (remaining - 2) // 2) if remaining >= 8 else 0
    if side >= 3:
        bar = "=" * side
        padded = f"{bar} {core} {bar}"
        parts = [p for p in (prefix, padded, suffix) if p]
        return " ".join(parts)
    return base_line

def get_file_banner(file_path, start_line=None, end_line=None, char_limit=108):
    """Build a valid source marker, or return None for unknown syntax instead of corrupting the file."""
    ext = os.path.splitext(file_path)[1].lower()
    label = normalize_display_path(file_path).replace('*/', '* /').replace('-->', '-- >')
    if start_line is not None and end_line is not None:
        label += f" L{start_line}-L{end_line}"
    elif start_line is not None:
        label += f" L{start_line}-end"

    core = f"[源文件: {label}]"
    if ext in ['.html', '.htm', '.xml', '.svg', '.vue']:
        return _format_banner_line('<!--', core, '-->', char_limit=char_limit)
    if ext == '.css':
        return _format_banner_line('/*', core, '*/', char_limit=char_limit)
    prefix = get_comment_prefix(file_path)
    if prefix is None:
        print(f"[提示] 未能确定 {file_path} 的注释语法，已自动跳过该文件的源文件标记。")
        return None
    return _format_banner_line(prefix, core, char_limit=char_limit)

_BRACE_STRIP_TOKEN_RE = re.compile(
    r'<!--[\s\S]*?-->'
    r'|/\*[\s\S]*?\*/'
    r'|\$*"{3}[\s\S]*?"{3}'
    r"|'{3}[\s\S]*?'{3}"
    r'|(?:@\$|\$@|@)"(?:""|[^"\n])*"'
    r'|\$?"(?:\\.|[^"\\\n])*"'
    r"|'(?:\\.|[^'\\\n])*'"
    r'|//[^\n]*'
    r'|#(?!(?:if|elif|else|endif|region|endregion|pragma|nullable|define|undef|include|error|warning|line)\b|\[)[^\n]*'
)

def count_code_braces(lines):
    """
    Lexical brace balance check (excluding comments, single-quoted and double-quoted strings).
    Uses a single-pass lexical token regex so URLs ("https://..."), "#hash" strings, and C/C#/TS/Go
    decrement operators (i--) do not corrupt comment/string stripping.
    """
    text = '\n'.join(lines)
    text = _BRACE_STRIP_TOKEN_RE.sub('', text)
    return text.count('{'), text.count('}')

def get_pdf_page_count(pdf_path):
    """Return the PDF page-tree count using a PDF parser, or None if unreadable."""
    try:
        from pypdf import PdfReader
        return len(PdfReader(pdf_path, strict=True).pages)
    except Exception:
        pass
    return None

def extract_pdf_header_total_pages(pdf_path):
    """
    Extract and verify the total page number rendered in the header from both the first
    and last pages of the PDF. Returns int if pattern '第 X 页 共 Y 页' is valid,
    -1 if first/last page headers are inconsistent or broken, else None.
    """
    try:
        from pypdf import PdfReader
        reader = PdfReader(pdf_path, strict=True)
        if not reader.pages:
            return None
        first_text = reader.pages[0].extract_text() or ''
        m_first = re.search(r'第\s*(\d+)\s*页\s*共\s*(\d+)\s*页', first_text)
        if not m_first:
            return None
        first_page_no = int(m_first.group(1))
        first_total = int(m_first.group(2))
        if first_page_no != 1:
            return -1
        if len(reader.pages) > 1:
            last_text = reader.pages[-1].extract_text() or ''
            m_last = re.search(r'第\s*(\d+)\s*页\s*共\s*(\d+)\s*页', last_text)
            if not m_last:
                return -1
            last_page_no = int(m_last.group(1))
            last_total = int(m_last.group(2))
            if last_total != first_total or last_page_no != len(reader.pages):
                return -1
        return first_total
    except Exception:
        pass
    return None

METHOD_END = re.compile(r"^(?:\s{0}|\s{2}|\s{4}|\s{8})\}\s*$")
METHOD_END_BY_EXT = {
    '.cs': re.compile(r"^(?:\s{0}|\s{4}|\s{8})\}\s*$"),
    '.java': re.compile(r"^(?:\s{0}|\s{4})\}\s*$"),
    '.ts': re.compile(r"^(?:\s{0}|\s{2}|\s{4})\}\s*$"),
    '.tsx': re.compile(r"^(?:\s{0}|\s{2}|\s{4})\}\s*$"),
    '.js': re.compile(r"^(?:\s{0}|\s{2}|\s{4})\}\s*$"),
    '.jsx': re.compile(r"^(?:\s{0}|\s{2}|\s{4})\}\s*$"),
    '.vue': re.compile(r"^(?:\s{0}|\s{2}|\s{4})\}\s*$"),
    '.go': re.compile(r"^(?:\s{0}|\s{4})\}\s*$"),
    '.c': re.compile(r"^(?:\s{0}|\s{4})\}\s*$"),
    '.cpp': re.compile(r"^(?:\s{0}|\s{4})\}\s*$"),
    '.h': re.compile(r"^(?:\s{0}|\s{4})\}\s*$"),
    '.hpp': re.compile(r"^(?:\s{0}|\s{4})\}\s*$"),
    '.rs': re.compile(r"^(?:\s{0}|\s{4})\}\s*$"),
    '.swift': re.compile(r"^(?:\s{0}|\s{4})\}\s*$"),
    '.kt': re.compile(r"^(?:\s{0}|\s{4})\}\s*$"),
    '.kts': re.compile(r"^(?:\s{0}|\s{4})\}\s*$"),
    '.dart': re.compile(r"^(?:\s{0}|\s{2}|\s{4})\}\s*$"),
    '.zig': re.compile(r"^(?:\s{0}|\s{4})\}\s*$"),
    '.sol': re.compile(r"^(?:\s{0}|\s{4})\}\s*$"),
}
_PY_NEXT_BLOCK_RE = re.compile(r"^(?: {0}| {4})(?:async\s+def|def|class)\s+\w+|^(?: {0}| {4})@\w+|^\s*#\s*(?:=+\s*)?\[源文件:")

def is_method_end_line(line, file_ext=None, next_line=None):
    """按语言扩展名匹配函数/方法/类闭合边界，支持大括号语言与 Python 缩进边界，排除方法内局部 if/for 块。"""
    if file_ext:
        ext_lower = file_ext.lower()
        if ext_lower == '.py':
            s = line.strip()
            if not s or s.startswith('@') or s.startswith('#') or s.endswith(':') or s.endswith('\\'):
                return False
            if next_line is None:
                return True
            return bool(_PY_NEXT_BLOCK_RE.match(next_line))
        pat = METHOD_END_BY_EXT.get(ext_lower)
        if pat is not None:
            return bool(pat.match(line))
    return bool(METHOD_END.match(line))

def is_removable_comment_line(line, file_ext=None):
    """
    判断是否为可用于微调行数的次要单行注释。
    严格保留：源文件分隔标记、XML 文档注释 (///)、Javadoc/块注释、Shebang (#!)、
    C/C#/Rust 预处理指令与属性宏 (#if/#endif/#include/#region/#[...)、自减语句 (--x) 及章节标题注释 (// ===)。
    """
    s = line.strip()
    if not s or '[源文件:' in s:
        return False
    if s.startswith('///') or s.startswith('//!') or s.startswith('#!') or s.startswith('/*') or s.startswith('*'):
        return False
    if re.match(r'^(?://|#|--)\s*[=\-*]{3,}', s):
        return False
    if file_ext:
        ext_norm = file_ext if file_ext.startswith('.') else f".{file_ext}"
        prefix = get_comment_prefix(f"dummy{ext_norm}")
        if prefix == '//':
            return s.startswith('//')
        if prefix == '#':
            if re.match(r'^#\s*(?:if|elif|else|endif|region|endregion|pragma|nullable|define|undef|include|error|warning|line)\b', s) or s.startswith('#['):
                return False
            return s.startswith('#')
        if prefix == '--':
            return s.startswith('--')
        return False
    if s.startswith('//'):
        return True
    if s.startswith('#'):
        if re.match(r'^#\s*(?:if|elif|else|endif|region|endregion|pragma|nullable|define|undef|include|error|warning|line)\b', s) or s.startswith('#['):
            return False
        return True
    if s.startswith('--'):
        if re.match(r'^--\s*[A-Za-z_@(\[]', s):
            return False
        return True
    return False

def get_visual_char_width(s):
    """计算字符串在等宽字体排版下的等效视觉列宽（ASCII 计 1 列，中文字符与全角标点计 2 列）。"""
    return sum(2 if ord(c) > 127 else 1 for c in s)

def estimate_visual_lines(s, char_limit=108):
    """估算单行源码在 Word 指定列宽上限下的等效视觉行数（1 行代码 + 自动折行数）。"""
    w = get_visual_char_width(s)
    return max(1, math.ceil(w / max(1, char_limit)))

_XML_ILLEGAL_CTRL_RE = re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]')

def close_truncated_outer_braces(lines, line_exts=None, file_ext=None):
    """
    当在类内部的方法闭合 '}' 处截断后，检查最后一个源文件尚未闭合的外层 class / namespace 大括号并自动补齐。
    仅对大括号语法语言（METHOD_END_BY_EXT）生效，避免误给 Python/SQL/Shell 等非大括号语言追加 '}'。
    """
    if not lines:
        return lines, line_exts
    active_ext = (line_exts[-1] if line_exts else None) or file_ext
    if active_ext is not None:
        ext_norm = active_ext.lower() if active_ext.startswith('.') else f".{active_ext.lower()}"
        if ext_norm not in METHOD_END_BY_EXT:
            return lines, line_exts
    last_banner_idx = 0
    for i in range(len(lines) - 1, -1, -1):
        if re.match(r'^\s*(?://|#|--|REM|/\*|<!--)\s*(?:=+\s*)?\[源文件:', lines[i]):
            last_banner_idx = i
            break
    open_b, close_b = count_code_braces(lines[last_banner_idx:])
    missing = open_b - close_b
    if 0 < missing <= 5:
        closing_lines = [(' ' * max(0, (step - 1) * 4)) + '}' for step in range(missing, 0, -1)]
        lines = lines + closing_lines
        if line_exts is not None:
            ext = line_exts[-1] if line_exts else None
            line_exts = line_exts + ([ext] * len(closing_lines))
    return lines, line_exts

def compute_last_page_min(k, total_pages=60):
    """统一计算目标页数下末页推荐下限行数（一页的 2/3，即 ⌈2K/3⌉）。"""
    if not total_pages or total_pages < 2:
        return 1
    return math.ceil(2 * k / 3)

def compute_page_capacity_k(n_total, total_pages):
    """统一计算前 (total_pages-1) 页的单页承载行数 K（与 build_docx 严格同源）。"""
    return max(50, math.ceil((n_total + 3) / max(1, total_pages)))

def align_boundary_cut(lines, max_lines, lookback=80, min_lines=None, file_ext=None, line_exts=None):
    """
    当代码超出目标最大行数时，向前回溯寻找合法的业务方法或类闭合边界，
    避免把最后一页截断在半截代码，同时通过 min_lines 保护最低有效行数下限并确保补齐外层括号后不超 max_lines。
    """
    if len(lines) <= max_lines:
        return lines
    if not min_lines:
        min_lines = 2984 if max_lines >= 2984 else 0
    lo = min_lines if (min_lines and min_lines > 0) else max(0, max_lines - max(lookback, 160))
    fallback_candidate = None
    for i in range(max_lines - 1, lo - 1, -1):
        ext_at_i = line_exts[i] if (line_exts and i < len(line_exts)) else file_ext
        next_line = lines[i + 1] if (i + 1 < len(lines)) else None
        if is_method_end_line(lines[i], file_ext=ext_at_i, next_line=next_line):
            cut_lines = lines[:i + 1]
            cut_exts = line_exts[:i + 1] if line_exts is not None else None
            cut_lines, cut_exts = close_truncated_outer_braces(cut_lines, cut_exts, file_ext=ext_at_i)
            if fallback_candidate is None:
                fallback_candidate = (i + 1, cut_lines, cut_exts)
            if len(cut_lines) <= max_lines and len(cut_lines) >= min_lines:
                if line_exts is not None and cut_exts is not None:
                    line_exts[:] = cut_exts
                print(f"[*] 触发末尾方法边界对齐：从 {len(lines)} 行收拢至第 {i+1} 行方法闭合处（含外层闭合共 {len(cut_lines)} 行）。")
                return cut_lines
    if fallback_candidate is not None:
        cut_pos, cut_lines, cut_exts = fallback_candidate
        if line_exts is not None and cut_exts is not None:
            line_exts[:] = cut_exts
        print(f"[*] 触发末尾方法边界对齐：从 {len(lines)} 行收拢至第 {cut_pos} 行方法闭合处（含外层闭合共 {len(cut_lines)} 行）。")
        return cut_lines
    raw_target = max(min_lines, max_lines - 2)
    cut_lines, cut_exts = close_truncated_outer_braces(lines[:raw_target], line_exts[:raw_target] if line_exts is not None else None, file_ext=file_ext)
    limit_len = max(min_lines, max_lines)
    if line_exts is not None and cut_exts is not None:
        line_exts[:] = cut_exts[:limit_len]
    return cut_lines[:limit_len]

def detect_main_entrypoints(root_dir="."):
    """
    启发式扫描工程工作区中的潜在 L0 主程序入口。
    排除测试工程、编译临时产物与依赖目录。
    """
    candidates = []
    exclude_dirs = {'.git', 'node_modules', 'bin', 'obj', 'dist', 'build', 'target', '.vs', '.idea', 'test', 'tests', 'mocks'}

    for root, dirs, files in os.walk(root_dir):
        dirs[:] = [d for d in dirs if d.lower() not in exclude_dirs]
        rel_root = os.path.relpath(root, root_dir)

        for fname in files:
            ext = os.path.splitext(fname)[1].lower()
            fpath = os.path.join(root, fname)
            rel_path = os.path.normpath(os.path.join(rel_root, fname)).replace('\\', '/')
            lower_path = rel_path.lower()

            if any(x in f"/{lower_path}" for x in ['/test', '/tests', '/migrations/']) or any(x in lower_path for x in ['test.', 'tests.', 'dbcontextmodel']):
                continue

            # C# / .NET
            if ext == '.cs':
                if fname.lower() == 'program.cs':
                    candidates.append((rel_path, "C# 主启动入口 (Program.cs)"))
                    continue
                try:
                    with open(fpath, 'r', encoding='utf-8-sig', errors='ignore') as f:
                        content = f.read(2048)
                        if re.search(r'\bstatic\s+(?:async\s+)?(?:void|int|Task(?:<int>)?)\s+Main\b', content):
                            candidates.append((rel_path, "C# 主入口 (Main 方法)"))
                        elif "WebApplication.CreateBuilder" in content or "Host.CreateDefaultBuilder" in content:
                            candidates.append((rel_path, "C# WebApi/宿主入口 (顶级语句)"))
                except Exception:
                    pass

            # Java
            elif ext == '.java':
                try:
                    with open(fpath, 'r', encoding='utf-8-sig', errors='ignore') as f:
                        content = f.read(2048)
                        if re.search(r'\bpublic\s+static\s+void\s+main\s*\(', content):
                            candidates.append((rel_path, "Java 主入口 (main 方法)"))
                except Exception:
                    pass

            # Go
            elif ext == '.go':
                if fname.lower() == 'main.go':
                    candidates.append((rel_path, "Go 主入口 (main.go)"))
                else:
                    try:
                        with open(fpath, 'r', encoding='utf-8-sig', errors='ignore') as f:
                            content = f.read(1024)
                            if "package main" in content and "func main()" in content:
                                candidates.append((rel_path, "Go 主入口 (package main)"))
                    except Exception:
                        pass

            # Python
            elif ext == '.py':
                if fname.lower() in ['main.py', 'app.py', 'run.py', 'server.py']:
                    candidates.append((rel_path, f"Python 主启动脚本 ({fname})"))
                else:
                    try:
                        with open(fpath, 'r', encoding='utf-8-sig', errors='ignore') as f:
                            content = f.read(2048)
                            if re.search(r"if\s+__name__\s*==\s*['\"]__main__['\"]\s*:", content):
                                candidates.append((rel_path, "Python 主入口 (__main__)"))
                    except Exception:
                        pass

            # 前端 / Node
            elif fname.lower() in ['main.ts', 'main.js', 'index.ts', 'index.js', 'app.vue']:
                if 'src' in lower_path or lower_path.startswith('frontend/'):
                    candidates.append((rel_path, f"前端/Node 应用主入口 ({fname})"))

            # C/C++
            elif ext in ['.c', '.cpp', '.cxx', '.cc']:
                if fname.lower() in ['main.c', 'main.cpp']:
                    candidates.append((rel_path, f"C/C++ 主入口 ({fname})"))

    return candidates

def audit_code_quality(lines):
    """
    对提取出的源程序代码进行独创性、通用度与结构指标静态诊断。
    """
    total = len(lines)
    if total == 0:
        return {}

    kinds = Counter()
    substantive = []
    for l in lines:
        s = l.strip()
        if not s:
            kinds["blank"] += 1
        elif (
            s.startswith("//")
            or s.startswith("/*")
            or s.startswith("*")
            or (s.startswith("#") and not re.match(r'^#\s*(?:if|elif|else|endif|region|endregion|pragma|nullable|define|undef|include|error|warning|line)\b', s) and not s.startswith("#["))
            or (s.startswith("--") and not re.match(r'^--\s*[A-Za-z_@(\[]', s))
        ):
            kinds["comment"] += 1
        elif s.startswith("using ") or s.startswith("import "):
            kinds["using"] += 1
        elif s in ("{", "}", "};", "),", "(", ");", "[", "]", "},"):
            kinds["brace"] += 1
        else:
            kinds["code"] += 1
            substantive.append(re.sub(r"\s+", " ", s))

    W = 5
    blocks = Counter(tuple(substantive[i:i + W]) for i in range(len(substantive) - W + 1))
    dup = {b: n for b, n in blocks.items() if n >= 2}
    dup_est = sum(W * (n - 1) for n in dup.values())
    text = "\n".join(lines).lower()

    generic_api = ["managementobject", "win32_", "registry", "/sys/class/dmi", "driveinfo",
                   "networkinterface", "processstartinfo", "wmi", "dmidecode", "/proc/cpuinfo",
                   "/proc/", "getdrives", "physicalmemory", "video controller"]
    generic_hits = sum(text.count(w) for w in generic_api)

    crud_words = ["unitofwork", "firstordefaultasync", "savechangesasync", "pagedresult",
                  "tolistasync", "getbyidasync"]
    crud_hits = sum(text.count(w) for w in crud_words)

    sub_len = max(len(substantive), 1)
    brace_pct = round(kinds["brace"] / total * 100, 1)
    comment_pct = round(kinds["comment"] / total * 100, 1)
    code_pct = round(kinds["code"] / total * 100, 1)
    dup_pct = round(dup_est / sub_len * 100, 1)

    return {
        "total_lines": total,
        "substantive_lines": len(substantive),
        "brace_pct": brace_pct,
        "comment_pct": comment_pct,
        "code_pct": code_pct,
        "generic_api_hits": generic_hits,
        "crud_hits": crud_hits,
        "dup_pct": dup_pct
    }

def process_file_content(file_path, start_line=None, end_line=None, convert_csharp_ns=True, strip_empty=True, insert_header=True, char_limit=108):
    """
    Read and format a single source file or file snippet.
    - Preserves all file headers, copyright notices, and doc comments.
    - Supports slicing by 1-based source lines [start_line, end_line].
    - Uses language-appropriate comment prefix for file banner.
    - Normalizes Tab indentation to 4 spaces so visual width and method-end regexes stay aligned.
    - If C# and convert_csharp_ns=True, converts file-scoped namespace (namespace X;)
      into block-scoped namespace (namespace X { ... }) for that file only.
    """
    raw_lines = None
    try:
        with open(file_path, 'r', encoding='utf-8-sig') as fp:
            raw_lines = fp.read().splitlines()
    except UnicodeDecodeError:
        try:
            with open(file_path, 'r', encoding='gb18030') as fp:
                raw_lines = fp.read().splitlines()
        except UnicodeDecodeError:
            raise ValueError(f"源文件 {file_path} 编码非 UTF-8 或 GB18030。为避免软著鉴别材料产生乱码，请将其转换为标准 UTF-8 编码后再试。")

    total_raw_lines = len(raw_lines)
    # If physical line range is specified, validate and slice raw lines first
    if start_line is not None or end_line is not None:
        if start_line is not None and start_line < 1:
            raise ValueError(f"源文件 {file_path} 的片段起始行号无效: L{start_line}（必须 >= 1）。")
        if end_line is not None and end_line < 1:
            raise ValueError(f"源文件 {file_path} 的片段结束行号无效: L{end_line}（必须 >= 1）。")
        if start_line is not None and end_line is not None and start_line > end_line:
            raise ValueError(f"源文件 {file_path} 的片段起止行号反转: L{start_line}-L{end_line}。")
        if start_line is not None and start_line > total_raw_lines:
            raise ValueError(f"源文件 {file_path}（共 {total_raw_lines} 行）的片段起始行号越界: L{start_line}。")
        if end_line is not None and end_line > total_raw_lines:
            raise ValueError(f"源文件 {file_path}（共 {total_raw_lines} 行）的片段结束行号越界: L{end_line}。")
        s_idx = (start_line - 1) if (start_line and start_line > 0) else 0
        e_idx = end_line if (end_line and end_line > 0) else total_raw_lines
        raw_lines = raw_lines[s_idx:e_idx]

    lines = []
    for l in raw_lines:
        l_norm = _XML_ILLEGAL_CTRL_RE.sub('', l).expandtabs(4)
        if strip_empty and l_norm.strip() == '':
            continue
        lines.append(l_norm)

    if not lines:
        range_desc = f" (片段 L{start_line or 1}-L{end_line or total_raw_lines})" if (start_line or end_line) else ""
        raise ValueError(f"源文件 {file_path}{range_desc} 提取出的有效代码行数为 0（文件为空或所选区间全为空行）！")

    ext = os.path.splitext(file_path)[1].lower()
    is_csharp = ext == '.cs'
    file_banner = get_file_banner(file_path, start_line=start_line, end_line=end_line, char_limit=char_limit) if insert_header else None

    if is_csharp and convert_csharp_ns:
        file_scoped_idx = None
        detected_ns = None
        for idx, l in enumerate(lines):
            m = re.match(r'^\s*namespace\s+((?:@?\w+)(?:\.(?:@?\w+))*)\s*;\s*(?://.*|/\*.*?\*/\s*)?$', l)
            if m:
                file_scoped_idx = idx
                detected_ns = m.group(1)
                break

        if file_scoped_idx is not None and detected_ns:
            transformed = []
            if file_banner:
                transformed.append(file_banner)
            transformed.extend(lines[:file_scoped_idx])
            transformed.append(f"namespace {detected_ns}")
            transformed.append("{")
            for body_line in lines[file_scoped_idx + 1:]:
                transformed.append(("    " + body_line) if body_line.strip() else body_line)
            if end_line is not None and end_line < total_raw_lines:
                transformed, _ = close_truncated_outer_braces(transformed, file_ext=ext)
            else:
                transformed.append("}")
            return transformed

    result = []
    if file_banner:
        result.append(file_banner)
    result.extend(lines)
    if end_line is not None and end_line < total_raw_lines and ext in METHOD_END_BY_EXT:
        result, _ = close_truncated_outer_braces(result, file_ext=ext)
    return result

def is_valid_total_v(total_v, target_pages):
    """检查总 Word 视觉行数在指定 target_pages 下是否满足 K ∈ [50, 55] 且末页余数在 2/3 页区间内 [⌈2K/3⌉, min(50, K-3)]。"""
    if not target_pages or target_pages < 2:
        return True
    k = compute_page_capacity_k(total_v, target_pages)
    last_v = total_v - (target_pages - 1) * k
    min_last = compute_last_page_min(k, target_pages)
    return (50 <= k <= 55) and (min_last <= last_v <= min(50, k - 3))

def assemble_source_files(entries, convert_csharp_ns=True, strip_empty=True, insert_header=True, max_total_lines=None, align_boundary=False, target_pages=None, char_limit=108, keep_comments=False):
    """
    Assemble selected source files and snippets sequentially as a traceable text listing.
    Supports snippet line ranges, method boundary alignment, and total Word visual line control
    so that the final page satisfies the 2/3 page standard (⌈2K/3⌉~min(50, K-3) visual lines) without overflowing.
    If the last page has less than 2/3, it takes more code forward; if code runs out, it uses remaining lines.
    """
    if not entries:
        raise ValueError("未指定任何源文件！请通过 --files 或 --file-list 提供有效的文件路径。")

    assembled_lines = []
    line_exts = []
    for entry in entries:
        file_path, s_line, e_line = parse_entry_spec(entry)
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"指定的源文件不存在: {file_path}。请检查路径清单！")
        ext = os.path.splitext(file_path)[1].lower()
        file_lines = process_file_content(
            file_path,
            start_line=s_line,
            end_line=e_line,
            convert_csharp_ns=convert_csharp_ns,
            strip_empty=strip_empty,
            insert_header=insert_header,
            char_limit=char_limit
        )
        assembled_lines.extend(file_lines)
        line_exts.extend([ext] * len(file_lines))

    full_assembled_lines = list(assembled_lines)
    full_line_exts = list(line_exts)

    # 统计每行在 Word 中的等效视觉行数（1 行代码 + 自动折行数）
    def _v_lines(line):
        return estimate_visual_lines(line, char_limit)

    min_floor_lines = (target_pages - 1) * 50 + compute_last_page_min(50, target_pages) if (target_pages and target_pages >= 2) else 0

    has_more_source = False
    # 第一阶段：仅当显式指定了 max_total_lines（或同时指定了 target_pages 与 align_boundary），且原始物理行数超出上限时先收拢
    if max_total_lines or (align_boundary and target_pages):
        base_limit = max_total_lines if max_total_lines else (target_pages * 53)
        # 仅当后续会进入 target_pages 第二/三阶段收敛时才预留 +40 缓冲；若未指定 target_pages（如 --no-adaptive / --txt-only）则严格按 base_limit 截断
        stage1_buffer = 40 if (target_pages and target_pages >= 2) else 0
        coarse_limit = max(min_floor_lines, base_limit + stage1_buffer)
        if len(assembled_lines) > coarse_limit:
            has_more_source = True
            if align_boundary:
                assembled_lines = align_boundary_cut(
                    assembled_lines, coarse_limit, min_lines=min_floor_lines, line_exts=line_exts
                )
                if len(assembled_lines) <= len(line_exts):
                    line_exts = line_exts[:len(assembled_lines)]
                else:
                    tail_ext = line_exts[-1] if line_exts else None
                    line_exts = line_exts + ([tail_ext] * (len(assembled_lines) - len(line_exts)))
            else:
                assembled_lines = assembled_lines[:coarse_limit]
                line_exts = line_exts[:coarse_limit]

    # 第 1.5 阶段：当末页视觉行数不足一页 2/3 且清单中尚有未截入的代码时，向前多取代码至合法的 2/3 页窗口
    total_v = sum(_v_lines(l) for l in assembled_lines)
    can_expand_forward = bool(
        target_pages and target_pages >= 2 and align_boundary and has_more_source
        and (not max_total_lines or len(assembled_lines) < max_total_lines)
    )
    if can_expand_forward:
        k_curr = compute_page_capacity_k(total_v, target_pages)
        last_v_curr = total_v - (target_pages - 1) * k_curr
        min_2_3_curr = compute_last_page_min(k_curr, target_pages)
        if last_v_curr < min_2_3_curr and len(assembled_lines) < len(full_assembled_lines):
            curr_pos = len(assembled_lines)
            found_forward = None
            forward_fallback = None
            for f_idx in range(curr_pos, len(full_assembled_lines)):
                f_ext = full_line_exts[f_idx] if f_idx < len(full_line_exts) else None
                f_next = full_assembled_lines[f_idx + 1] if (f_idx + 1 < len(full_assembled_lines)) else None
                if is_method_end_line(full_assembled_lines[f_idx], file_ext=f_ext, next_line=f_next):
                    cand_lines, cand_exts = close_truncated_outer_braces(full_assembled_lines[:f_idx + 1], full_line_exts[:f_idx + 1])
                    cand_phys_ok = (not max_total_lines or len(cand_lines) <= max_total_lines)
                    if not cand_phys_ok:
                        continue
                    cand_v = sum(_v_lines(l) for l in cand_lines)
                    cand_k = compute_page_capacity_k(cand_v, target_pages)
                    cand_last_v = cand_v - (target_pages - 1) * cand_k
                    cand_min_2_3 = compute_last_page_min(cand_k, target_pages)
                    cand_max_last = min(50, cand_k - 3)
                    if 50 <= cand_k <= 55 and cand_min_2_3 <= cand_last_v <= cand_max_last:
                        found_forward = (cand_lines, cand_exts, cand_v, cand_k, cand_last_v, cand_min_2_3, f_idx + 1)
                        break
                    elif forward_fallback is None and 50 <= cand_k <= 55 and cand_last_v >= cand_min_2_3 and cand_last_v <= cand_max_last + 40:
                        forward_fallback = (cand_lines, cand_exts, cand_v, cand_k, cand_last_v, cand_min_2_3, f_idx + 1)
            chosen_forward = found_forward or forward_fallback
            if chosen_forward is not None:
                assembled_lines, line_exts, total_v, f_k, f_last_v, f_min_2_3, cut_at = chosen_forward
                print(
                    f"[*] 触发末页 2/3 饱满度向后多取：从第 {curr_pos} 行向后扩展至第 {cut_at} 行方法闭合处"
                    f"（含外层闭合共 {len(assembled_lines)} 行，末页视觉行 {f_last_v} 行，达到一页 2/3 规范标准 ≥ {f_min_2_3} 行）。"
                )

    # 第二阶段 & 第三阶段：仅在显式指定 target_pages (>=2) 时检验末页视觉行窗口与物理行上限
    total_v = sum(_v_lines(l) for l in assembled_lines)
    allow_window_convergence = bool(max_total_lines or align_boundary or (target_pages and total_v <= target_pages * 55 + 120))
    if target_pages and target_pages >= 2 and allow_window_convergence:
        k_curr = compute_page_capacity_k(total_v, target_pages)
        last_v_curr = total_v - (target_pages - 1) * k_curr
        max_last_curr = min(50, k_curr - 3)
        code_already_exhausted = len(assembled_lines) >= len(full_assembled_lines)

        # 清单里的代码全用完了，末页还不到 2/3 页，那就使用余下的行（只要不超过单页上限未跨页溢出）
        if code_already_exhausted and (50 <= k_curr <= 55) and (0 < last_v_curr <= max_last_curr) and (not max_total_lines or len(assembled_lines) <= max_total_lines):
            min_2_3_curr = compute_last_page_min(k_curr, target_pages)
            if last_v_curr < min_2_3_curr:
                print(
                    f"[*] 提示：源文件清单代码已全额提取完毕（共 {len(assembled_lines)} 行）。"
                    f"第 {target_pages} 页（末页）视觉行数为 {last_v_curr} 行（低于一页 2/3 建议标准 {min_2_3_curr} 行），使用余下行自然排版。"
                )
        elif total_v >= min_floor_lines:
            in_valid_window = is_valid_total_v(total_v, target_pages)
            exceeds_physical_cap = bool(max_total_lines and len(assembled_lines) > max_total_lines)

            if not in_valid_window or exceeds_physical_cap:
                max_v_allowed = total_v if in_valid_window else None
                min_v_allowed = total_v if in_valid_window else None
                for cand_v in range(total_v - 1, max(min_floor_lines - 1, total_v - 160), -1):
                    if is_valid_total_v(cand_v, target_pages):
                        if max_v_allowed is None:
                            max_v_allowed = cand_v
                        min_v_allowed = cand_v
                    elif max_v_allowed is not None:
                        break

                # 第二阶段：当视觉行处于死区或物理行数略超上限（差距 <= 45 行）时，优先尝试精简少量次要单行注释
                if max_v_allowed is not None and min_v_allowed is not None:
                    desired_v_total = max(min_v_allowed, max_v_allowed - 3) if not in_valid_window else min_v_allowed
                    min_needed_v_diff = max(0, total_v - max_v_allowed)
                    phys_excess = max(0, len(assembled_lines) - max_total_lines) if max_total_lines else 0
                    if (0 < min_needed_v_diff <= 45 or 0 < phys_excess <= 45) and not keep_comments:
                        to_remove = set()
                        removed_v = 0
                        for i, l in enumerate(assembled_lines):
                            ext_at_i = line_exts[i] if i < len(line_exts) else None
                            if is_removable_comment_line(l, file_ext=ext_at_i):
                                vw = _v_lines(l)
                                if total_v - (removed_v + vw) >= min_v_allowed:
                                    to_remove.add(i)
                                    removed_v += vw
                                v_satisfied = (total_v - removed_v <= desired_v_total) if not in_valid_window else is_valid_total_v(total_v - removed_v, target_pages)
                                phys_satisfied = len(to_remove) >= phys_excess
                                if v_satisfied and phys_satisfied:
                                    break
                        if to_remove and is_valid_total_v(total_v - removed_v, target_pages) and (not max_total_lines or (len(assembled_lines) - len(to_remove)) <= max_total_lines):
                            assembled_lines = [l for i, l in enumerate(assembled_lines) if i not in to_remove]
                            line_exts = [e for i, e in enumerate(line_exts) if i not in to_remove]
                            new_v = sum(_v_lines(l) for l in assembled_lines)
                            print(
                                f"[*] 智能平滑微调：通过精简 {len(to_remove)} 行次要单行注释（保留全部 /// 文档注释与文件头），"
                                f"将总 Word 视觉行数控制为 {new_v} 行（物理代码 {len(assembled_lines)} 行，末尾完整闭合）。"
                            )

                # 第三阶段：仅在显式允许截断（align_boundary=True 或指定了 max_total_lines）时从尾部收敛代码行
                cur_v = sum(_v_lines(l) for l in assembled_lines)
                still_exceeds_cap = bool(max_total_lines and len(assembled_lines) > max_total_lines)
                if (not is_valid_total_v(cur_v, target_pages) or still_exceeds_cap) and (align_boundary or max_total_lines is not None):
                    old_len = len(assembled_lines)
                    best_method_cut = None
                    relaxed_method_cut = None
                    fallback_cut = None
                    running_v = cur_v
                    for idx in range(len(assembled_lines) - 1, -1, -1):
                        is_banner_line = bool(re.match(r'^\s*(?://|#|--|REM|/\*|<!--)\s*(?:=+\s*)?\[源文件:', assembled_lines[idx]))
                        if not is_banner_line and idx + 1 < old_len and is_valid_total_v(running_v, target_pages) and (not max_total_lines or idx + 1 <= max_total_lines) and fallback_cut is None:
                            fallback_cut = idx + 1
                        ext_at_idx = line_exts[idx] if idx < len(line_exts) else None
                        next_line = assembled_lines[idx + 1] if (idx + 1 < len(assembled_lines)) else None
                        if align_boundary and is_method_end_line(assembled_lines[idx], file_ext=ext_at_idx, next_line=next_line):
                            cand_lines, cand_exts = close_truncated_outer_braces(assembled_lines[:idx + 1], line_exts[:idx + 1])
                            cand_v = running_v + (len(cand_lines) - (idx + 1))
                            if len(cand_lines) < old_len and cand_v < cur_v and is_valid_total_v(cand_v, target_pages):
                                if not max_total_lines or len(cand_lines) <= max_total_lines:
                                    best_method_cut = (idx + 1, cand_lines, cand_exts, cand_v)
                                    break
                                elif relaxed_method_cut is None and len(cand_lines) <= max_total_lines + 40:
                                    relaxed_method_cut = (idx + 1, cand_lines, cand_exts, cand_v)
                        elif not align_boundary and not is_banner_line and idx + 1 < old_len and is_valid_total_v(running_v, target_pages) and (not max_total_lines or idx + 1 <= max_total_lines):
                            fallback_cut = idx + 1
                            break
                        running_v -= _v_lines(assembled_lines[idx])
                        if running_v < min_floor_lines:
                            break

                    chosen_method_cut = best_method_cut or relaxed_method_cut
                    if chosen_method_cut is not None:
                        cut_idx, assembled_lines, line_exts, new_v = chosen_method_cut
                        print(
                            f"[*] 触发末页窗口方法边界收敛：从 {old_len} 行收拢至第 {cut_idx} 行方法闭合处"
                            f"（含外层闭合共 {len(assembled_lines)} 行，总视觉行 {new_v} 行）。"
                        )
                    elif fallback_cut is not None:
                        assembled_lines = assembled_lines[:fallback_cut]
                        line_exts = line_exts[:fallback_cut]
                        new_v = sum(_v_lines(l) for l in assembled_lines)
                        print(f"[*] 触发末页窗口行数收敛：从 {old_len} 行收拢至 {len(assembled_lines)} 行（总视觉行 {new_v} 行）。")

    # 防止硬截断导致末尾残留孤立的 [源文件: ...] 分隔头而无实际代码
    while assembled_lines and re.match(r'^\s*(?://|#|--|REM|/\*|<!--)\s*(?:=+\s*)?\[源文件:', assembled_lines[-1]):
        assembled_lines.pop()
        if line_exts:
            line_exts.pop()

    if not assembled_lines:
        raise ValueError("提取的代码行数为 0，请检查源文件是否为空！")

    return assembled_lines


def build_docx(lines, output_docx_path, software_title="软件源程序鉴别材料", lines_per_page=50, total_pages=None, font_size=9.0, line_spacing=13.8, top_margin=1.8, bottom_margin=1.8, left_margin=1.3, right_margin=0.8, adaptive_pages=True):
    """
    [CRITICAL · 核心排版引擎 · 严禁修改]
    【重要警告：不得修改本自适应算法，否则会直接破坏 Word 的页面布局！】

    完整的纯动态计算过程：
    1. 动态统计总 Word 行数 N_total：
       拿到抽取出来的源代码（如 3000 多行），加上它在 Word 里产生的自动换行数，得到总的 Word 行数：
           N_total = 代码行数 + 换行数
       （因为不同代码的换行数不同，所以 N_total 是不固定的，可能在 3050 ~ 3300 之间变化。）

    2. 动态反推全局固定行距 S 与单页行数 K：
       已知 A4 单页可用高度 H_page 是固定的，60 页的总高度就是 60 * H_page。
       为了让这 N_total 行刚好装满前 59 页、且第 60 页尽量容纳一页的 2/3（不足时向后多取；清单用尽则使用余下行；末页上限受全局单页行数与不溢出上限保护）：
       - 先由总行数动态算出单页需要承载的行数（+3 为末页防溢出缓冲余量）：
             K = max(50, ceil((N_total + 3) / total_pages))
         （这个 K 不是固定的常量，它会随着 N_total 的大小，自动落在 50 ~ 55 行这个区间里：
           换行少的代码 K 可能是 51，换行多的代码 K 可能是 53、54 或 55。）
       - 再用单页可用高度 H_page 除以 K，直接得出全文统一的全局固定行距 S（即字符高度 + 行间距）：
             S = floor((H_page / K) * 100) / 100

    3. 交由 Word 自然排版的结果：
       - 从算法通用性看：每页行数 K（在 50 ~ 55 之间）和全局行距 S 都是随代码内容动态变化的；
       - 从生成后的单份文档看：一旦 S 算出来应用到全文，取消人工硬分页符，Word 自然换页时，
         前 59 页每页容纳的 Word 行数就自然等于当次算出来的 K（且页页到底不留白），
         第 60 页尽量容纳一页的 2/3（不足时向后多取；若清单代码全用完仍不足 2/3 页，则使用余下的行；末页上限受全局单页行数与不溢出上限保护）。
    """
    import docx
    from docx.shared import Cm, Pt, RGBColor
    from docx.enum.text import WD_TAB_ALIGNMENT
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    doc = docx.Document()
    section = doc.sections[0]
    section.page_width = Cm(21.0)
    section.page_height = Cm(29.7)
    section.top_margin = Cm(top_margin)
    section.bottom_margin = Cm(bottom_margin)
    section.left_margin = Cm(left_margin)
    section.right_margin = Cm(right_margin)
    # 动态联动：保证页眉距离始终小于上边距至少 0.6cm，防止页眉反向挤压正文版心
    safe_header_dist = max(0.5, round(top_margin - 0.8, 2))
    section.header_distance = Cm(safe_header_dist)

    explicit_total_pages = total_pages is not None
    if total_pages is None and not adaptive_pages:
        total_pages = max(1, math.ceil(len(lines) / lines_per_page))

    header = section.header
    p_hdr = header.paragraphs[0]
    p_hdr.style = doc.styles['Normal']
    p_hdr.paragraph_format.space_before = Pt(0)
    p_hdr.paragraph_format.space_after = Pt(0)
    p_hdr.paragraph_format.line_spacing = Pt(10.5)
    p_hdr.paragraph_format.tab_stops.clear_all()
    tab_stop_cm = round(21.0 - left_margin - right_margin, 2)
    p_hdr.paragraph_format.tab_stops.add_tab_stop(Cm(tab_stop_cm), WD_TAB_ALIGNMENT.RIGHT)

    # 页眉字号：五号 (10.5pt)，西文 Consolas，中文 宋体
    r_hdr1 = p_hdr.add_run(_XML_ILLEGAL_CTRL_RE.sub('', software_title) + '\t第 ')
    r_hdr1.font.name = 'Consolas'
    r_hdr1._element.get_or_add_rPr().get_or_add_rFonts().set(qn('w:eastAsia'), '宋体')
    r_hdr1.font.size = Pt(10.5)
    r_hdr1.font.color.rgb = RGBColor(90, 90, 90)

    fld_page = OxmlElement('w:fldSimple')
    fld_page.set(qn('w:instr'), 'PAGE')
    p_hdr._p.append(fld_page)

    r_mid = p_hdr.add_run(' 页 共 ')
    r_mid.font.name = 'Consolas'
    r_mid._element.get_or_add_rPr().get_or_add_rFonts().set(qn('w:eastAsia'), '宋体')
    r_mid.font.size = Pt(10.5)
    r_mid.font.color.rgb = RGBColor(90, 90, 90)

    fld_num = OxmlElement('w:fldSimple')
    fld_num.set(qn('w:instr'), 'NUMPAGES')
    p_hdr._p.append(fld_num)

    r_end = p_hdr.add_run(' 页')
    r_end.font.name = 'Consolas'
    r_end._element.get_or_add_rPr().get_or_add_rFonts().set(qn('w:eastAsia'), '宋体')
    r_end.font.size = Pt(10.5)
    r_end.font.color.rgb = RGBColor(90, 90, 90)

    # Normal 样式统一设定西文字体 Consolas 与中文字体 宋体 (w:eastAsia)
    normal_style = doc.styles['Normal']
    normal_style.font.name = 'Consolas'
    normal_style._element.get_or_add_rPr().get_or_add_rFonts().set(qn('w:eastAsia'), '宋体')

    if adaptive_pages:
        # ======================================================================
        # [CRITICAL · 核心保护算法 · 严禁修改]
        # 完整的纯动态计算过程实现：
        # 1. 动态统计总 Word 行数 N_total = 代码行数 + 换行数
        # 2. 动态反推单页承载行数 K (50~55 区间) 与全局唯一固定行距 S = H_page / K
        # 3. 取消人工硬分页符，全文统一应用全局行距 S，交由 Word 自然流式满页换页
        # ======================================================================
        printable_width_pt = (21.0 - left_margin - right_margin) * 28.3465
        char_limit = max(60, int(printable_width_pt / (font_size * 0.55)))

        printable_height_pt = (29.7 - top_margin - bottom_margin) * 28.3465
        # 单页安全贴底可用高度 H_page（预留约 3.5pt 约 1.2mm 浮点防溢出微距，使第 K 行贴紧底线且第 K+1 行必然自然换页）
        h_page = printable_height_pt - 3.5

        # 第一步：动态统计总 Word 视觉行数 N_total（原始代码行 + 自动换行数）
        n_total = sum(estimate_visual_lines(l, char_limit) for l in lines)

        # 第二步：动态反推单页容纳行数 K（随 N_total 动态落在 50~55 区间）与全局唯一固定行距 S
        if explicit_total_pages:
            k_lines = compute_page_capacity_k(n_total, total_pages)
        else:
            k_lines = min(55, max(50, lines_per_page))
            total_pages = max(1, math.ceil(n_total / k_lines))

        global_line_spacing = math.floor((h_page / k_lines) * 100.0) / 100.0
        last_page_v_lines = n_total - (total_pages - 1) * k_lines

        # P0 安全断言 1：全局行距 S 下限与单页行数 K 上限 [50, 55] 校验（防止未截断超大清单算出极小行距导致文字上下重叠静默产出报废 PDF）
        min_safe_spacing = round(font_size * 1.25, 2)
        if global_line_spacing < min_safe_spacing or k_lines > 55:
            raise ValueError(
                f"计算出的单页承载行数 K={k_lines} 超出 [50, 55] 规范区间或全局行距 S={global_line_spacing:.2f}pt "
                f"低于字号安全下限 ({min_safe_spacing:.2f}pt)（总视觉行 N_total={n_total}），会导致 Word 文字上下压叠！"
                f"请添加 --align-boundary 参数自动截断收拢行数，或缩减源文件清单。"
            )

        # P0 安全断言 2：仅当调用方显式指定了目标页数 (total_pages) 时，执行末页视觉行数上下限区间校验
        if explicit_total_pages:
            target_2_3_lines = compute_last_page_min(k_lines, total_pages)
            max_last_page_lines = min(50, k_lines - 3) if total_pages >= 2 else k_lines
            min_required_total_v = (total_pages - 1) * 50 + 1
            if n_total < min_required_total_v:
                raise ValueError(
                    f"源程序总视觉行数 (N_total={n_total}) 不足以排满目标 {total_pages} 页的最低规范要求"
                    f"（至少需 {min_required_total_v} 视觉行，当前按单页 K={k_lines} 行排布时第 {total_pages} 页余数为 {last_page_v_lines} 行）！"
                    f"请补充源文件清单或调小 --total-pages。"
                )
            if last_page_v_lines <= 0:
                raise ValueError(
                    f"总视觉行数 N_total={n_total} 按单页 K={k_lines} 行排版仅够 {math.ceil(n_total / k_lines)} 页，"
                    f"第 {total_pages} 页余数为 {last_page_v_lines} 行，无法排满目标 {total_pages} 页！"
                    f"请添加 --align-boundary 参数自动平衡末页行数。"
                )
            if last_page_v_lines > max_last_page_lines:
                raise ValueError(
                    f"第 {total_pages} 页（末页）视觉行数为 {last_page_v_lines} 行，超过安全上限 ({max_last_page_lines} 行)！"
                    f"会导致 Word 溢出到第 {total_pages + 1} 页。请添加 --align-boundary 参数自动收拢行数，或缩减源文件清单。"
                )
            if last_page_v_lines < target_2_3_lines:
                print(
                    f"[*] 提示: 第 {total_pages} 页（末页）视觉行数为 {last_page_v_lines} 行"
                    f"（低于一页 2/3 建议标准 {target_2_3_lines} 行；源码清单已全部提取，使用余下行排版）。"
                )
            else:
                print(
                    f"[*] 末页饱满度校验通过: 第 {total_pages} 页（末页）视觉行数为 {last_page_v_lines} 行，"
                    f"达到并超过一页 2/3 规范标准 (≥ {target_2_3_lines} 行，安全上限 {max_last_page_lines} 行)。"
                )

        print(
            f"[*] 动态排版计算结果: 物理代码={len(lines)}行, 总Word视觉行(N_total)={n_total}行, "
            f"前{total_pages - 1}页单页行数(K)={k_lines}行, 第{total_pages}页余数={last_page_v_lines}行, "
            f"全局唯一固定行距(S)={global_line_spacing:.2f}pt"
        )

        # 第三步：全文统一设置全局固定行距 S，不加人工分页符，交由 Word 自然流式满页换页
        for line in lines:
            p = doc.add_paragraph()
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(0)
            p.paragraph_format.line_spacing = Pt(global_line_spacing)
            p.paragraph_format.widow_control = False
            r = p.add_run(_XML_ILLEGAL_CTRL_RE.sub('', line))
            r.font.name = 'Consolas'
            r._element.get_or_add_rPr().get_or_add_rFonts().set(qn('w:eastAsia'), '宋体')
            r.font.size = Pt(font_size)
    else:
        for i, line in enumerate(lines):
            p = doc.add_paragraph()
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(0)
            p.paragraph_format.line_spacing = Pt(line_spacing)
            p.paragraph_format.widow_control = False
            if i > 0 and i % lines_per_page == 0:
                p.paragraph_format.page_break_before = True

            r = p.add_run(_XML_ILLEGAL_CTRL_RE.sub('', line))
            r.font.name = 'Consolas'
            r._element.get_or_add_rPr().get_or_add_rFonts().set(qn('w:eastAsia'), '宋体')
            r.font.size = Pt(font_size)

    out_dir = os.path.dirname(os.path.abspath(output_docx_path))
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
    doc.save(output_docx_path)
    return total_pages

def export_pdf_via_word_safe(docx_path, pdf_path, expected_pages=60, strict=True):
    """
    Convert through Word COM and compare its page count with pypdf's PDF count.
    Only reports verification when both counts match the expected page count.
    """
    ps_script = '''
    $inDocx = $env:SOFTWARE_COPYRIGHT_IN_DOCX
    $outPdf = $env:SOFTWARE_COPYRIGHT_OUT_PDF
    $word = $null
    $doc = $null
    try {
        $word = New-Object -ComObject Word.Application
        $word.Visible = $false
        $word.DisplayAlerts = 0
        $doc = $word.Documents.Open($inDocx, $false, $true)
        foreach ($section in $doc.Sections) {
            foreach ($header in $section.Headers) {
                $null = $header.Range.Fields.Update()
            }
        }
        $null = $doc.Fields.Update()
        $pages = $doc.ComputeStatistics(2)
        $doc.SaveAs([ref]$outPdf, [ref]17)
        $doc.Close([ref]0)
        $doc = $null
        Write-Output "PAGE_STAT:$pages"
    } catch {
        Write-Error $_
        exit 1
    } finally {
        if ($null -ne $doc) {
            try { $doc.Close([ref]0) } catch {}
        }
        if ($null -ne $word) {
            try { $word.Quit([ref]0) } catch {}
            try { [void][System.Runtime.InteropServices.Marshal]::FinalReleaseComObject($word) } catch {}
        }
    }
    '''
    environment = os.environ.copy()
    environment['SOFTWARE_COPYRIGHT_IN_DOCX'] = os.path.abspath(docx_path)
    environment['SOFTWARE_COPYRIGHT_OUT_PDF'] = os.path.abspath(pdf_path)
    proc = None
    ps_bin = 'pwsh' if shutil.which('pwsh') else ('powershell' if shutil.which('powershell') else 'pwsh')
    try:
        proc = subprocess.Popen(
            [ps_bin, '-NoProfile', '-Command', ps_script],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, env=environment
        )
        stdout_text, stderr_text = proc.communicate(timeout=120)
    except subprocess.TimeoutExpired:
        if proc is not None:
            if os.name == 'nt':
                subprocess.run(['taskkill', '/F', '/T', '/PID', str(proc.pid)], capture_output=True)
            proc.kill()
        print("[!] Word COM PDF 导出超时 (超过 120 秒)，已强制清理残留进程树！")
        return None
    except OSError as exc:
        print(f"[!] 无法启动 PowerShell ({ps_bin}): {exc}")
        return None
    if proc.returncode != 0:
        print(f"[!] Word COM PDF 导出失败: {stderr_text.strip()}")
        return None

    word_pages = None
    for l in stdout_text.splitlines():
        if 'PAGE_STAT:' in l:
            try:
                word_pages = int(l.split('PAGE_STAT:')[-1].strip())
            except ValueError:
                pass

    if word_pages is None:
        print("[错误] 未能从 Word COM 获得文档页数统计。")
        return None

    # Read the exported PDF page tree and header text with pypdf
    pdf_pages = get_pdf_page_count(pdf_path)
    header_pages = extract_pdf_header_total_pages(pdf_path)

    # Strict page checking logic
    if pdf_pages is None:
        print("[错误] 无法使用 pypdf 读取导出 PDF 的物理页数，不能完成页数核验。")
        return None

    mismatches = []
    if word_pages != expected_pages:
        mismatches.append(f"Word排版统计={word_pages}")
    if pdf_pages != expected_pages:
        mismatches.append(f"PDF物理页数={pdf_pages}")
    if header_pages == -1:
        mismatches.append("首末页页眉页码渲染不一致或断裂")
    elif header_pages is not None and header_pages != expected_pages:
        mismatches.append(f"页眉动态渲染=共{header_pages}页")

    if mismatches:
        print(f"[警告] 页数存在不一致 ({', '.join(mismatches)}，预期={expected_pages})。")
        if strict:
            return None
        return pdf_pages, False

    if header_pages is not None:
        print(f"[+] 页数多重严格核验完全一致: Word排版={word_pages}页，PDF物理={pdf_pages}页，页眉动态渲染=共{header_pages}页整。")
    else:
        print(f"[+] Word 渲染统计与 PDF 物理页数核验完全一致: {pdf_pages} 页整。")
    return pdf_pages, True

def check_file_overwrite(file_path, overwrite=False):
    """Protect existing files from accidental destruction and external lock conflicts."""
    if os.path.exists(file_path):
        if not overwrite:
            raise FileExistsError(f"目标文件已存在: {file_path}。若需覆盖请显式添加 --force 参数。")
        try:
            with open(file_path, 'a+'):
                pass
        except PermissionError:
            raise PermissionError(f"目标文件已存在但被其他程序独占占用（例如正在 PDF 查看器或 Word 中打开），请先关闭它后再试: {file_path}")

def main():
    parser = argparse.ArgumentParser(description="计算机软件著作权源程序鉴别材料与排版文件生成引擎")
    parser.add_argument("--files", nargs="*", help="指定要提取的源文件路径列表")
    parser.add_argument("--file-list", help="包含源文件相对/绝对路径的清单文本文件（每行一个文件路径）")
    parser.add_argument("--output-dir", default=os.path.expanduser("~/Desktop"), help="输出目录")
    parser.add_argument("--software-title", default="", help="软件全称及版本号（如：工业小郎中无线智能传感器融合感知软件V1.0）")
    parser.add_argument("--header-suffix", default="源代码", help="页眉左侧项目名称后缀（默认：源代码；传入空字符串可不追加）")
    parser.add_argument("--lines-per-page", type=int, default=50, help="单页输出段落数（默认50；不自动核实实际打印行数）")
    parser.add_argument("--total-pages", type=int, default=None, help="期望页数（显式指定时启用目标页数自适应收敛与末页区间核验；未指定时按实际代码量自然流式排版）")
    parser.add_argument("--no-csharp-convert", action="store_true", help="禁用 C# 文件范围命名空间文本转换（脚本不执行编译验证）")
    parser.add_argument("--keep-empty-lines", action="store_true", help="保留源文件中的原始空行（默认自动清除空行；如需保持原文空行排版请开启此项）")
    parser.add_argument("--keep-comments", action="store_true", help="禁用自适应模式下的次要单行注释微调，100%%保留全部原始注释")
    parser.add_argument("--no-file-headers", action="store_true", help="不在各文件开头插入源文件注释头")
    parser.add_argument("--font-size", type=float, default=9.0, help="代码字号大小（磅），默认 9.0，长行折行较多时建议 8.5")
    parser.add_argument("--line-spacing", type=float, default=13.8, help="行距固定值（磅），默认 13.8，可根据版面饱满度微调")
    parser.add_argument("--top-margin", type=float, default=1.8, help="页面上边距（厘米），默认 1.8")
    parser.add_argument("--bottom-margin", type=float, default=1.8, help="页面下边距（厘米），默认 1.8")
    parser.add_argument("--left-margin", type=float, default=1.3, help="页面左边距（厘米），默认 1.3")
    parser.add_argument("--right-margin", type=float, default=0.8, help="页面右边距（厘米），默认 0.8")
    parser.add_argument("--suffix", default="", help="输出文件名补充后缀（例如：饱满版）")
    parser.add_argument("--txt-only", action="store_true", help="只生成 TXT；不需要 python-docx、pypdf、PowerShell 或 Word")
    parser.add_argument("--force", action="store_true", help="允许覆盖已存在的输出文件")
    parser.add_argument("--no-pdf", action="store_true", help="跳过自动导出 PDF")
    parser.add_argument("--detect-entry", action="store_true", help="探测工作区内潜在的 L0 系统主程序入口并打印")
    parser.add_argument("--align-boundary", action="store_true", help="当行数超过指定目标时，向前回溯寻找方法闭合边界对齐截断")
    parser.add_argument("--allow-page-mismatch", action="store_true", help="允许实际页数与 --total-pages 目标不一致时不报错中止")
    parser.add_argument("--no-adaptive", dest="adaptive_pages", action="store_false", help="禁用全局等效视觉行自适应预计算分页算法（警告：不得修改或禁用本自适应算法，否则会直接影响Word的页面布局，导致留白或跨页溢出）")
    parser.set_defaults(adaptive_pages=True)
    args = parser.parse_args()

    # 处理入口探测独立模式
    if args.detect_entry:
        print("[*] 正在扫描当前工作区中的潜在 L0 主程序入口 (Entrypoint)...")
        entries = detect_main_entrypoints(".")
        if not entries:
            print("[提示] 未在当前工作区扫描到标准主程序入口（如纯算法库或独立类库）。")
        else:
            print(f"[+] 扫描到 {len(entries)} 个候选主程序入口：")
            for idx, (p, desc) in enumerate(entries, 1):
                print(f"    {idx}. {p}  ({desc})")
            if len(entries) == 1:
                print(f"[*] 建议将唯一样本 {entries[0][0]} 置顶为鉴别材料的第 1 项开篇。")
            else:
                print("[*] 存在多个主入口候选，建议由用户交互确认作为主系统入口的文件。")
        if not args.files and not args.file_list:
            sys.exit(0)

    if not args.software_title or not args.software_title.strip():
        parser.error("生成鉴别材料时必须提供 --software-title 参数（例如：--software-title \"软件全称V1.0\"）")
    base_title = _XML_ILLEGAL_CTRL_RE.sub('', args.software_title.strip())
    clean_title = re.sub(r'[\\/*?:"<>| ]', '_', base_title).strip('._')
    if not clean_title:
        parser.error("--software-title 不能仅由特殊字符、空白或点号组成。")
    file_base = clean_title if clean_title.endswith(("源程序", "源程序鉴别材料")) else f"{clean_title}源程序"
    header_suffix = _XML_ILLEGAL_CTRL_RE.sub('', args.header_suffix.strip())
    header_title = base_title if (not header_suffix or base_title.endswith((header_suffix, "源程序"))) else f"{base_title}{header_suffix}"

    if args.lines_per_page < 1:
        parser.error("--lines-per-page 必须是正整数。")
    if args.total_pages is not None and args.total_pages < 1:
        parser.error("--total-pages 必须是正整数。")
    if not (4.0 <= args.font_size <= 24.0):
        parser.error("--font-size 字号必须在 [4.0, 24.0] 磅合理区间内。")
    if args.line_spacing <= 0:
        parser.error("--line-spacing 行距必须大于 0。")
    if any(m < 0 for m in (args.top_margin, args.bottom_margin, args.left_margin, args.right_margin)):
        parser.error("页面四周边距不能为负数。")
    if args.top_margin + args.bottom_margin >= 20.0:
        parser.error("上下边距之和过大，页面剩余可用高度不足（A4 高度 29.7cm，上下边距之和须小于 20.0cm）。")
    if args.left_margin + args.right_margin >= 15.0:
        parser.error("左右边距之和过大，页面剩余可用宽度不足（A4 宽度 21.0cm，左右边距之和须小于 15.0cm）。")

    files = []
    if args.file_list:
        if not os.path.exists(args.file_list):
            print(f"[错误] 源码清单文件不存在: {args.file_list}")
            sys.exit(1)
        with open(args.file_list, 'r', encoding='utf-8-sig') as f:
            files = [line.strip() for line in f if line.strip() and not line.strip().startswith('#')]
    elif args.files:
        files = args.files
    else:
        print("[错误] 未指定源文件！请通过 --files 或 --file-list 参数提供待抽取的源码文件路径。")
        sys.exit(1)

    if not files:
        print("[错误] 源码文件清单中没有包含任何有效文件路径！请检查清单文件。")
        sys.exit(1)

    print(f"[*] 正在从 {len(files)} 项源文件/片段装配代码...")

    user_specified_total_pages = args.total_pages is not None
    max_lines_limit = (args.total_pages * args.lines_per_page) if (user_specified_total_pages and args.align_boundary) else None
    est_printable_width_pt = (21.0 - args.left_margin - args.right_margin) * 28.3465
    est_char_limit = max(60, int(est_printable_width_pt / (args.font_size * 0.55)))
    assemble_target_pages = args.total_pages if (user_specified_total_pages and args.adaptive_pages and not args.txt_only) else None

    try:
        lines = assemble_source_files(
            files,
            convert_csharp_ns=not args.no_csharp_convert,
            strip_empty=not args.keep_empty_lines,
            insert_header=not args.no_file_headers,
            max_total_lines=max_lines_limit,
            align_boundary=args.align_boundary,
            target_pages=assemble_target_pages,
            char_limit=est_char_limit,
            keep_comments=args.keep_comments
        )
    except Exception as e:
        print(f"[错误] 代码提取与装配失败: {e}")
        sys.exit(1)

    # 运行独创性与通用度质量体检（门限与 SKILL.md 及 code_classification_standards.md 严格对齐）
    audit = audit_code_quality(lines)
    if audit:
        print("\n" + "-" * 60)
        print("【代码独创性与结构质量体检诊断 (Quality Audit)】")
        print(f"  有效代码总行数: {audit['total_lines']} 行 (实质代码: {audit['substantive_lines']} 行)")
        print(f"  纯大括号行占比: {audit['brace_pct']}%  |  有效注释保留率: {audit['comment_pct']}%")
        print(f"  通用系统 API 命中: {audit['generic_api_hits']} 处  |  基础 CRUD 模式词: {audit['crud_hits']} 处")
        print(f"  实质代码 5 行块重复率: {audit['dup_pct']}%")
        if audit['generic_api_hits'] > 30:
            print("  [预警] 通用硬件/系统 API 命中超过审查预警线 (>30 处)，建议参照 code_classification_standards.md 优化选材。")
        elif audit['generic_api_hits'] > 5:
            print("  [提示] 通用硬件/系统 API 命中高于优秀基准 (<=5 处)，可根据软件类型评估是否缩减底层探针。")
        if audit['brace_pct'] > 30.0:
            print("  [预警] 纯大括号比例超过审查预警线 (>30%)，请参照 code_classification_standards.md 避免碎片化拼接。")
        elif audit['brace_pct'] > 25.0:
            print("  [提示] 纯大括号比例高于优秀基准 (<=25%)，建议保留类结构与方法实现，避免碎片化拼接。")
        if audit['dup_pct'] > 25.0:
            print("  [预警] 实质代码 5 行块重复率超过审查预警线 (>25%)，请排查重复样板代码。")
        elif audit['dup_pct'] > 18.0:
            print("  [提示] 实质代码 5 行块重复率高于优秀基准 (<18%)，建议排查重复样板代码。")
        if audit['comment_pct'] < 3.0:
            print("  [提示] 有效注释保留率低于预警线 (<3%)，建议保留核心文档注释以提升可读性。")
        print("-" * 60 + "\n")

    total_lines = len(lines)
    if args.adaptive_pages:
        if user_specified_total_pages:
            if total_lines < args.total_pages:
                print(f"[错误] 源程序有效总行数 ({total_lines} 行) 小于期望的总页数 ({args.total_pages} 页)，无法完成自适应分页！")
                print("       根据《计算机软件著作权登记办法》，整套程序若不足 60 页，应提交全部源程序并按实际页数交存；请移除 --total-pages 或调整代码清单。")
                sys.exit(1)
            calc_pages = args.total_pages
            docx_target_pages = args.total_pages
        else:
            est_n_total = sum(estimate_visual_lines(l, est_char_limit) for l in lines)
            est_k = min(55, max(50, args.lines_per_page))
            calc_pages = max(1, math.ceil(est_n_total / est_k))
            docx_target_pages = None
        requested_target_mismatch = False
        print("[*] 启用全局动态固定行距与 Word 自然流式满页排版算法 [核心保护算法 · 严禁修改]")
        print(f"    动态统计 {total_lines} 行源码在 Word 中的总视觉行数，反推单页行数 K 与全局唯一固定行距 S，交由 Word 自然满页换页。")
    else:
        calc_pages = max(1, math.ceil(total_lines / args.lines_per_page))
        docx_target_pages = calc_pages
        target_display = args.total_pages if user_specified_total_pages else calc_pages
        requested_target_mismatch = user_specified_total_pages and calc_pages != args.total_pages
        print(f"[*] 代码装配完成: 总行数 {total_lines} 行，按单页 {args.lines_per_page} 行排版，计算页数: {calc_pages} 页 (目标页数: {target_display} 页)。")

    # Heuristic lexical check
    open_braces, close_braces = count_code_braces(lines)
    if open_braces != close_braces:
        print(f"[提示] 词法大括号检查：开括号 {open_braces} 个，闭括号 {close_braces} 个（可能包含跨文件结构或非配对字符，仅供参考）。")
    else:
        print(f"[*] 启发式大括号计数相等 ({open_braces}/{close_braces})；这不代表源码已通过语法或完整性校验。")

    if requested_target_mismatch and not args.txt_only:
        msg = f"[警告] 实际排版页数 ({calc_pages} 页) 与指定目标页数 ({args.total_pages} 页) 不一致！"
        if not args.allow_page_mismatch:
            print(f"{msg}\n       请调整清单文件、添加 --align-boundary 自动收拢行数，或传入 --total-pages {calc_pages} / --allow-page-mismatch。")
            sys.exit(1)
        else:
            print(msg)

    # 自动存放于项目名称专属子目录下，避免散落在桌面根目录
    norm_out = os.path.normpath(args.output_dir)
    if os.path.basename(norm_out) != clean_title:
        target_dir = os.path.join(norm_out, clean_title)
    else:
        target_dir = norm_out

    suffix_str = f"_{args.suffix}" if args.suffix else ""
    txt_path = os.path.join(target_dir, f"{file_base}{suffix_str}.txt")
    docx_path = os.path.join(target_dir, f"{file_base}{suffix_str}.docx")
    pdf_path = os.path.join(target_dir, f"{file_base}{suffix_str}.pdf")

    try:
        check_file_overwrite(txt_path, args.force)
        if not args.txt_only:
            check_file_overwrite(docx_path, args.force)
            if not args.no_pdf:
                check_file_overwrite(pdf_path, args.force)
    except (FileExistsError, PermissionError) as fe:
        print(f"[错误] {fe}")
        sys.exit(1)

    if args.txt_only:
        os.makedirs(target_dir, exist_ok=True)
        with open(txt_path, 'w', encoding='utf-8') as f:
            f.write('\n'.join(lines) + '\n')
        print(f"[+] TXT 源码生成成功: {txt_path} (有效行数: {len(lines)} 行)")
        print("[提示] 已按 TXT-only 模式结束；未生成 DOCX/PDF，也未执行页数核验。")
        print("\n" + "=" * 80)
        print("【软著源程序鉴别材料生成完成 (TXT模式)】")
        print(f"项目文件专属目录: {target_dir}")
        print(f"  1. TXT 纯代码源文件: {txt_path}")
        print("=" * 80)
        return

    try:
        calc_pages = build_docx(
            lines, docx_path,
            software_title=header_title,
            lines_per_page=args.lines_per_page,
            total_pages=docx_target_pages,
            font_size=args.font_size,
            line_spacing=args.line_spacing,
            top_margin=args.top_margin,
            bottom_margin=args.bottom_margin,
            left_margin=args.left_margin,
            right_margin=args.right_margin,
            adaptive_pages=args.adaptive_pages
        )
    except ValueError as ve:
        print(f"[错误] DOCX 排版安全校验未通过: {ve}")
        sys.exit(1)

    with open(txt_path, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines) + '\n')
    print(f"[+] TXT 源码生成成功: {txt_path} (有效行数: {len(lines)} 行)")
    print(f"[+] DOCX 排版件生成成功: {docx_path}")

    if not args.no_pdf:
        real_pages = export_pdf_via_word_safe(
            docx_path, pdf_path,
            expected_pages=calc_pages,
            strict=not args.allow_page_mismatch
        )
        if real_pages is not None:
            page_count, verified = real_pages
            if verified and requested_target_mismatch:
                print(f"[警告] PDF 与 Word 页数按实际内容核验一致 ({page_count} 页)，但未达到 --total-pages 指定目标 {args.total_pages} 页；该材料绝不能直接提交软著正式申报: {pdf_path}")
            elif verified:
                print(f"[+] PDF 打印件导出并核验成功: {pdf_path} (页数: {page_count} 页)")
            else:
                print(f"[警告] PDF 已导出但实际页数与目标不一致（已显式开启 --allow-page-mismatch 跳过阻断）。该材料仅供排版调试排查，绝不能直接提交软著申请: {pdf_path} (实际PDF页数: {page_count} 页)")
        else:
            print(f"[错误] PDF 导出失败或页数核验未通过！")
            sys.exit(1)

    print("\n" + "=" * 80)
    print("【软著源程序鉴别材料生成完成】")
    print(f"项目文件专属目录: {target_dir}")
    print(f"  1. TXT 纯代码源文件: {txt_path}")
    if not args.txt_only:
        print(f"  2. DOCX 原始排版件:   {docx_path}")
        if not args.no_pdf:
            print(f"  3. PDF 正式打印件:     {pdf_path}")
    print("=" * 80)

if __name__ == "__main__":
    main()
