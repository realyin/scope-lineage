# vendor/：离线安装用的文件

流水线不能访问外网，所以工具和 Skill 放在这里，版本和 `VERSIONS.json` 一致。只有总负责人改这个目录，和 `VERSIONS.json` 放在同一个 MR 里。

| 目录 | 是什么 | 从哪来 |
| --- | --- | --- |
| `wheels/` | `scope-lineage` 及全部依赖的安装包（Linux x86_64，Python 3.11–3.13） | PyPI |
| `skills/scope-lineage-ontology/` | 建模流程的手册、模板、脚本（流水线用其中的 `scripts/catalog_check.py`） | 工具仓库同版本 tag |
| `skills/scope-lineage/` | 血缘 Skill（建模流程 S1 要用） | 工具仓库同版本 tag |

## 升级到新版本（例如 X.Y.Z）

在一台能上网的机器上：

```bash
V=X.Y.Z
rm -rf vendor/wheels && mkdir -p vendor/wheels
# 1. 工具和依赖。逐个 Python 版本下载：pip 判断「哪个 Python 版本才需要的依赖」时，
#    有时会按下载机器本身的版本判断，只下一次会漏包（0.21.0 时就漏过 typing_extensions）
for py in 3.11 3.12 3.13; do
  python3 -m pip download "scope-lineage==$V" "typing_extensions>=4.4" -d vendor/wheels \
    --only-binary=:all: --implementation cp --python-version $py \
    --platform manylinux2014_x86_64 --platform manylinux_2_17_x86_64
done
# 2. Skill
rm -rf vendor/skills
git -C <工具仓库的克隆> archive "v$V" skills/scope-lineage-ontology skills/scope-lineage | tar -x -C vendor
# 3. 离线试装（有 uv 的话），三个 Python 版本都要成功
for py in 3.11 3.12 3.13; do
  uv pip install --offline --no-index --find-links vendor/wheels \
    --python-platform x86_64-manylinux_2_17 --python-version $py --target /tmp/vendor-check-$py "scope-lineage==$V"
done
```

然后改 `VERSIONS.json`，一起提一个 MR（规范第 14 节「升级」）。

**Runner 的限制**（以 glibc 2.28、Python 3.11 的镜像为例）：流水线不用 pip，用 `tools/vendor_install.py` 直接解包。所以：

- 带编译代码的依赖（目前只有 `rpds_py`）必须有 cp311 的 Linux x86_64 安装包，平台标签不能高于 `manylinux_2_28`。
  上面第 1 步只下 `manylinux_2_17`；哪天某个依赖不再出这个标签，可以加一个 `--platform manylinux_2_28_x86_64` 再下；
- 哪天某个依赖不再支持 3.11，第 3 步会失败——那就先不升级，找运维换一个新一点的镜像；
- 第 3 步至少 3.11 必须成功。

Runner 不是 Linux x86_64，或 Python 不在 3.11–3.13，把上面的 `--platform` / `--python-version` 换成对应的值重下。
