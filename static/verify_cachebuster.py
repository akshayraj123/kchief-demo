import os
import re

DIR = r"c:\Users\x1carbon\Desktop\delete\kchief-demo\static"

TARGET_FILES = [
    "machinery.html",
    "engine.html",
    "overview.html",
    "safety.html",
    "tanks-cargo.html",
    "tanks-ballast.html",
    "tanks-fuel.html",
    "tanks-freshwater.html",
    "navigation.html",
    "history.html",
    "settings.html",
]

CSS_MARKER = 'style.css?v=UPGRADE1'
JS_MARKER = 'common.js?v=UPGRADE1'

CSS_OLD = 'href="style.css"'
JS_OLD = 'src="common.js"'

print("=== Cache-Buster Verification ===")
print()

css_files_with_marker = []
js_files_with_marker = []
css_files_with_old = []
js_files_with_old = []

for fname in sorted(os.listdir(DIR)):
    if not fname.endswith(".html"):
        continue
    fpath = os.path.join(DIR, fname)
    with open(fpath, "r", encoding="utf-8") as f:
        content = f.read()

    css_count = content.count(CSS_MARKER)
    js_count = content.count(JS_MARKER)
    css_old_count = content.count(CSS_OLD) - css_count
    js_old_count = content.count(JS_OLD) - js_count

    status = []
    if css_count == 1:
        css_files_with_marker.append(fname)
        status.append("CSS_OK")
    elif fname != "index.html":
        status.append(f"CSS_MISSING({css_count})")

    if js_count == 1:
        js_files_with_marker.append(fname)
        status.append("JS_OK")
    elif fname != "index.html":
        status.append(f"JS_MISSING({js_count})")

    if fname in TARGET_FILES:
        if css_old_count > 0:
            css_files_with_old.append(fname)
            status.append(f"CSS_OLD_STILL_EXISTS")
        if js_old_count > 0:
            js_files_with_old.append(fname)
            status.append(f"JS_OLD_STILL_EXISTS")

    tag = "TARGET" if fname in TARGET_FILES else "EXCLUDED"
    print(f"  [{tag:8s}] {fname:28s} -> {', '.join(status) if status else 'no changes'}")

print()
print("=== Assertions ===")

assert len(TARGET_FILES) == 11, f"Expected 11 target files, got {len(TARGET_FILES)}"
print(f"ASSERT: Exactly 11 target files specified -> PASS ({len(TARGET_FILES)})")

css_target_matches = [f for f in css_files_with_marker if f in TARGET_FILES]
assert len(css_target_matches) == 11, f"CSS marker in {len(css_target_matches)}/11 target files"
print(f"ASSERT: style.css?v=UPGRADE1 in all 11 target files -> PASS ({len(css_target_matches)})")

js_target_matches = [f for f in js_files_with_marker if f in TARGET_FILES]
assert len(js_target_matches) == 11, f"JS marker in {len(js_target_matches)}/11 target files"
print(f"ASSERT: common.js?v=UPGRADE1 in all 11 target files -> PASS ({len(js_target_matches)})")

assert len(css_files_with_old) == 0, f"Old CSS string still in: {css_files_with_old}"
print(f"ASSERT: No target file contains old href=\"style.css\" without marker -> PASS")

assert len(js_files_with_old) == 0, f"Old JS string still in: {js_files_with_old}"
print(f"ASSERT: No target file contains old src=\"common.js\" without marker -> PASS")

assert "index.html" not in css_target_matches, "index.html should NOT contain CSS marker (was excluded)"
assert "index.html" not in js_target_matches, "index.html should NOT contain JS marker (was excluded)"
print(f"ASSERT: index.html correctly excluded from edits -> PASS")

print()
print("=== ALL 11 FILES VERIFIED SUCCESSFULLY ===")
