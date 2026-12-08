#!/bin/bash
export LC_ALL=en_US.UTF-8 LANG=en_US.UTF-8
# relay_next.sh <thư mục cầu nối> <pid tiến trình chính>: chờ lời dặn chưa có trả lời, chép vào bộ nhớ tạm.
D="$1"; PID="$2"
for i in $(seq 1 360); do
  for p in "$D"/*.prompt.txt; do
    [ -e "$p" ] || continue
    r="${p%.prompt.txt}.reply.txt"
    if [ ! -s "$r" ]; then
      pbcopy < "$p"
      echo "CHỜ: $(basename "$p") $(wc -w < "$p" | tr -d ' ') từ"
      head -c 300 "$p" | tr '\n' ' '; echo
      exit 0
    fi
  done
  if ! kill -0 "$PID" 2>/dev/null; then echo "TIẾN TRÌNH CHÍNH ĐÃ DỪNG"; exit 0; fi
  sleep 5
done
echo "HẾT GIỜ CHỜ"
