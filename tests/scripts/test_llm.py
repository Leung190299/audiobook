# tests/scripts/test_llm.py
from types import SimpleNamespace

import pytest

from scripts import llm
from scripts.generator import _parse_json_response


class _Stream:
    def __init__(self, response):
        self._response = response

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def get_final_message(self):
        return self._response


def _fake_client(responses):
    calls = []

    def stream(**kwargs):
        calls.append({**kwargs, "messages": list(kwargs["messages"])})
        return _Stream(responses.pop(0))

    client = SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(stream=stream)))
    return client, calls


def _resp(text, stop="end_turn"):
    content = [SimpleNamespace(type="thinking", thinking=""), SimpleNamespace(type="text", text=text)]
    return SimpleNamespace(stop_reason=stop, content=content)


async def test_chat_giu_ca_hoi_thoai_va_khoi_suy_nghi():
    client, calls = _fake_client([_resp("dàn ý"), _resp("chương 1")])
    chat = llm.ClaudeChat(client, "claude-opus-5-5", "high")

    assert (await chat.send_message("viết dàn ý")).text == "dàn ý"
    assert (await chat.send_message("viết chương 1")).text == "chương 1"

    second = calls[1]["messages"]
    assert [m["role"] for m in second] == ["user", "assistant", "user"]
    assert any(b.type == "thinking" for b in second[1]["content"]), "giữ nguyên content, cả khối suy nghĩ"
    assert calls[0]["model"] == "claude-opus-5-5"
    assert calls[0]["output_config"] == {"effort": "high"}
    assert calls[0]["fallbacks"] == "default" and llm.FALLBACK_BETA in calls[0]["betas"]
    assert calls[0]["cache_control"] == {"type": "ephemeral"}


async def test_bi_tu_choi_thi_tra_rong_va_khong_giu_luot_do():
    client, calls = _fake_client([_resp("", stop="refusal"), _resp("chương 1")])
    chat = llm.ClaudeChat(client, "m", "high")

    assert (await chat.send_message("viết chương 1")).text == ""
    await chat.send_message("viết chương 1")
    assert [m["role"] for m in calls[1]["messages"]] == ["user"]


@pytest.mark.parametrize(
    ("env", "explicit", "expected"),
    [
        ({"ANTHROPIC_API_KEY": "k"}, None, "claude"),
        ({}, None, "gemini"),
        ({"ANTHROPIC_API_KEY": "k", "STORY_LLM": "gemini"}, None, "gemini"),
        ({"STORY_LLM": "gemini"}, "claude", "claude"),
    ],
)
def test_chon_mo_hinh(monkeypatch, env, explicit, expected):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("STORY_LLM", raising=False)
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    assert llm.resolve_provider(explicit) == expected


def test_ten_mo_hinh_sai_thi_bao_loi(monkeypatch):
    monkeypatch.setenv("STORY_LLM", "gpt")
    with pytest.raises(ValueError, match="STORY_LLM"):
        llm.resolve_provider()


def test_json_co_cau_dan_phia_truoc():
    raw = 'Đây là dàn ý:\n```json\n{"title": "A", "chapters": []}\n```'
    assert _parse_json_response(raw) == {"title": "A", "chapters": []}


def test_claude_doc_cham_hon_nen_it_tu_hon(monkeypatch):
    from scripts.prompts import full_chapter_words_range, full_words_range

    gemini = full_words_range()
    monkeypatch.setenv("STORY_LLM", "claude")
    claude = full_words_range()
    assert claude[0] < gemini[0] and claude[1] < gemini[1]
    # 17/11: 8 chương, khoảng từ phụ thuộc tốc độ đọc trong voice.yaml -> so theo công thức.
    assert full_chapter_words_range() == (round(claude[0] / 8, -1), round(claude[1] / 8, -1))


async def test_mat_mang_thi_cho_roi_thu_lai(monkeypatch):
    """12/10 09:00: máy vừa thức, mạng chưa lên -> timeout sau 17 giây, mất
    nguyên lượt dựng. Lỗi kết nối phải chờ rồi thử lại, không ném ngay."""
    import anthropic

    waits = []

    async def fake_sleep(s):
        waits.append(s)

    monkeypatch.setattr(llm.asyncio, "sleep", fake_sleep)
    outcomes = [anthropic.APITimeoutError(request=None), anthropic.APIConnectionError(request=None), _resp("dàn ý")]
    calls = []

    def stream(**kwargs):
        calls.append([m["role"] for m in kwargs["messages"]])
        out = outcomes.pop(0)
        if isinstance(out, Exception):
            raise out
        return _Stream(out)

    client = SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(stream=stream)))
    chat = llm.ClaudeChat(client, "m", "high")

    assert (await chat.send_message("viết dàn ý")).text == "dàn ý"
    assert len(waits) == 2 and waits[1] > waits[0]
    assert all(c == ["user"] for c in calls), "không nhân đôi lượt hỏi khi thử lại"


async def test_mat_mang_qua_lau_thi_bao_loi_va_khong_de_luot_treo(monkeypatch):
    import anthropic

    async def fake_sleep(s):
        pass

    monkeypatch.setattr(llm.asyncio, "sleep", fake_sleep)

    def stream(**kwargs):
        raise anthropic.APIConnectionError(request=None)

    client = SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(stream=stream)))
    chat = llm.ClaudeChat(client, "m", "high")
    with pytest.raises(anthropic.APIConnectionError):
        await chat.send_message("viết dàn ý")
    assert chat._messages == []


# --- cầu nối tệp (08/12/2026): viết truyện qua một khung chat ngoài, vd ChatGPT trên trình duyệt ---


def test_chon_cau_noi(monkeypatch):
    monkeypatch.setenv("STORY_LLM", "relay")
    assert llm.resolve_provider() == "relay"


async def test_cau_noi_ghi_loi_dan_ra_tep_va_cho_cau_tra_loi(tmp_path):
    import asyncio

    chat = llm.RelayClient(tmp_path, poll=0.01, timeout=5).start_chat()

    async def tra_loi():
        prompt = tmp_path / "c01-001.prompt.txt"
        while not prompt.exists():
            await asyncio.sleep(0.01)
        assert prompt.read_text(encoding="utf-8") == "Viết dàn ý."
        (tmp_path / "c01-001.reply.txt").write_text("  Dàn ý đây.\n", encoding="utf-8")

    reply, _ = await asyncio.gather(chat.send_message("Viết dàn ý."), tra_loi())
    assert reply.text == "Dàn ý đây."


async def test_cau_noi_danh_so_luot_va_moi_phien_chat_mot_tien_to(tmp_path):
    # Lời dặn đã nằm sẵn y nguyên thì câu trả lời có sẵn được dùng lại ngay.
    for name, prompt in (("c01-001", "x"), ("c01-002", "y"), ("c02-001", "z")):
        (tmp_path / f"{name}.prompt.txt").write_text(prompt, encoding="utf-8")
        (tmp_path / f"{name}.reply.txt").write_text(name, encoding="utf-8")
    client = llm.RelayClient(tmp_path, poll=0.01, timeout=1)
    a = client.start_chat()
    assert [(await a.send_message("x")).text, (await a.send_message("y")).text] == ["c01-001", "c01-002"]
    assert (await client.start_chat().send_message("z")).text == "c02-001"


async def test_cau_noi_chay_lai_thi_bo_cau_tra_loi_cu_neu_loi_dan_da_doi(tmp_path):
    # Chạy lại sau khi hỏng giữa chừng: lời dặn y nguyên thì dùng lại câu trả lời đã có,
    # lời dặn khác (vd hỏi lại vì chương lỗi) thì câu trả lời cũ không còn đúng.
    (tmp_path / "c01-001.prompt.txt").write_text("lời dặn cũ", encoding="utf-8")
    (tmp_path / "c01-001.reply.txt").write_text("trả lời cũ", encoding="utf-8")
    chat = llm.RelayClient(tmp_path, poll=0.01, timeout=0.05).start_chat()
    with pytest.raises(TimeoutError, match="c01-001"):
        await chat.send_message("lời dặn mới")
    assert not (tmp_path / "c01-001.reply.txt").exists()


async def test_cau_noi_qua_gio_thi_bao_ten_tep_dang_cho(tmp_path):
    chat = llm.RelayClient(tmp_path, poll=0.01, timeout=0.05).start_chat()
    with pytest.raises(TimeoutError, match="c01-001.reply.txt"):
        await chat.send_message("x")


async def test_make_client_cau_noi_doc_thu_muc_tu_bien_moi_truong(monkeypatch, tmp_path):
    monkeypatch.setenv("STORY_LLM_RELAY_DIR", str(tmp_path / "r"))
    client = await llm.make_client("relay")
    assert isinstance(client, llm.RelayClient) and (tmp_path / "r").is_dir()


async def test_cau_noi_hai_client_cung_thu_muc_khong_de_ten_tep_len_nhau(tmp_path, monkeypatch):
    # Stage 0 thử nhiều cụm, mỗi cụm một make_client: client thứ hai phải nối số phiên chat,
    # không ghi đè c01 của client trước (08/12: lời dặn cụm hai đè mất lời dặn cụm một).
    monkeypatch.setattr(llm, "_RELAY_CHATS", {})
    a = llm.RelayClient(tmp_path, poll=0.01, timeout=0.03)
    b = llm.RelayClient(tmp_path, poll=0.01, timeout=0.03)
    for client, stem in ((a, "c01-001"), (b, "c02-001")):
        with pytest.raises(TimeoutError, match=stem):
            await client.start_chat().send_message(stem)
    assert (tmp_path / "c01-001.prompt.txt").read_text(encoding="utf-8") == "c01-001"


# --- Claude Code không màn hình (14/12/2026): người dùng bảo "bạn hãy tự viết" ---
#
# Khóa API bị từ chối, Gemini viết thiếu chữ, cầu nối cần người ngồi dán. Lệnh `claude -p`
# chạy bằng gói thuê bao đã đăng nhập trên máy nên lượt tự động 09:00 vẫn có người viết.


def _claude_gia(tmp_path, body: str):
    """Lệnh claude giả: ghi lại tham số, stdin, biến môi trường của từng lượt gọi rồi chạy `body`."""
    import sys
    import textwrap

    log = tmp_path / "log"
    log.mkdir()
    script = tmp_path / "claude"
    script.write_text(
        f"#!{sys.executable}\n"
        "import json, os, sys\n"
        f"log = {str(log)!r}\n"
        "n = len([f for f in os.listdir(log) if f.startswith('args-')]) + 1\n"
        "args = sys.argv[1:]\n"
        "json.dump(args, open(f'{log}/args-{n}.json', 'w'))\n"
        "prompt = sys.stdin.read()\n"
        "open(f'{log}/stdin-{n}.txt', 'w', encoding='utf-8').write(prompt)\n"
        "json.dump(dict(os.environ, _CWD=os.getcwd()), open(f'{log}/env-{n}.json', 'w'))\n"
        "def tra(text, **extra):\n"
        "    print(json.dumps({'type': 'result', 'subtype': 'success', 'is_error': False, 'result': text, **extra}))\n"
        + textwrap.dedent(body),
        encoding="utf-8",
    )
    script.chmod(0o755)
    return script, log


def _args(log, n):
    import json

    return json.loads((log / f"args-{n}.json").read_text())


def test_chon_claude_cli(monkeypatch):
    monkeypatch.setenv("STORY_LLM", "claude-cli")
    assert llm.resolve_provider() == "claude-cli"
    assert "claude-cli" in llm.PROVIDERS


async def test_cli_luot_dau_mo_phien_luot_sau_noi_tiep_cung_phien(tmp_path):
    script, log = _claude_gia(tmp_path, "tra('trả lời ' + str(n))\n")
    chat = llm.ClaudeCliClient(binary=script, workdir=tmp_path / "w").start_chat()
    assert [(await chat.send_message("Viết dàn ý.")).text, (await chat.send_message("Viết chương một.")).text] == [
        "trả lời 1", "trả lời 2"]
    a, b = _args(log, 1), _args(log, 2)
    sid = a[a.index("--session-id") + 1]
    assert len(sid) == 36 and "--resume" not in a
    assert b[b.index("--resume") + 1] == sid and "--session-id" not in b
    # Lời dặn đi qua stdin: một chương kèm cả dàn ý dài hơn giới hạn dòng lệnh.
    assert (log / "stdin-2.txt").read_text(encoding="utf-8") == "Viết chương một."
    assert "Viết chương một." not in b


async def test_cli_chi_viet_khong_cong_cu_khong_hook_khong_mcp(tmp_path):
    script, log = _claude_gia(tmp_path, "tra('x')\n")
    await llm.ClaudeCliClient(binary=script, workdir=tmp_path / "w").start_chat().send_message("x")
    a = _args(log, 1)
    assert a[a.index("--tools") + 1] == ""          # không Bash, không sửa tệp
    assert a[a.index("--setting-sources") + 1] == ""  # không hook, không plugin của máy
    assert "--strict-mcp-config" in a and "--disable-slash-commands" in a
    assert a[a.index("--output-format") + 1] == "json" and "-p" in a
    assert "viết truyện" in a[a.index("--system-prompt") + 1]


async def test_cli_bo_khoa_api_de_dung_goi_thue_bao(tmp_path, monkeypatch):
    # .env còn ANTHROPIC_API_KEY đã bị từ chối (401): để lọt xuống là claude dùng khóa hỏng đó.
    import json
    import os

    monkeypatch.setenv("ANTHROPIC_API_KEY", "khoa-hong")
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "the-hong")
    script, log = _claude_gia(tmp_path, "tra('x')\n")
    await llm.ClaudeCliClient(binary=script, workdir=tmp_path / "w").start_chat().send_message("x")
    env = json.loads((log / "env-1.json").read_text())
    assert "ANTHROPIC_API_KEY" not in env and "ANTHROPIC_AUTH_TOKEN" not in env
    # Chạy trong thư mục riêng: không dính CLAUDE.md hay bộ nhớ của dự án nào.
    assert os.path.realpath(env["_CWD"]) == os.path.realpath(tmp_path / "w")


async def test_cli_moi_phien_chat_mot_session_rieng(tmp_path):
    script, log = _claude_gia(tmp_path, "tra('x')\n")
    client = llm.ClaudeCliClient(binary=script, workdir=tmp_path / "w")
    await client.start_chat().send_message("a")
    await client.start_chat().send_message("b")
    a, b = _args(log, 1), _args(log, 2)
    assert a[a.index("--session-id") + 1] != b[b.index("--session-id") + 1]


async def test_cli_chon_mo_hinh_va_muc_suy_nghi_qua_bien(tmp_path, monkeypatch):
    script, log = _claude_gia(tmp_path, "tra('x')\n")
    await llm.ClaudeCliClient(binary=script, workdir=tmp_path / "w").start_chat().send_message("x")
    assert "--model" not in _args(log, 1) and "--effort" not in _args(log, 1)   # mặc định theo máy
    monkeypatch.setenv("STORY_LLM_CLI_MODEL", "opus")
    monkeypatch.setenv("STORY_LLM_CLI_EFFORT", "high")
    await llm.ClaudeCliClient(binary=script, workdir=tmp_path / "w").start_chat().send_message("x")
    a = _args(log, 2)
    assert a[a.index("--model") + 1] == "opus" and a[a.index("--effort") + 1] == "high"


async def test_cli_hong_luot_dau_thi_thu_lai_bang_session_moi(tmp_path, monkeypatch):
    # 09:00 máy vừa thức, mạng chưa lên: lượt đầu hỏng. Thử lại phải đổi session id,
    # vì claude từ chối dùng lại một id đã ghi dở.
    monkeypatch.setattr(llm, "NETWORK_RETRY_DELAYS", (0, 0))
    script, log = _claude_gia(
        tmp_path, "if n == 1:\n    sys.stderr.write('API Error: Connection error')\n    sys.exit(1)\ntra('ổn')\n")
    chat = llm.ClaudeCliClient(binary=script, workdir=tmp_path / "w").start_chat()
    assert (await chat.send_message("x")).text == "ổn"
    a, b = _args(log, 1), _args(log, 2)
    assert a[a.index("--session-id") + 1] != b[b.index("--session-id") + 1]
    assert (await chat.send_message("y")).text == "ổn"
    c = _args(log, 3)
    assert c[c.index("--resume") + 1] == b[b.index("--session-id") + 1]


async def test_cli_hong_mai_thi_bao_loi_kem_loi_nhan_cua_claude(tmp_path, monkeypatch):
    monkeypatch.setattr(llm, "NETWORK_RETRY_DELAYS", (0,))
    script, _ = _claude_gia(tmp_path, "sys.stderr.write('Not logged in')\nsys.exit(1)\n")
    chat = llm.ClaudeCliClient(binary=script, workdir=tmp_path / "w").start_chat()
    with pytest.raises(RuntimeError, match="Not logged in"):
        await chat.send_message("x")


async def test_cli_bao_is_error_thi_coi_la_hong(tmp_path, monkeypatch):
    # Hết hạn mức gói thuê bao: claude thoát mã 0 nhưng JSON ghi is_error.
    monkeypatch.setattr(llm, "NETWORK_RETRY_DELAYS", ())
    script, _ = _claude_gia(
        tmp_path, "print(json.dumps({'type': 'result', 'is_error': True, 'result': 'Usage limit reached'}))\n")
    with pytest.raises(RuntimeError, match="Usage limit reached"):
        await llm.ClaudeCliClient(binary=script, workdir=tmp_path / "w").start_chat().send_message("x")


async def test_cli_qua_gio_thi_dung_tien_trinh_va_bao(tmp_path, monkeypatch):
    monkeypatch.setattr(llm, "NETWORK_RETRY_DELAYS", ())
    script, _ = _claude_gia(tmp_path, "import time\ntime.sleep(30)\n")
    chat = llm.ClaudeCliClient(binary=script, workdir=tmp_path / "w", timeout=0.3).start_chat()
    with pytest.raises(RuntimeError, match="quá 0.3"):
        await chat.send_message("x")


async def test_make_client_cli_khong_thay_lenh_claude_thi_bao_ro(monkeypatch, tmp_path):
    monkeypatch.setenv("STORY_LLM_CLI_BIN", str(tmp_path / "khong-co"))
    with pytest.raises(RuntimeError, match="không thấy lệnh claude"):
        await llm.make_client("claude-cli")


async def test_make_client_cli_dung_lenh_va_thu_muc_tu_bien(monkeypatch, tmp_path):
    script, _ = _claude_gia(tmp_path, "tra('x')\n")
    monkeypatch.setenv("STORY_LLM_CLI_BIN", str(script))
    monkeypatch.setenv("STORY_LLM_CLI_DIR", str(tmp_path / "phien"))
    client = await llm.make_client("claude-cli")
    assert isinstance(client, llm.ClaudeCliClient) and (tmp_path / "phien").is_dir()


def test_claude_cli_cung_van_phong_claude_nen_cung_chi_tieu_so_tu(monkeypatch):
    # Cùng một mô hình viết: thoại nhiều, đọc chậm hơn. Chỉ tiêu số từ phải như STORY_LLM=claude.
    from scripts import prompts

    monkeypatch.setenv("STORY_LLM", "claude")
    api = prompts.full_words_range()
    monkeypatch.setenv("STORY_LLM", "claude-cli")
    assert prompts.full_words_range() == api
    monkeypatch.setenv("STORY_LLM", "gemini")
    assert prompts.full_words_range() != api


async def test_cli_qua_gio_thi_khong_thu_lai(tmp_path, monkeypatch):
    # Lỗi mạng thì thử lại; treo nửa giờ mà thử lại năm lần là mất cả buổi dựng.
    monkeypatch.setattr(llm, "NETWORK_RETRY_DELAYS", (0, 0))
    script, log = _claude_gia(tmp_path, "import time\ntime.sleep(30)\n")
    chat = llm.ClaudeCliClient(binary=script, workdir=tmp_path / "w", timeout=0.3).start_chat()
    with pytest.raises(RuntimeError, match="quá 0.3"):
        await chat.send_message("x")
    assert len(list(log.glob("args-*.json"))) == 1
