"""
Tree-sitter parser for Python source files.

Reads a .py file and returns a list of Class and Function definitions,
each with the properties required by the graph schema (ADR-001 §2 Decision 3).

A single file produces a list of dicts like:

    {"kind": "Class",    "name": "Calculator", "file_path": "...", "start_line": 9, "end_line": 16}
    {"kind": "Function", "name": "compute",    "file_path": "...", "start_line": 13, "end_line": 16,
     "is_method": True,  "class_name": "Calculator"}

This module has NO dependencies on Neo4j, ChromaDB, or Gemini.
It only knows how to read a file and return its structure.
"""

from pathlib import Path
import tree_sitter_python as tspython
from tree_sitter import Language, Parser

# Load the Python grammar ONCE at module import time.
# Building it per-call would be slow.
PY_LANGUAGE = Language(tspython.language())
_parser = Parser(PY_LANGUAGE)


def _name_of(node, source_bytes):
    """Extract the identifier name from a definition node."""
    name_node = node.child_by_field_name("name")
    return source_bytes[name_node.start_byte:name_node.end_byte].decode("utf-8")

def _text(node, source_bytes):
    """Return the raw source text of a node."""
    return source_bytes[node.start_byte:node.end_byte].decode("utf-8")

def _extract_calls_from_body(func_node, source_bytes):
    """
    Walk a function_definition node's body and return a set of called names.

    Handles two AST shapes:
      - call with function=identifier       → direct call:  add(a, b)
      - call with function=attribute         → method call:   obj.compute(x)

    Recurses into nested blocks (if/for/while/try) but NOT into nested
    function or class definitions — calls inside a nested def are that
    nested def's calls, not ours.
    """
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


def _walk(node, source_bytes, file_path, enclosing_class, results):
    """
    Recursively walk the AST, appending Class and Function entries to results.

    enclosing_class: the name of the nearest enclosing class, or None.
                     Used to set is_method / class_name on functions.
    """
    if node.type == "class_definition":
        name = _name_of(node, source_bytes)
        results.append({
            "kind": "Class",
            "name": name,
            "file_path": file_path,
            "start_line": node.start_point[0] + 1,   # tree-sitter lines are 0-indexed
            "end_line": node.end_point[0] + 1,
        })
        # Recurse into the class body, carrying down the new enclosing class name.
        for child in node.children:
            _walk(child, source_bytes, file_path, name, results)
        return

    if node.type == "function_definition":
        name = _name_of(node, source_bytes)
        calls = _extract_calls_from_body(node, source_bytes)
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
        # Recurse into the function body, but reset enclosing_class:
        # a function defined inside a function is NOT a method.
        for child in node.children:
            _walk(child, source_bytes, file_path, None, results)
        return

    # Not a class or function node — keep walking, preserving enclosing_class.
    for child in node.children:
        _walk(child, source_bytes, file_path, enclosing_class, results)


def parse_file(path):
    """
    Parse a single .py file and return a list of definitions.

    Parameters
    ----------
    path : str | Path
        Path to a Python source file.

    Returns
    -------
    list[dict]
        One dict per Class/Function, in source order.
    """
    path = Path(path)
    source_bytes = path.read_bytes()
    tree = _parser.parse(source_bytes)

    results = []
    _walk(tree.root_node, source_bytes, str(path), None, results)
    return results

def extract_imports(path):
    """
    Return a sorted list of module names imported by this file.

    Handles both import forms:
        import os, sys                          →  ["os", "sys"]
        import numpy as np                      →  ["numpy"]
        from calculator import Calculator, subtract  →  ["calculator"]
        from a.b.c import X                     →  ["a.b.c"]

    Relative imports (from . import X, from .foo import y) are returned
    with their leading dots stripped; the caller is responsible for
    resolving them against the package structure.
    """
    path = Path(path)
    source_bytes = path.read_bytes()
    tree = _parser.parse(source_bytes)

    modules = []

    def recurse(node):
        if node.type == "import_statement":
            # Each child is either dotted_name (import os)
            # or aliased_import (import numpy as np)
            for child in node.children:
                if child.type == "dotted_name":
                    modules.append(_text(child, source_bytes))
                elif child.type == "aliased_import":
                    # first dotted_name child is the module; the rest is "as name"
                    for subchild in child.children:
                        if subchild.type == "dotted_name":
                            modules.append(_text(subchild, source_bytes))
                            break

        elif node.type == "import_from_statement":
            # field name "module_name" carries the "from X" part
            module_node = node.child_by_field_name("module_name")
            if module_node is not None:
                modules.append(_text(module_node, source_bytes))

        for child in node.children:
            recurse(child)

    recurse(tree.root_node)

    # Deduplicate and strip leading dots from relative imports
    return sorted({m.lstrip(".") for m in modules if m})