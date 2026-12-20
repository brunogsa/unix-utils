import importlib.util
from importlib.machinery import SourceFileLoader
from pathlib import Path


def test_reads_added_lines_across_hunks_and_ignores_files_without_added_text():
    scripts = Path(__file__).resolve().parents[1]
    source = scripts / "check-plan-id-leaks.py"
    spec = importlib.util.spec_from_file_location("check-plan-id-leaks", source)
    assert spec is not None and isinstance(spec.loader, SourceFileLoader)
    code = spec.loader.get_code(spec.name)
    assert code is not None
    module = importlib.util.module_from_spec(spec)
    checkout_scripts = scripts.parent if scripts.name == "mutants" else scripts
    module.__file__ = str(checkout_scripts / source.name)
    exec(code, vars(module))

    diff = """\
diff --git a/edit.txt b/edit.txt
index 5678421..5be4a4a 100644
--- a/edit.txt
+++ b/edit.txt
@@ -1,2 +1,3 @@
 context
-removed
+first addition
+++ this is file content
@@ -8 +9 @@
-replace me
+replacement
diff --git a/delete.txt b/delete.txt
deleted file mode 100644
--- a/delete.txt
+++ /dev/null
@@ -1 +0,0 @@
-deleted
diff --git a/binary.dat b/binary.dat
Binary files a/binary.dat and b/binary.dat differ
diff --git a/new.txt b/new.txt
new file mode 100644
--- /dev/null
+++ b/new.txt
@@ -0,0 +1 @@
+new file
"""

    assert list(module.get_added_lines(diff)) == [
        ("edit.txt", 2, "first addition"),
        ("edit.txt", 3, "++ this is file content"),
        ("edit.txt", 9, "replacement"),
        ("new.txt", 1, "new file"),
    ]
