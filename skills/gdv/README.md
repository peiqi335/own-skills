# gdv · 公开版本资料、轨道图册和离线证据图

> `$gdv` “我只知道这批研究对象，还没有保存轨道图。帮我整理需要取得的资料，资料齐了按默认版式做成证据图。”

将包中的 `gdv` 放入项目的 `.agents/skills/`，新开会话后手动调用。上例使用 Codex 语法，OpenCode V2 用 `@gdv`，Antigravity 用 `/gdv`。OpenCode V1 可在对话中明确要求使用 `gdv` 技能。部分客户端无法强制关闭自动调用。无需先导出图片、建目录或写配置。

## 从提出需求到打开结果

1. **说需求。** 告诉助手想展示哪些对象。已有分享页、版本编号或本地图件时可直接指出。本地材料齐全可跳过接下来的两步，全程离线。
2. **看清单，确认一次。** 助手列明已有和缺少的资料、访问平台、外发内容及数量、需要你操作的环节、预计成果和保存位置。即使涉及多个技能也只确认一次。若要扩大范围，助手会先说明变化、重新确认。
3. **接收资料。** 你同意后，程序可按明确版本编号取得公开组装摘要。助手可在平台允许时协助查看、保存官方视图，登录和验证由你本人完成。交接后告诉助手“已完成，继续”并指出可用的页面或导出位置。助手接着归档，先处理能完成的部分。
4. **查看成果。** 助手给出离线入口、完成数量、图件预览和仍缺的内容。资料齐全时可下载默认宽 1700 px 的严格证据图。

程序不自动重建在线视图，在线访问尚未进行真实联网验收。分享链接可能失效，当前视图可能与历史版本不同。归档时保留实际导出的图件与来源。只有版本摘要或 PDF 时可以先归档，不能替代严格证据图所需的 SVG 和完整来源。

| 你有什么 | 可以得到什么 |
|---|---|
| 一个或多个截图、静态 SVG | [普通图册](references/gallery.md)，含独立预览及 SVG、PDF、PNG 合图 |
| 官方 SVG 及完整、可追溯的资料 | [严格证据图](references/specification.md)，默认宽 1700 px，保留矢量轨道，输出 SVG、PDF、PNG 及来源记录 |
| 已有标准成果目录 | 可搬移的离线网站，不重新绘图 |

交接时如果第一份文件没保存完整，提供补交文件并说“这是刚才那份的完整文件，继续”即可。原文件保留，已确认可用的主文件不会被自动替换。不同对象的文件可以重名，只需说明各自对应谁。

## 依赖与初次运行

Python 3.10 及以上版本。纯原图归档和标准成果组站仅需标准库。绘图需要系统 Cairo 和[随包依赖](requirements.txt)。Linux 可用系统包管理器，macOS 可用 Homebrew，Windows 需让 Python 能加载架构匹配的 Cairo DLL。中文建议安装 Noto Sans CJK SC。可用 `--font` 指定字体，锁定字体摘要 `--font-sha256` 还需 Fontconfig 的 `fc-match`。

单独绘图和混合建站都会优先核对项目安装器登记的当前版本环境，随后检查当前 Python 和用户目录下已有的 own-skills 虚拟环境。程序不扫描资料目录寻找解释器，也不自动下载依赖。用 `doctor --json` 可查看实际解释器。没有可用环境时仍可归档原图和组装已有成果。

可以说“检查并演示 gdv”，或在技能目录内用独立 Python 环境运行。安装依赖可能访问软件包索引，需另获授权。以下检查与演示本身不联网。

```text
python scripts/run.py doctor
python scripts/run.py demo -o "../../../gdv-demo"
```

打开输出的 `index.html`。随包[合成示例](examples/synthetic/README.md)只含虚构标识和几何图形。缺少绘图依赖时，已有标准成果仍可直接组站。

## 处理自己的材料

从项目根目录按需选择以下独立命令。输出应在材料和技能目录之外，且尚不存在。

```text
python .agents/skills/gdv/scripts/run.py run "轨道图" --style compare -o "对照图"
python .agents/skills/gdv/scripts/run.py run "已有记录/spec.json" --mode check
python .agents/skills/gdv/scripts/run.py run "已有记录/spec.json" --mode strict -o "证据图"
python .agents/skills/gdv/scripts/run.py run "截图.png" --mode archive -o "原件归档"
python .agents/skills/gdv/scripts/run.py site "混合输入" -o "离线网站"
python .agents/skills/gdv/scripts/run.py assemble "图件成果" "检索成果" -o "综合网站"
```

严格图保留整个原始画布，底部留白也可能保留。红线标出窗口中心，窗口长度另列。图上找不到对应空轨道标题时，显示“仅登记为空”。合成资料沿用明确的示例标识。

严格图单次调宽可用 `--width 2000`。高级用法仍可通过 `--profile` 提供按[内置版式](assets/render_profile.json)修改的完整文件。无需个人配置目录。仅在 Linux 上可用 `--audit-linux` 增加运行库和字体文件摘要。

## 交付与复核

- 只读核查不更新登记。制作时助手按明确关系维护 `links.json`。多个版本并存时按本次依据选用，身份或版本变化先说明，不自动取最新文件。
- 双击 `index.html`，点击图件查看原尺寸 PNG。轨道来源、坐标及附注可在禁用脚本时展开。普通图册的合图下载包含同批所有图件。严格图按[成品核查](references/quality-standard.md)另看 PDF。图件生成成功不能证明生物学解释成立。
- 跨模块制作需安装相应技能。扫描默认跳过嵌套网站，已有成果请明确指定。含矩阵的网站可用 `site.json` 的 `matrix_groups` 中的 `href` 直达分区。
- 移动时携带整个网站目录。默认不附原始图件、清单和证据附件，图件及来源仍可能含研究内容。原图归档与网站分开保管，分享前核对权限。

技术说明见独立包的 `scripts/shared/INTERFACE.md`，源码仓库见根目录的 `shared/INTERFACE.md`。重要缺口在对话中说明，其他整理备注按需写入 `整理说明.txt`。
