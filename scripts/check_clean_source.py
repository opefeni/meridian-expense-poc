from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
FORBIDDEN_NAMES = {
    ".coverage",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    "__pycache__",
    "node_modules",
    "dist",
    "meridian.db",
    "test.db",
}
FORBIDDEN_SUFFIXES = {".pyc", ".pyo", ".tsbuildinfo"}

violations: list[str] = []
for path in ROOT.rglob("*"):
    if any(part in FORBIDDEN_NAMES for part in path.parts) or path.suffix in FORBIDDEN_SUFFIXES:
        violations.append(str(path.relative_to(ROOT)))

if violations:
    print("Forbidden generated/runtime artifacts found:")
    print("\n".join(sorted(violations)))
    sys.exit(1)
print("Source tree is clean")
