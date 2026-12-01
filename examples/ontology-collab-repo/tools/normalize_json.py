"""把目录下所有 JSON 统一成「两格缩进、不转义中文、不排序、末尾换行」。

用法：
  python3 tools/normalize_json.py <目录> [<目录> ...]          就地改写
  python3 tools/normalize_json.py --check <目录> [<目录> ...]  只检查，有没统一的文件就退出 1
"""
import json
import pathlib
import sys

args = sys.argv[1:]
check = bool(args) and args[0] == "--check"
roots = args[1:] if check else args
if not roots:
    sys.exit(__doc__)
changed = []
for root in roots:
    for path in sorted(pathlib.Path(root).rglob("*.json")):
        text = path.read_text(encoding="utf-8")
        try:
            data = json.loads(text)
        except json.JSONDecodeError as error:
            print(f"不是合法 JSON：{path}：{error}")
            changed.append(path)
            continue
        new = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
        if new != text:
            changed.append(path)
            if check:
                print(f"格式没统一：{path}")
            else:
                path.write_text(new, encoding="utf-8")
                print(f"已统一：{path}")
sys.exit(1 if check and changed else 0)
