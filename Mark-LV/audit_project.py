import ast
import os
from pathlib import Path

ROOT = Path(".")
SKIP = {".git", ".venv", "venv", "__pycache__", "node_modules"}

report = []

for path in sorted(ROOT.rglob("*")):
    if any(part in SKIP for part in path.parts):
        continue

    if not path.is_file():
        continue

    if path.suffix.lower() not in {
        ".py", ".md", ".txt", ".toml", ".yaml", ".yml", ".json"
    }:
        continue

    report.append(f"\n{'=' * 90}\nFILE: {path}\n{'=' * 90}\n")

    if path.suffix == ".py":
        try:
            source = path.read_text(encoding="utf-8")
            tree = ast.parse(source)

            for node in ast.walk(tree):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    args = [a.arg for a in node.args.args]
                    report.append(
                        f"FUNCTION: {node.name}({', '.join(args)}) "
                        f"LINE: {node.lineno}\n"
                    )
                elif isinstance(node, ast.ClassDef):
                    report.append(
                        f"CLASS: {node.name} LINE: {node.lineno}\n"
                    )

                elif isinstance(node, (ast.Import, ast.ImportFrom)):
                    report.append(
                        f"IMPORT: {ast.unparse(node)}\n"
                    )

            report.append("\nSOURCE CODE:\n")
            report.append(source)
            report.append("\n")

        except Exception as e:
            report.append(f"ANALYSIS ERROR: {e}\n")

    else:
        try:
            report.append(path.read_text(encoding="utf-8"))
        except Exception as e:
            report.append(f"READ ERROR: {e}\n")

Path("PROJECT_COMPLETE_AUDIT.txt").write_text(
    "".join(report), encoding="utf-8"
)

print("Project audit generated successfully.")
print("File: PROJECT_COMPLETE_AUDIT.txt")
