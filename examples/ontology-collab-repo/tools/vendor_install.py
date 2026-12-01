"""不用 pip，把 vendor/wheels 里的安装包解到一个目录（流水线用：镜像里不一定有 pip，也装不了东西）。

用法：python3 tools/vendor_install.py <安装包目录> <目标目录> <包名==版本>

- 只挑和当前 Python、当前平台对得上的安装包（纯 Python 包，或 cpXY + 本平台的包）；
  同一个包有两个能用的版本就报错；
- 解到 <目标目录>/lib，并按安装包里登记的命令生成 <目标目录>/bin/<命令>；
- 最后核对 <包名==版本> 确实装上了，否则退出 1。

用完把 <目标目录>/bin 加进 PATH。只用标准库。
"""
import platform
import re
import stat
import sys
import zipfile
from pathlib import Path


def norm(name: str) -> str:
    return re.sub(r"[-_.]+", "_", name).lower()


def platform_ok(tag: str) -> bool:
    machine = platform.machine().lower()
    machine = {"amd64": "x86_64", "arm64": "arm64", "aarch64": "aarch64"}.get(machine, machine)
    tags = tag.split(".")
    if sys.platform.startswith("linux"):
        return any(t.startswith("manylinux") and t.endswith(machine) for t in tags)
    if sys.platform == "darwin":
        return any(t.startswith("macosx") and (t.endswith(machine) or t.endswith("universal2")) for t in tags)
    return False


def usable(filename: str):
    """返回 (规范化包名, 版本)；和当前环境对不上返回 None。"""
    parts = filename[:-4].split("-")
    if len(parts) not in (5, 6):
        return None
    name, version, py, abi, plat = parts[0], parts[1], parts[-3], parts[-2], parts[-1]
    cp = f"cp{sys.version_info.major}{sys.version_info.minor}"
    if abi == "none" and plat == "any" and any(t in ("py3", f"py{sys.version_info.major}{sys.version_info.minor}") for t in py.split(".")):
        return norm(name), version
    if cp in py.split(".") and abi in (cp, "abi3") and platform_ok(plat):
        return norm(name), version
    return None


def console_scripts(zf: zipfile.ZipFile):
    names = [n for n in zf.namelist() if n.endswith(".dist-info/entry_points.txt")]
    if not names:
        return []
    found, section = [], None
    for line in zf.read(names[0]).decode("utf-8").splitlines():
        line = line.strip()
        if line.startswith("["):
            section = line.strip("[]")
        elif section == "console_scripts" and "=" in line:
            cmd, target = (x.strip() for x in line.split("=", 1))
            found.append((cmd, target))
    return found


def main() -> int:
    if len(sys.argv) != 4 or "==" not in sys.argv[3]:
        sys.exit(__doc__)
    wheels, target, want = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
    want_name, want_version = norm(want.split("==")[0]), want.split("==")[1]
    lib, bin_dir = target / "lib", target / "bin"
    lib.mkdir(parents=True, exist_ok=True)
    bin_dir.mkdir(parents=True, exist_ok=True)

    picked: dict[str, tuple[str, Path]] = {}
    for whl in sorted(wheels.glob("*.whl")):
        hit = usable(whl.name)
        if hit is None:
            continue
        name, version = hit
        if name in picked and picked[name][0] != version:
            print(f"{name} 有两个能用的版本：{picked[name][0]}、{version}")
            return 1
        picked[name] = (version, whl)

    if picked.get(want_name, (None,))[0] != want_version:
        have = picked.get(want_name, ("没有",))[0]
        print(f"{wheels} 里没有能在 Python {platform.python_version()} / {sys.platform}-{platform.machine()} 上用的 {want}（找到：{have}）")
        return 1

    for name, (version, whl) in sorted(picked.items()):
        with zipfile.ZipFile(whl) as zf:
            zf.extractall(lib)
            for cmd, entry in console_scripts(zf):
                module, func = entry.split(":")
                script = bin_dir / cmd
                script.write_text(
                    f"#!{sys.executable}\n"
                    "import sys\n"
                    f"sys.path.insert(0, {str(lib.resolve())!r})\n"
                    f"from {module} import {func.strip()}\n"
                    f"sys.exit({func.strip()}())\n",
                    encoding="utf-8",
                )
                script.chmod(script.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        print(f"装上 {name} {version}")
    print(f"命令在 {bin_dir}，请加进 PATH")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
