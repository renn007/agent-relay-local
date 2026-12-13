#!/bin/zsh -f
cd "${0:A:h}" || exit 1
/usr/bin/env python3 -I -B -X utf8 demo.py --zh
result=$?
print
read -r '?按回车键结束演示。'
exit "$result"
