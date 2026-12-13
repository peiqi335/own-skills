"""在解压后的 Own Skills 总包中安装、检查、更新或回退技能。"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import venv

ROOT = Path(__file__).resolve().parent
CLIENTS = {"codex": ".agents", "opencode": ".opencode", "antigravity": ".agents"}
ACTIONS = ("install", "install", "status", "update", "doctor", "rollback")
ERRORS = (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError)


def safe(path):
    reparse = (os.name == "nt" and path.exists()
               and path.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT)
    if path.is_symlink() or reparse or path.resolve() != path:
        raise ValueError(f"不使用链接或重定向目录 {path}")
    return path


def version_key(version):
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
        raise ValueError(f"需要正式版本号，收到 {version}")
    return tuple(map(int, version.split(".")))


def load_manifest():
    path = ROOT / "manifest.json"
    if not path.is_file():
        raise ValueError("请解压完整发行包，再运行包内的 install.py。")
    data = json.loads(path.read_text(encoding="utf-8"))
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+(?:-[A-Za-z0-9.-]+)?", data["version"]):
        raise ValueError("无效的总包版本")
    if data["version"] != (ROOT / "VERSION").read_text(encoding="utf-8").strip():
        raise ValueError("总包版本与清单不一致")
    if not isinstance(data["skills"], dict) or not data["skills"]:
        raise ValueError("技能清单为空或格式错误")
    for name, entry in data["skills"].items():
        if not re.fullmatch("[a-z0-9][a-z0-9-]*", name) or not isinstance(entry["files"], dict):
            raise ValueError(f"无效技能清单 {name}")
        version_key(entry["version"])
    return data


def scan(folder):
    """Hash existing members rather than using manifest keys as filesystem paths."""
    safe(folder)
    if not folder.is_dir():
        raise ValueError(f"未找到技能目录 {folder}")
    files = {}
    for item in folder.rglob("*"):
        safe(item)
        rel = item.relative_to(folder)
        if item.is_dir() or "__pycache__" in rel.parts:
            continue
        if not item.is_file():
            raise ValueError(f"无效文件 {item}")
        files[rel.as_posix()] = hashlib.sha256(item.read_bytes()).hexdigest()
    return files


def describe(folder, name):
    files = scan(folder)
    if "SKILL.md" not in files or not re.search(
            rf"^name:\s*{re.escape(name)}\s*$", (folder / "SKILL.md").read_text(encoding="utf-8"), re.M):
        raise ValueError(f"技能名称不符，保留原目录 {folder}")
    version = (folder / "VERSION").read_text(encoding="utf-8").strip() if "VERSION" in files else "未知"
    return {"version": version, "files": files}


def doctor(folder, python):
    print(f"自检 {folder.name} · {python}", flush=True)
    try:
        subprocess.run([str(python), "-X", "utf8", "-B", str(folder / "scripts/run.py"), "doctor"],
                       cwd=folder, check=True)
    except subprocess.CalledProcessError:
        if folder.name in ("gel-annotation", "gdv"):
            print("若缺少中文字体，请安装 Noto Sans CJK SC 常规和粗体并重启客户端。", file=sys.stderr)
        if folder.name == "gdv":
            print("若缺少 Cairo，请按安装包 README 安装系统库。Windows 需配置匹配的 DLL，"
                  "macOS 可用 Homebrew 安装 cairo 和 fontconfig。", file=sys.stderr)
        raise


def interpreter(env):
    return env / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def check_installed(folder, version, no_deps):
    home = safe(folder.parent.parent / "own-skills-env")
    if not no_deps and (folder / "requirements.txt").is_file():
        for ready in sorted(home.glob(f"{folder.name}-*/READY"), reverse=True):
            if (safe(ready).read_text(encoding="utf-8").splitlines() == [folder.name, version]
                    and interpreter(ready.parent).is_file()):
                return doctor(folder, interpreter(ready.parent))
    doctor(folder, sys.executable)


def prepare(stage, entry, no_deps):
    requirements = stage / "requirements.txt"
    if no_deps or not requirements.is_file():
        return doctor(stage, sys.executable)
    home = safe(stage.parent.parent / "own-skills-env")
    home.mkdir(exist_ok=True)
    env = Path(tempfile.mkdtemp(prefix=f"{stage.name}-{entry['version']}-{time.time_ns()}-", dir=home))
    try:
        venv.EnvBuilder(with_pip=True).create(env)
        python = interpreter(env)
        subprocess.run([str(python), "-m", "pip", "install", "-r", str(requirements)], check=True)
        doctor(stage, python)
        (env / "READY").write_text(f"{stage.name}\n{entry['version']}\n", encoding="utf-8")
        return env
    except BaseException:
        print("请检查 Python 的 venv、pip 和软件包索引连接，并按上方诊断补齐系统依赖后重试。",
              file=sys.stderr)
        shutil.rmtree(env, ignore_errors=True)
        raise


def replace(target, incoming, store, receipt, rollback, installed):
    """Move whole directories. Persist the previous receipt with the backup."""
    store.mkdir(parents=True, exist_ok=True)
    current = safe(store / "current.json")
    if target.exists() != bool(installed) or (installed and describe(target, target.name) != installed):
        raise ValueError("准备期间目标有变动，已停止替换")
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=store, delete=False) as pending:
        json.dump(receipt, pending, ensure_ascii=False)
    pending = Path(pending.name)
    backup = None
    try:
        if installed:
            kind = "restored" if rollback else "update"
            backup = Path(tempfile.mkdtemp(prefix=f"{kind}-{time.time_ns()}-", dir=store))
            if current.exists():
                shutil.copyfile(current, backup / "receipt.json")
            target.rename(backup / target.name)
            print(f"已备份 {backup / target.name}")
        if target.exists() or target.is_symlink():
            raise FileExistsError(target)
        incoming.rename(target)
        try:
            pending.replace(current)
        except BaseException:
            target.rename(incoming)
            raise
    except BaseException:
        if backup and (backup / target.name).is_dir() and not target.exists() and not target.is_symlink():
            (backup / target.name).rename(target)
        raise
    finally:
        pending.unlink(missing_ok=True)


def manage(args, base, name, entry):
    target = safe(base / name)
    store = safe(base.parent / "own-skills-backups" / base.name / name)
    record = safe(store / "current.json")
    installed = describe(target, name) if target.exists() else None
    known = json.loads(record.read_text(encoding="utf-8")) if record.is_file() else None
    expected = {"files": entry["files"], "version": entry["version"]}
    modified = installed and installed != expected and installed != known
    action = args.action
    if action == "status":
        current = installed["version"] if installed else "未安装"
        print(f"{name} · 本地 {current} · 总包提供 {entry['version']}" +
              (" · 本地有改动或缺少原版记录" if modified else ""))
        return
    if action == "install" and installed:
        raise ValueError(f"已有同名技能，保留原目录 {target}。升级请选 update。")
    if action != "install" and not installed:
        raise ValueError(f"尚未安装 {name}")
    if action == "doctor":
        return check_installed(target, installed["version"], args.no_deps)
    if action == "update":
        if installed == expected:
            print(f"{name} 已是总包提供的版本，跳过")
            return
        if version_key(installed["version"]) > version_key(entry["version"]):
            raise ValueError("禁止用较旧总包降级，请使用 rollback 恢复备份")
    if modified and not args.allow_modified:
        print(f"{name} 本地有改动或缺少原版记录。继续将先完整备份，再替换。")
        if not args.interactive or input("仅继续此项？[y/N] ").strip().lower() != "y":
            raise ValueError("已保留本地版本。确认替换可加 --allow-modified")
    if action == "rollback":
        for backup in sorted(store.glob("update-*"), reverse=True):
            previous = safe(backup / name)
            if not previous.is_dir():
                continue
            prior = describe(previous, name)
            old_record = safe(backup / "receipt.json")
            receipt = json.loads(old_record.read_text(encoding="utf-8")) if old_record.is_file() else None
            replace(target, previous, store, receipt, True, installed)
            print(f"已恢复 {name} {prior['version']}。可用 doctor 检查恢复后的环境。")
            return
        raise ValueError(f"{name} 没有可回退的升级备份")
    source = safe(ROOT / "skills" / name)
    if describe(source, name) != expected:
        raise ValueError(f"发行包文件或版本与清单不符 {name}")
    base.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=base.parent, prefix=".install-") as temp:
        stage = Path(temp) / name
        for rel in expected["files"]:
            dest = stage / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source / rel, dest)
        if describe(stage, name) != expected:
            raise ValueError(f"复制后摘要不符 {name}")
        env = prepare(stage, entry, args.no_deps)
        try:
            replace(target, stage, store, expected, False, installed)
        except BaseException:
            if env and stage.exists():
                shutil.rmtree(env, ignore_errors=True)
            raise
    print(f"已安装 {name} {entry['version']} 到 {target}")


def choose(prompt, choices):
    answer = input(prompt).strip()
    if not answer.isdigit() or not 1 <= int(answer) <= len(choices):
        raise ValueError("请输入菜单中的编号")
    return choices[int(answer) - 1]


def interactive(args, names):
    print("1 安装全部   2 选择安装   3 查看版本   4 更新   5 环境自检   6 回退")
    number = choose("请选择操作编号 ", range(1, 7))
    args.action = ACTIONS[number - 1]
    if number not in (1, 3):
        for i, name in enumerate(names, 1):
            print(f"{i}  {name}")
        answer = input("技能编号（多个用逗号分隔，输入 all 全选） ").strip()
        if answer.lower() != "all":
            indices = re.split(r"[,，\s]+", answer)
            if not all(i.isdigit() and 1 <= int(i) <= len(names) for i in indices):
                raise ValueError("技能编号无效")
            args.skill = [names[int(i) - 1] for i in indices]
    args.client = choose("客户端  1 Codex  2 OpenCode  3 Antigravity  4 自定义技能目录\n请选择编号 ",
                         [*CLIENTS, "custom"])
    custom = args.client == "custom"
    path = input("技能目录路径 " if custom else "已有项目的根目录路径 ").strip().strip('"')
    if not path:
        raise ValueError("路径不能为空")
    if custom:
        args.skills_dir = Path(path)
    else:
        args.project = Path(path)


def main():
    if sys.version_info < (3, 10):
        raise ValueError("请安装 Python 3.10 或更高版本")
    data = load_manifest()
    skills = data["skills"]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=sorted(set(ACTIONS)), nargs="?")
    dest = parser.add_mutually_exclusive_group()
    dest.add_argument("--project", type=Path, help="已有项目根目录")
    dest.add_argument("--skills-dir", type=Path, help="直接指定技能的父目录")
    parser.add_argument("--client", choices=CLIENTS, default="codex")
    parser.add_argument("--skill", choices=skills, action="append", help="可重复指定")
    parser.add_argument("--no-deps", action="store_true", help="直接用当前 Python 自检，不安装依赖")
    parser.add_argument("--allow-modified", action="store_true", help="允许备份后替换本地修改")
    args = parser.parse_args()
    print(f"Own Skills v{data['version']} · {sys.platform}")
    args.interactive = len(sys.argv) == 1
    if args.interactive:
        interactive(args, list(skills))
    if not args.action or not (args.project or args.skills_dir):
        parser.error("请指定操作和 --project 或 --skills-dir，或无参数进入交互菜单")
    if args.project:
        project = args.project.expanduser().resolve(strict=True)
        if not project.is_dir():
            raise ValueError("请选择已有的项目目录")
        base = safe(project / CLIENTS[args.client] / "skills")
    else:
        path = args.skills_dir.expanduser().absolute()
        base = safe(path.parent.resolve(strict=True) / path.name)
    if ROOT in base.parents or base in ROOT.parents or base == ROOT:
        raise ValueError("请将技能安装到发行包以外的独立目录")
    names = list(dict.fromkeys(args.skill or skills))
    if not args.skill and args.action not in ("install", "status"):
        names = [name for name in names if (base / name).exists()]
    if not names:
        raise ValueError("未找到已安装的技能")
    print(f"目标 {base}\n技能 {', '.join(names)}", flush=True)
    if args.interactive and args.action in ("install", "update", "rollback"):
        if args.action != "rollback":
            print("需要依赖时会在独立环境中联网安装 Python 包。")
        if input("确认执行？[y/N] ").strip().lower() != "y":
            print("已取消")
            return 0
    failures = []
    for name in names:
        try:
            manage(args, base, name, skills[name])
        except ERRORS as error:
            failures.append(name)
            print(f"{name} 操作失败 · {error}", file=sys.stderr)
    if failures:
        print(f"失败 {', '.join(failures)}。请查看上方诊断后单独重试。", file=sys.stderr)
    elif args.action in ("install", "update", "rollback"):
        print("已完成。请在客户端打开新会话。")
    return int(bool(failures))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except ERRORS + (EOFError, KeyboardInterrupt) as exc:
        sys.exit(f"安装器已停止 · {exc}")
