import codecs
with codecs.open('app.py', 'r', encoding='utf-8', errors='replace') as f:
    lines = f.readlines()

# Find lines with problematic lengths or content
for i, line in enumerate(lines[80:100], start=81):
    if len(line) < 50 or ('  ' in line and len(line) < 100):
        print(f"Line {i} (len={len(line)}): {repr(line)}")
