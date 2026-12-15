# 维护、定档与回退

六个技能共用开发仓库，各自安装、定档和升级。开发时修改 `skills/<名称>/` 下的通用内容。只适用于一个课题的规则、专用程序和原始资料留在该课题中。已经安装的目录不会自动跟随本仓库变化。

## 本地发行目录

- 正式总包存入 `dist/bundles/<总版本>/`，独立技能包存入 `dist/releases/<名称>/<版本>/`。每版保留原包和 `SHA256SUMS`。
- 试构建、试装和下载复核使用 `dist/tmp/` 下的新目录。示例路径已占用时另选空闲路径。核验后只清理本次临时产物，有保留价值的非正式版本移入 `dist/archive/<说明>/`。

## 统一发行

根目录 `VERSION` 记录总包版本。各技能保留独立版本和定档记录。发布时使用 `v<总包版本>` 标签，保留原有单技能标签。一次发行按影响最大的变化递增一次总包版本。

| 变化 | 总包 | 技能 |
|---|---|---|
| 修复问题、仅修复安装器或修改包内说明 | 补丁号 | 仅变动的技能递增补丁号 |
| 增加兼容功能或新增技能 | 次版本 | 有新功能的技能递增次版本，新技能从 1.0.0 开始 |
| 删除技能或不兼容变更 | 主版本 | 出现不兼容变更的技能递增主版本 |
| 只改仓库首页或 CI | 保持 | 保持 |

同步更新根目录版本索引及[随包发行说明](bundle-changelog.md)。总包内只包含登记的发行资源和展开的独立技能。单技能安装、打包和定档命令仍可单独使用。

在已安装开发依赖的环境执行以下命令。构建使用新目录，核验会按当前源码重建并比较 ZIP 和 SHA256SUMS。

```bash
python -B tools/bundle.py build --output dist/tmp/build
python -B tools/bundle.py verify dist/tmp/build
python -X utf8 -B tools/check_bundle.py dist/tmp/build
```

[CI](../.github/workflows/public.yml) 在 Linux 构建一次，三端下载同一 ZIP，分别执行公共回归、独立包检查和总包试装。本地试装默认使用已有依赖。CI 增加 `--with-deps`，为附表技能单独创建环境并安装依赖，同时验证系统启动脚本、带空格的中文路径、按需安装、逐文件摘要、自检和演示。发行前另验双击启动、在干净环境自动准备依赖及[客户端行为](client-checks.md)。记录系统、Python 版本、ZIP 摘要、失败或未测项目。

所有技能已定档且三端验收通过后，针对验收原件执行 `python -B tools/bundle.py freeze dist/tmp/build`。该命令仅创建 `releases/<总版本>.json`，拒绝覆盖和同号改包。定档后将验收目录原样移至 `dist/bundles/<总版本>/`，核对 ZIP 摘要与定档记录一致。目标已存在时逐文件比对，不覆盖。保留 ZIP、SHA256SUMS 和清单的独立备份。发布时上传验收过的 ZIP 和 SHA256SUMS，构建和定档均不会自动创建 Git 标签或 GitHub Release。

## 选择版本

1. 在对应技能的 `VERSION` 中只写版本数字，例如 `1.0.1`。修复递增补丁号，向后兼容的新功能递增次版本，不兼容的更改递增主版本。更新该技能的 `CHANGELOG.md`。其他技能保留原号。
2. 新资源先核实[来源](assets.md)，逐项加入[公开文件清单](../tools/public-files.txt)。发行工具补入版本文件，核对许可证和名称。测试、定档清单、私人适配器和真实输入不进入发行包。
3. 查看各技能当前版本和某个项目与本地发行输入的文件差异。没有安装时 `installed` 为空。旧目录与新源码的差异可能同时包含定制和上游变更，须另与旧发行包比较。

```bash
python -B tools/distribute.py --version
python -B tools/distribute.py version figure-production
python -B tools/distribute.py status figure-production --project "/path/to/project"
```

## 独立构建

从仓库根目录运行。在开发环境中安装 [Python 依赖](../requirements-dev.txt)，另准备 [系统工具](../README.md#环境与项目偏好)。每次指定一个技能并使用空闲的新输出路径。例如，先试打包，再验收该包。

```bash
python -X utf8 -B -m unittest discover -s skills/figure-production/tests -v
python -B tools/distribute.py package --skill figure-production --output dist/tmp/check/figure-production
python -X utf8 -B tools/smoke_release.py dist/tmp/check/figure-production
```

涉及发行器或共享组件时，在仓库根执行 `python -X utf8 -B -m unittest discover -s . -v`。各套件使用独立解释器。重任务串行，Office 使用独立临时配置，每次处理一件。检查代表性输出，程序检查、目视验收、客户端触发分别记录。参见[客户端场景](client-checks.md)和[验收记录](validation.md)。

验收通过后对尚未定档的版本运行一次 `python -B tools/distribute.py freeze --skill figure-production`。记录与发行物分开保存。

| 位置 | 内容 |
|---|---|
| `skills/<名称>/releases/<版本>.json` | 该版本首次打包的 SHA-256 及包内逐文件摘要，随源码保留 |
| `dist/releases/<名称>/<版本>/` | 一个独立的 `.skill` 包和 `SHA256SUMS`，仅本机保存 |

再从实际发行目录运行 `tools/smoke_release.py`，核对首次包摘要、解压内容、自检和演示。用同一环境单独重打一次并比较包字节。换压缩库后 ZIP 摘要可能不同，交付仍选首次定档的原包。不要覆盖旧清单或旧包。已有定档记录时，重复 `freeze` 会拒绝写入。可用 `package` 在新目录复核，安装和打包均会拒绝同号异内容。

## 三个资料技能

`primer-blast`、`blastn`、`gdv` 各自携带 `scripts/shared/`。开发仓库中的共用代码位于 [shared/](../shared/)。开发入口使用当前共享源码，发行版和安装版使用自己包内的副本。成果协议、网站组件和技能版本独立管理，见[接口](../shared/INTERFACE.md)。

修改已有共享文件前，若某个已定档技能暂不采用改动，按其定档清单把原文件的原始字节存入 `shared/history/<文件的 SHA-256>`，同摘要只存一次。打包时按该技能清单校验并复用旧文件。缺少匹配副本时，同号异内容会被拒绝。采用新实现的技能递增自己的版本，再分别测试和定档。增删共享文件或变更接口时须逐项复核受影响的清单，未迁移的项目继续使用旧发行包。

v2.0.0 改为手动调用。公开版 1.0.0 可用总包更新，先检查本地改动。首次正式定档前的本地开发版 2.0.2 数值更高，总包安装器拒绝直接降级。保留原项目，在空白项目中独立试装候选版，核对定制、依赖及历史成果后再安排迁移。混装时用公开版 1.0.0 或正式版 2.0.0 入口运行 `doctor --json`，确认 `available`。既有标准成果可按协议只读复用。更早的 `blast-results`、`gdv-offline-evidence` 和旧站点保留原入口及清单，不能靠改名升级。

## 项目升级与回退

1. 经授权后，对比已安装目录、对应旧包和拟采用的新包，先保留完整旧目录、环境和额外配置。旧包同号多份时核对摘要与安装记录。
2. 在项目外的隔离位置先验新包和项目约定。通用修复回到源码。项目设置和专用程序放在项目管理的位置，由项目说明明确引用。旧的 `local-profile.md` 不会自动被新版加载。
3. 对确认可切换的单项执行 `python -B tools/distribute.py upgrade figure-production --project "/path/to/project" --require-version 1.0.0`，替换为实际名称和目标版本。安装器将旧目录移至项目 `.agents/own-skills-backups/`，不会自动合并定制。需要时用 `--with-deps` 单独准备依赖环境。
4. 重新打开会话，核查实际入口、自检、项目规则和代表性交付。回退时关闭会话，把新目录移出技能搜索路径，按备份记录还原旧目录及环境，重新检查入口与文件。勿将个人备份和环境加入公开仓库。

## 版本备份与恢复

Git 应保留源码、测试、公开示例、维护工具、CI、公共文档和各技能的定档清单。安装包由[公开文件清单](../tools/public-files.txt)和技能版本生成。Git 忽略规则只影响未跟踪文件，不能决定包内内容。

每次定档后，按技能名和版本在仓库外单独备份原始 `.skill`、同目录的 `SHA256SUMS` 和对应的版本 JSON。发行工具不会自动制作这份备份。恢复时先在空目录检查包摘要是否同时符合 `SHA256SUMS` 和源码中定档清单的 `package_sha256`，再核对解压文件与 `files_sha256`。出现差异时保留原件，查明原因后再安装。

项目迁移清单、机器路径和真实验收材料单独保存。根目录下的 `local/` 和 `dist/` 均被 Git 忽略，换机或清理工作区前应另行备份。共享源码时只选取复核过的文件，勿直接打包整个工作目录。
