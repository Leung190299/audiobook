"""Gỡ ký tự thoát Markdown mà nút Sao chép của ChatGPT thêm vào (\\_ \\[ &#x20; dấu \\ cuối dòng)."""
import html, re, sys
t = sys.stdin.read()
t = html.unescape(t).replace(" ", " ")
t = re.sub(r"\\\n", "\n", t)
t = re.sub(r"\\([\\`*_{}\[\]()#+\-.!|<>~=\"'])", lambda m: m.group(1) if m.group(1) not in "\"\\" else m.group(0), t)
sys.stdout.write(t)
