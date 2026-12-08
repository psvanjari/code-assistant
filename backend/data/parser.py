"""
Tree-sitter parser for Python and Java source files.

Reads a source file and returns a list of Class and Function definitions,
each with the properties required by the graph schema (ADR-001 §2 Decision 3).

Public API (unchanged from Phase 2.3):
    parse_file(path)      -> list[dict]   (dispatches by extension)
    extract_imports(path) -> list[str]    (dispatches by extension)

Supported extensions: .py, .java

This module has NO dependencies on Neo4j, ChromaDB, or Gemini.
It only knows how to read a file and return its structure.
"""

from pathlib import Path
import tree_sitter_python as tspython
import tree_sitter_java as tsjava
from tree_sitter import Language, Parser


# Load grammars ONCE at module import time.
_PY_LANGUAGE = Language(tspython.language())
_JAVA_LANGUAGE = Language(tsjava.language())
_PY_PARSER = Parser(_PY_LANGUAGE)
_JAVA_PARSER = Parser(_JAVA_LANGUAGE)


# ============================================================
# Shared helpers
# ============================================================

def _name_of(node, source_bytes):
    """Extract the identifier name from a definition node."""
    name_node = node.child_by_field_name("name")
    return source_bytes[name_node.start_byte:name_node.end_byte].decode("utf-8")


def _text(node, source_bytes):
    """Return the raw source text of a node."""
    return source_bytes[node.start_byte:node.end_byte].decode("utf-8")


# ============================================================
# Python
# ============================================================

def _walk_python(node, source_bytes, file_path, enclosing_class, results):
    if node.type == "class_definition":
        name = _name_of(node, source_bytes)
        results.append({
            "kind": "Class",
            "name": name,
            "file_path": file_path,
            "start_line": node.start_point[0] + 1,
            "end_line": node.end_point[0] + 1,
        })
        for child in node.children:
            _walk_python(child, source_bytes, file_path, name, results)
        return

    if node.type == "function_definition":
        name = _name_of(node, source_bytes)
        calls = _extract_python_calls(node, source_bytes)
        results.append({
            "kind": "Function",
            "name": name,
            "file_path": file_path,
            "start_line": node.start_point[0] + 1,
            "end_line": node.end_point[0] + 1,
            "is_method": enclosing_class is not None,
            "class_name": enclosing_class,
            "calls": calls,
        })
        for child in node.children:
            _walk_python(child, source_bytes, file_path, None, results)
        return

    for child in node.children:
        _walk_python(child, source_bytes, file_path, enclosing_class, results)


def _extract_python_calls(func_node, source_bytes):
    calls = set()

    def recurse(node, is_root=False):
        if not is_root and node.type in ("function_definition", "class_definition"):
            return
        if node.type == "call":
            fn = node.child_by_field_name("function")
            if fn is not None:
                if fn.type == "identifier":
                    calls.add(_text(fn, source_bytes))
                elif fn.type == "attribute":
                    attr = fn.child_by_field_name("attribute")
                    if attr is not None:
                        calls.add(_text(attr, source_bytes))
        for child in node.children:
            recurse(child, is_root=False)

    recurse(func_node, is_root=True)
    return sorted(calls)


def _parse_python_file(path):
    source_bytes = path.read_bytes()
    tree = _PY_PARSER.parse(source_bytes)
    results = []
    _walk_python(tree.root_node, source_bytes, str(path), None, results)
    return results


def _extract_python_imports(path):
    source_bytes = path.read_bytes()
    tree = _PY_PARSER.parse(source_bytes)
    modules = []

    def recurse(node):
        if node.type == "import_statement":
            for child in node.children:
                if child.type == "dotted_name":
                    modules.append(_text(child, source_bytes))
                elif child.type == "aliased_import":
                    for subchild in child.children:
                        if subchild.type == "dotted_name":
                            modules.append(_text(subchild, source_bytes))
                            break
        elif node.type == "import_from_statement":
            module_node = node.child_by_field_name("module_name")
            if module_node is not None:
                modules.append(_text(module_node, source_bytes))
        for child in node.children:
            recurse(child)

    recurse(tree.root_node)
    return sorted({m.lstrip(".") for m in modules if m})


# ============================================================
# Java
# ============================================================

_JAVA_CLASS_TYPES = ("class_declaration", "interface_declaration", "enum_declaration")
_JAVA_FUNCTION_TYPES = ("method_declaration", "constructor_declaration")


def _walk_java(node, source_bytes, file_path, enclosing_class, results):
    if node.type in _JAVA_CLASS_TYPES:
        name = _name_of(node, source_bytes)
        results.append({
            "kind": "Class",
            "name": name,
            "file_path": file_path,
            "start_line": node.start_point[0] + 1,
            "end_line": node.end_point[0] + 1,
        })
        for child in node.children:
            _walk_java(child, source_bytes, file_path, name, results)
        return

    if node.type in _JAVA_FUNCTION_TYPES:
        name = _name_of(node, source_bytes)
        calls = _extract_java_calls(node, source_bytes)
        results.append({
            "kind": "Function",
            "name": name,
            "file_path": file_path,
            "start_line": node.start_point[0] + 1,
            "end_line": node.end_point[0] + 1,
            "is_method": enclosing_class is not None,
            "class_name": enclosing_class,
            "calls": calls,
        })
        for child in node.children:
            _walk_java(child, source_bytes, file_path, enclosing_class, results)
        return

    for child in node.children:
        _walk_java(child, source_bytes, file_path, enclosing_class, results)


def _extract_java_calls(method_node, source_bytes):
    """Extract method names invoked inside a Java method or constructor."""
    calls = set()

    def recurse(node, is_root=False):
        if not is_root and node.type in _JAVA_FUNCTION_TYPES + _JAVA_CLASS_TYPES:
            return
        if node.type == "method_invocation":
            name_node = node.child_by_field_name("name")
            if name_node is not None:
                calls.add(_text(name_node, source_bytes))
        for child in node.children:
            recurse(child, is_root=False)

    recurse(method_node, is_root=True)
    return sorted(calls)


def _parse_java_file(path):
    source_bytes = path.read_bytes()
    tree = _JAVA_PARSER.parse(source_bytes)
    results = []
    _walk_java(tree.root_node, source_bytes, str(path), None, results)
    return results


def _extract_java_imports(path):
    source_bytes = path.read_bytes()
    tree = _JAVA_PARSER.parse(source_bytes)
    modules = []

    def recurse(node):
        if node.type == "import_declaration":
            for child in node.children:
                if child.type in ("scoped_identifier", "identifier"):
                    modules.append(_text(child, source_bytes))
                    break
        for child in node.children:
            recurse(child)

    recurse(tree.root_node)
    return sorted({m for m in modules if m})


# ============================================================
# Public API — dispatches by file extension
# ============================================================

def parse_file(path):
    """Parse a .py or .java file. Raises ValueError for other extensions."""
    path = Path(path)
    ext = path.suffix.lower()
    if ext == ".py":
        return _parse_python_file(path)
    elif ext == ".java":
        return _parse_java_file(path)
    else:
        raise ValueError(f"Unsupported file extension: {ext} ({path})")


def extract_imports(path):
    """Return a sorted list of imported module names. Raises for unsupported extensions."""
    path = Path(path)
    ext = path.suffix.lower()
    if ext == ".py":
        return _extract_python_imports(path)
    elif ext == ".java":
        return _extract_java_imports(path)
    else:
        raise ValueError(f"Unsupported file extension: {ext} ({path})")