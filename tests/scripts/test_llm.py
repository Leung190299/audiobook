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
