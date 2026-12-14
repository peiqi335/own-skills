# own-skills 安装指南

先安装 Python 3.10 或更高版本。将整个 ZIP 解压到临时目录，保留安装包，便于之后检查、更新或回退。安装器会把所选技能复制到目标项目。首次安装 Python 依赖时需要联网。

## 第一次安装

1. 按系统打开下表中的文件。若文件管理器只显示脚本内容，或解压后没有执行权限，可在解压后的安装器目录打开终端，使用同一行的命令。
2. 选择全部安装或自定义安装，再选择客户端和项目。项目路径指你要用技能的工作目录。已有技能目录时可直接指定该目录。
3. 检查目标路径、所选技能和安装结果。保留安装器显示的 Python 路径。在客户端重新打开项目，新建会话，点名已安装的技能，例如「检查 format-tables 能否运行，给我看随包示例」。

| 系统 | 启动文件 | 终端命令 |
|---|---|---|
| Windows | `安装-Windows.bat` | `py -3 -X utf8 install.py` |
| macOS | `安装-macOS.command` | `python3 -X utf8 install.py` |
| Linux | `安装-Linux.sh` | `python3 -X utf8 install.py` |

## 调用技能

`primer-blast`、`blastn` 和 `gdv` 需要手动选择。以 blastn 为例，Codex 输入 `$blastn`，OpenCode V2 输入 `@blastn`，Antigravity 输入 `/blastn`，OpenCode V1 在对话中明确要求使用该技能。Antigravity 和 OpenCode V1 不保证屏蔽自动调用。凝胶标注、科研制图和科研制表可直接描述任务，也可以点名。

## 检查、更新和回退

早期本地开发版 2.0.2 的版本号高于三个资料技能的 2.0.0，安装器会拒绝直接降级。请在新项目中独立试装并核对定制与历史成果，保留原安装。

重新打开安装器，选择操作并指向原来的项目或技能目录。更新时使用新下载的总包。先检查版本和本地修改，保存需要保留的定制内容。更新不会自动合并这些修改。回退使用本机备份，请保留技能目录旁的 `own-skills-backups` 和 `own-skills-env`。

也可以在此目录运行命令。以下示例使用 macOS 或 Linux，Windows 把 `python3` 换成 `py -3`。将项目路径换成实际路径。

```bash
python3 -X utf8 install.py install --project "/path/to/project" --skill format-tables
python3 -X utf8 install.py status --project "/path/to/project"
python3 -X utf8 install.py doctor --project "/path/to/project"
python3 -X utf8 install.py update --project "/path/to/project" --skill format-tables
python3 -X utf8 install.py rollback --project "/path/to/project" --skill format-tables
```

用 `--skills-dir` 代替 `--project` 时直接指定技能目录。安装时省略 `--skill` 会选择全部技能。仅在当前 Python 已有依赖时使用 `--no-deps`。各技能的说明和示例位于 `skills/<技能名>/`，总包与各技能的版本对应关系见 `manifest.json`。

## 遇到环境问题

- 无法启动时，先在终端确认 Python 版本。Linux 还需当前 Python 能创建带 pip 的虚拟环境。
- 若提示缺少中文字体，安装 Noto Sans CJK SC 的常规和粗体，重启客户端。使用 Fontconfig 的环境可运行 `fc-match "Noto Sans CJK SC"` 检查实际选中的字体。
- GDV 制图需要系统 Cairo。Windows 需让运行 Python 的进程能找到与其架构匹配的 Cairo DLL，可用 `CAIROCFFI_DLL_DIRECTORIES` 指定 DLL 目录。macOS 使用 Homebrew 时可安装 `cairo` 和 `fontconfig`。Linux 使用系统软件包管理器安装 Cairo 和中文字体。依赖变化后重新运行环境检查。
- 完整制图校样另需 Inkscape 和 Poppler。表格和幻灯片需用相应软件检查最终显示效果。安装器不会自动修改系统软件或字体。
