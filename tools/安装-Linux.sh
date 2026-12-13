#!/bin/sh
if command -v python3 >/dev/null 2>&1; then
    python3 -X utf8 -B "$(dirname "$0")/install.py" "$@"
    result=$?
else
    echo "请先安装 Python 3.10 或更高版本。"
    result=1
fi
if [ "$#" -eq 0 ] && [ -t 0 ]; then
    printf '按回车键退出…'
    read -r answer
fi
exit "$result"
