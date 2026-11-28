import os

print("Current dir:", os.path.abspath("."))
for root, dirs, files in os.walk("."):
    print("Root:", root)
    print("Dirs:", dirs)
    print("Files:", files)
parent = os.path.abspath("..")
print("Parent:", parent)
try:
    print("Parent files:", os.listdir(parent))
except Exception as e:
    print("Parent error:", e)
