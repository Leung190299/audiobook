#!/bin/bash
export LC_ALL=en_US.UTF-8 LANG=en_US.UTF-8
# relay_save.sh <thư mục cầu nối> <tên gốc, vd c01-001>: lưu bộ nhớ tạm làm câu trả lời.
D="$1"; N="$2"; HERE="$(dirname "$0")"
pbpaste | python3 "$HERE/relay_clean.py" > "$D/$N.reply.tmp"
if cmp -s <(pbpaste) "$D/$N.prompt.txt"; then echo "LỖI: bộ nhớ tạm vẫn là lời dặn, chưa chép được câu trả lời"; rm "$D/$N.reply.tmp"; exit 1; fi
mv "$D/$N.reply.tmp" "$D/$N.reply.txt"
echo "ĐÃ LƯU $N: $(wc -w < "$D/$N.reply.txt" | tr -d ' ') từ"
python3 - "$D/$N.reply.txt" <<'P'
import sys; t=open(sys.argv[1],encoding='utf-8').read(); print(t[:160].replace('\n',' ')); print('...'); print(t[-160:].replace('\n',' '))
P
