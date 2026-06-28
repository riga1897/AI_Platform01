import os

file_path = 'docs/roadmap.md'
with open(file_path, 'r') as f:
    lines = f.readlines()

found = False
for i, line in enumerate(lines):
    if '<<<<<<<' in line or '=======' in line or '>>>>>>>' in line:
        print(f"{i+1}: {line.strip()}")
        found = True

if not found:
    print("No conflict markers found.")
