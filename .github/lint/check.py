"""Compare Git trees with Ruff and local maintainability checks without logging source."""
import ast
import json
from collections import Counter
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

HEAD = 'HEAD'


def python_files(revision):
    if revision == HEAD:
        ref = HEAD
    elif revision == 'HEAD^':
        ref = 'HEAD^'
    elif re.fullmatch(r'[0-9a-f]{40}', revision):
        ref = bytes.fromhex(revision).hex()
    else:
        raise ValueError('Expected a full Git commit ID, HEAD or HEAD^')
    tree = subprocess.check_output(['git', 'ls-tree', '-rz', '--end-of-options', ref])
    for record in tree.split(b'\0'):
        if record.endswith(b'.py'):
            meta, path = record.split(b'\t', 1)
            mode, _, oid = meta.split()
            if mode in {b'100644', b'100755'}:
                yield path.decode(), oid.decode()


FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)
BRANCHES = (ast.If, ast.IfExp, ast.For, ast.AsyncFor, ast.While, ast.ExceptHandler, ast.Match)
LIMIT = 15


def functions(tree, scope=()):
    for node in ast.iter_child_nodes(tree):
        nested = scope
        if isinstance(node, (*FUNCTIONS, ast.ClassDef)):
            nested = (*scope, node.name)
            if isinstance(node, FUNCTIONS):
                yield node, nested
        yield from functions(node, nested)


def cognitive_score(node, depth=0):
    """Count nested decisions, boolean chains and alternate paths within one function."""
    score = int(isinstance(node, ast.BoolOp))
    if isinstance(node, BRANCHES):
        score += depth + 1
        depth += 1
    alternate = node.orelse if isinstance(node, ast.If) else []
    for child in ast.iter_child_nodes(node):
        if isinstance(child, (*FUNCTIONS, ast.ClassDef, ast.Lambda)):
            continue
        is_elif = alternate == [child] and isinstance(child, ast.If)
        if alternate and child is alternate[0] and not is_elif:
            score += 1
        score += cognitive_score(child, depth - int(is_elif))
    return score


def repeated_strings(tree):
    """Report each literal once per file, omitting docstrings and formatted fragments."""
    ignored = set()
    first = {}
    counts = Counter()
    for node in ast.walk(tree):
        if isinstance(node, ast.JoinedStr):
            ignored.update(node.values)
        if isinstance(node, (*FUNCTIONS, ast.Module, ast.ClassDef)) and ast.get_docstring(node) is not None:
            ignored.add(node.body[0].value)
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and node not in ignored and node.value.strip():
            counts[node.value] += 1
            first.setdefault(node.value, node.lineno)
    for value, count in counts.items():
        if count >= 3:
            yield first[value], 'repeated-string', value


def ruff_findings(folder, names):
    command = [sys.executable, '-I', '-m', 'ruff', 'check', '--isolated', '--no-cache',
               '--ignore-noqa', '--select', 'E4,E7,E9,F,C901', '--output-format', 'json',
               '--config', f'lint.mccabe.max-complexity={LIMIT}', '.']
    result = subprocess.run(command, cwd=folder, capture_output=True, text=True)
    if result.returncode not in (0, 1):
        raise RuntimeError('Ruff failed to complete')
    for issue in json.loads(result.stdout):
        file = Path(issue['filename']).relative_to(folder.resolve())
        line = issue['location']['row']
        code = issue['code']
        key = names[file][line] if code == 'C901' else issue['message']
        yield file, line, code, key


def analyze(folder, paths):
    names = {}
    for file, path in paths.items():
        try:
            tree = ast.parse((folder / file).read_bytes())
        except (SyntaxError, ValueError):
            raise RuntimeError(f'Invalid Python in {ascii(path)}') from None
        names[file] = {}
        for node, scope in functions(tree):
            names[file][node.lineno] = scope
            if cognitive_score(node) > LIMIT:
                yield (path, 'cognitive-complexity', scope), node.lineno
        for line, code, key in repeated_strings(tree):
            yield (path, code, key), line
    if paths:
        for file, line, code, key in ruff_findings(folder, names):
            yield (paths[file], code, key), line


def findings(revision):
    # Only materialize regular Python blobs. Run the linter outside the checkout.
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        paths = {}
        for index, (path, oid) in enumerate(python_files(revision)):
            file = Path(f'file_{index}.py')
            paths[file] = path
            (folder / file).write_bytes(subprocess.check_output(['git', 'cat-file', 'blob', oid]))
        yield from analyze(folder, paths)


def main(base, head):
    baseline = Counter(key for key, _ in findings(base))
    added = 0
    for key, line in findings(head):
        if baseline[key]:
            baseline[key] -= 1
            continue
        path, code, _ = key
        print(f'{ascii(path)}:{line}: {code}')
        added += 1
    print(f'{added} new Python maintainability findings')
    return int(added > 0)


if __name__ == '__main__':
    sys.exit(main(sys.argv[1], HEAD))
