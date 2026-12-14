# scripts/llm.py
"""Chọn mô hình viết truyện cho stage 1: Claude API hoặc Gemini (cookie web).

    STORY_LLM=claude   # Claude API, cần ANTHROPIC_API_KEY trong .env
    STORY_LLM=gemini   # Gemini web, cần cookie SECURE_1PSID / SECURE_1PSIDTS
    STORY_LLM=relay    # cầu nối tệp: người (hoặc một phiên Claude lái trình duyệt) dán
                       # từng lời dặn vào một khung chat ngoài, vd ChatGPT, rồi lưu câu trả lời
    STORY_LLM=claude-cli  # Claude Code không màn hình (`claude -p`), chạy bằng gói thuê bao
                          # đã đăng nhập trên máy: không cần khóa API, không cần cookie

Không đặt STORY_LLM thì có ANTHROPIC_API_KEY là dùng Claude, không thì Gemini.
`scripts.cli --llm` ghi đè cả hai.

scripts/generator.py chỉ cần một "phiên chat" có `await send_message(text)`
trả về vật có `.text` -- đúng giao diện chat của gemini_webapi. ClaudeChat bắt
chước giao diện đó nên generator không phải biết đang nói với ai: dàn ý, từng
chương, lượt short_beats đều hỏi trong CÙNG một hội thoại để chương sau nhớ
chương trước.
"""

from __future__ import annotations

import asyncio
import json
import os
import shutil
import time
import uuid
from dataclasses import dataclass
from pathlib import Path

import anthropic

CLAUDE = "claude"
GEMINI = "gemini"
RELAY = "relay"
CLAUDE_CLI = "claude-cli"
PROVIDERS = (CLAUDE, GEMINI, RELAY, CLAUDE_CLI)
# Cùng một mô hình viết nên cùng văn phong (thoại nhiều, đọc chậm hơn Gemini):
# scripts/prompts.py quy phút ra số từ theo nhóm này.
CLAUDE_FAMILY = (CLAUDE, CLAUDE_CLI)

DEFAULT_CLAUDE_MODEL = "claude-opus-5-5"
# Opus 5.5 mặc định effort "medium"; truyện dài 15 chương cần giữ mạch nhân vật
# và giọng kể nhất quán, nên viết ở "high". STORY_LLM_EFFORT để hạ khi muốn rẻ.
DEFAULT_CLAUDE_EFFORT = "high"
# Một chương ~1.500-2.500 chữ tiếng Việt cộng phần suy nghĩ; stream nên đặt
# trần rộng không lo timeout, chương cụt vì chạm trần còn tệ hơn tốn token.
MAX_TOKENS = 32000
# Khi Opus từ chối (bộ lọc an toàn bắt nhầm truyện gia đình có cãi vã), API tự
# chạy lại trên mô hình dự phòng trong cùng lượt gọi thay vì trả về rỗng.
FALLBACK_BETA = "server-side-fallback-2026-07-01"
# Chờ (giây) trước mỗi lần thử lại khi mất kết nối / API quá tải. 12/10 09:00:
# máy vừa thức theo lịch, mạng chưa lên, SDK thử lại 2 lần trong 17 giây rồi
# bỏ -- mất nguyên lượt dựng. Tổng ~7 phút đủ cho Wi-Fi kết nối lại.
NETWORK_RETRY_DELAYS = (15, 30, 60, 120, 180)
_RETRYABLE = (anthropic.APIConnectionError, anthropic.InternalServerError, anthropic.RateLimitError)


def resolve_provider(explicit: str | None = None) -> str:
    choice = (explicit or os.getenv("STORY_LLM") or "").strip().lower()
    if not choice:
        return CLAUDE if os.getenv("ANTHROPIC_API_KEY") else GEMINI
    if choice not in PROVIDERS:
        raise ValueError(f"STORY_LLM={choice!r} không hợp lệ; chọn một trong {PROVIDERS}")
    return choice


@dataclass
class Reply:
    text: str


class ClaudeChat:
    """Một hội thoại nhiều lượt với Claude, giao diện như chat của gemini_webapi."""

    def __init__(self, client: anthropic.AsyncAnthropic, model: str, effort: str):
        self._client = client
        self._model = model
        self._effort = effort
        self._messages: list[dict] = []

    async def send_message(self, text: str) -> Reply:
        self._messages.append({"role": "user", "content": text})
        for attempt in range(len(NETWORK_RETRY_DELAYS) + 1):
            try:
                response = await self._ask()
                break
            except _RETRYABLE as exc:
                if attempt == len(NETWORK_RETRY_DELAYS):
                    # Bỏ lượt hỏi treo để hội thoại vẫn hợp lệ nếu ai gọi tiếp.
                    self._messages.pop()
                    raise
                delay = NETWORK_RETRY_DELAYS[attempt]
                print(f"Claude lỗi kết nối ({type(exc).__name__}), thử lại sau {delay}s...", flush=True)
                await asyncio.sleep(delay)

        if response.stop_reason == "refusal":
            # Không giữ lượt bị từ chối trong lịch sử: generator sẽ hỏi lại, và
            # hỏi lại trên nền một lượt từ chối thì dễ bị từ chối tiếp.
            self._messages.pop()
            return Reply("")
        # Giữ NGUYÊN content (cả khối suy nghĩ) chứ không chỉ chữ: Opus 5.5 đọc
        # lại suy nghĩ của chính nó ở lượt sau, và lịch sử phải chỉ nối thêm.
        self._messages.append({"role": "assistant", "content": response.content})
        return Reply("".join(b.text for b in response.content if b.type == "text"))

    async def _ask(self):
        async with self._client.beta.messages.stream(
            model=self._model,
            max_tokens=MAX_TOKENS,
            messages=self._messages,
            output_config={"effort": self._effort},
            # Mỗi lượt gửi lại cả hội thoại (dàn ý + các chương đã viết): cache
            # phần đầu để chương 15 không trả tiền đọc lại 14 chương trước.
            cache_control={"type": "ephemeral"},
            betas=[FALLBACK_BETA],
            fallbacks="default",
        ) as stream:
            return await stream.get_final_message()


class ClaudeClient:
    def __init__(self, model: str | None = None, effort: str | None = None):
        self._client = anthropic.AsyncAnthropic()
        self._model = model or os.getenv("STORY_LLM_MODEL") or DEFAULT_CLAUDE_MODEL
        self._effort = effort or os.getenv("STORY_LLM_EFFORT") or DEFAULT_CLAUDE_EFFORT

    def start_chat(self) -> ClaudeChat:
        return ClaudeChat(self._client, self._model, self._effort)


# --- Cầu nối tệp (08/12/2026) -------------------------------------------------
#
# Cookie Gemini hết hạn và khóa Claude bị từ chối cùng lúc; người dùng bảo viết truyện
# bằng ChatGPT trên trình duyệt. Trình duyệt không gọi được từ mã, nên cầu nối chỉ làm
# việc của một ống dẫn: ghi lời dặn ra `cNN-MMM.prompt.txt` rồi chờ `cNN-MMM.reply.txt`.
# Ai dán hộ (người, hay một phiên Claude lái Chrome) không quan trọng; mọi bước kiểm của
# generator (JSON, độ dài, hỏi lại, short_beats) vẫn chạy y như với Gemini.
# cNN = phiên chat thứ NN của lượt chạy (mỗi phiên là MỘT cuộc trò chuyện mới ở khung
# chat ngoài), MMM = lượt hỏi thứ MMM trong phiên đó.
RELAY_DIR_ENV = "STORY_LLM_RELAY_DIR"
DEFAULT_RELAY_DIR = Path(__file__).resolve().parent.parent / "output" / "relay"
RELAY_POLL_SECONDS = 2.0
RELAY_TIMEOUT_SECONDS = 3600.0
# Số phiên chat đã mở theo thư mục, chung cho mọi RelayClient trong tiến trình: stage 0
# gọi make_client một lần cho mỗi cụm từ khóa, client sau phải nối số chứ không đè c01.
_RELAY_CHATS: dict[str, int] = {}


class RelayChat:
    def __init__(self, directory: Path, chat_number: int, poll: float, timeout: float):
        self._dir = directory
        self._prefix = f"c{chat_number:02d}"
        self._poll = poll
        self._timeout = timeout
        self._turn = 0

    async def send_message(self, text: str) -> Reply:
        self._turn += 1
        stem = f"{self._prefix}-{self._turn:03d}"
        prompt_path = self._dir / f"{stem}.prompt.txt"
        reply_path = self._dir / f"{stem}.reply.txt"
        # Chạy lại sau khi hỏng giữa chừng: lời dặn y nguyên thì dùng lại câu trả lời đã có.
        same = prompt_path.exists() and prompt_path.read_text(encoding="utf-8") == text
        if not same:
            reply_path.unlink(missing_ok=True)
            prompt_path.write_text(text, encoding="utf-8")
            print(f"CẦU NỐI: chờ trả lời cho {prompt_path}", flush=True)
        deadline = time.monotonic() + self._timeout
        while True:
            if reply_path.exists():
                reply = reply_path.read_text(encoding="utf-8").strip()
                if reply:
                    return Reply(reply)
            if time.monotonic() >= deadline:
                raise TimeoutError(f"Cầu nối: quá {self._timeout:.0f}s chưa thấy {reply_path}")
            await asyncio.sleep(self._poll)


class RelayClient:
    def __init__(self, directory: Path | str, poll: float = RELAY_POLL_SECONDS,
                 timeout: float = RELAY_TIMEOUT_SECONDS):
        self._dir = Path(directory)
        self._dir.mkdir(parents=True, exist_ok=True)
        self._poll = poll
        self._timeout = timeout
        self._key = str(self._dir.resolve())

    def start_chat(self) -> RelayChat:
        _RELAY_CHATS[self._key] = _RELAY_CHATS.get(self._key, 0) + 1
        return RelayChat(self._dir, _RELAY_CHATS[self._key], self._poll, self._timeout)


# --- Claude Code không màn hình (14/12/2026) -----------------------------------
#
# Khóa API bị từ chối (401), Gemini viết thiếu chữ (13/12: 4293 từ, cần từ 5225), cầu nối
# thì phải có người ngồi dán. Người dùng bảo "bạn hãy tự viết": lệnh `claude -p` dùng gói
# thuê bao đã đăng nhập sẵn trên máy (như scripts/director.sh), nên lượt tự động 09:00 vẫn
# có người viết. Mỗi phiên chat là MỘT session của Claude Code: lượt đầu đặt --session-id,
# các lượt sau --resume đúng id đó để chương sau nhớ dàn ý và các chương trước.
CLI_BIN_ENV = "STORY_LLM_CLI_BIN"
CLI_DIR_ENV = "STORY_LLM_CLI_DIR"
CLI_MODEL_ENV = "STORY_LLM_CLI_MODEL"      # không đặt: mô hình mặc định của Claude Code trên máy
CLI_EFFORT_ENV = "STORY_LLM_CLI_EFFORT"    # không đặt: mức mặc định của mô hình
# Thư mục riêng, ngoài mọi dự án: phiên viết không đọc CLAUDE.md hay bộ nhớ của dự án nào.
DEFAULT_CLI_DIR = Path.home() / ".cache" / "audiobook-claude-cli"
CLI_TIMEOUT_SECONDS = 1800.0   # một chương ở mức suy nghĩ cao mất vài phút; nửa giờ là treo
# Thay hẳn lời dặn hệ thống của Claude Code (vốn dành cho việc lập trình).
CLI_SYSTEM_PROMPT = (
    "Bạn là người viết truyện của một kênh truyện audio tiếng Việt. Việc của bạn gồm dàn ý, từng chương "
    "truyện, tiêu đề và mô tả, và khi được dặn thì cả bảng phân cảnh hay lời tả tranh bằng tiếng Anh cho "
    "khâu vẽ. Mỗi lượt bạn nhận một lời dặn và chỉ trả về đúng thứ được yêu cầu, đúng định dạng được dặn "
    "(văn bản thường hay JSON), không lời dẫn, không giải thích, không hỏi lại. Bạn không có công cụ nào: "
    "mọi thứ viết thẳng vào câu trả lời."
)
# .env còn khóa API đã bị từ chối; để lọt xuống thì claude dùng khóa hỏng thay cho gói thuê bao.
_CLI_ENV_DROP = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")
_CLI_BIN_CANDIDATES = ("~/.local/bin/claude", "/opt/homebrew/bin/claude", "/usr/local/bin/claude")


def find_claude_cli() -> str | None:
    """Đường dẫn lệnh claude. STORY_LLM_CLI_BIN đã đặt thì chỉ dùng đúng nó (đặt sai là báo
    lỗi chứ không dò tiếp, như CLAUDE_BIN của director.sh); launchd chạy với PATH tối thiểu
    nên dò thêm mấy chỗ cài quen thuộc."""
    explicit = os.getenv(CLI_BIN_ENV)
    if explicit:
        return explicit if os.access(explicit, os.X_OK) else None
    found = shutil.which("claude")
    if found:
        return found
    for candidate in _CLI_BIN_CANDIDATES:
        path = os.path.expanduser(candidate)
        if os.access(path, os.X_OK):
            return path
    return None


class ClaudeCliTimeout(RuntimeError):
    """Một lượt treo quá giờ: không thử lại (năm lần nửa giờ là mất cả buổi dựng)."""


class ClaudeCliChat:
    def __init__(self, binary: str, workdir: Path, timeout: float):
        self._binary = binary
        self._workdir = workdir
        self._timeout = timeout
        self._session = ""     # rỗng cho tới khi lượt đầu thành công
        self._model = (os.getenv(CLI_MODEL_ENV) or "").strip()
        self._effort = (os.getenv(CLI_EFFORT_ENV) or "").strip()

    async def send_message(self, text: str) -> Reply:
        for attempt in range(len(NETWORK_RETRY_DELAYS) + 1):
            # Lượt đầu chưa xong thì mỗi lần thử một id mới: claude từ chối id đã ghi dở.
            session = self._session or str(uuid.uuid4())
            try:
                reply = await self._ask(text, session, resume=bool(self._session))
            except ClaudeCliTimeout:
                raise
            except RuntimeError as exc:
                if attempt == len(NETWORK_RETRY_DELAYS):
                    raise
                delay = NETWORK_RETRY_DELAYS[attempt]
                print(f"Claude Code lỗi ({str(exc)[:200]}), thử lại sau {delay}s...", flush=True)
                await asyncio.sleep(delay)
            else:
                self._session = session
                return Reply(reply)
        raise AssertionError("không tới được đây")

    async def _ask(self, text: str, session: str, resume: bool) -> str:
        cmd = [
            self._binary, "-p", "--output-format", "json",
            "--resume" if resume else "--session-id", session,
            "--tools", "",                 # chỉ viết: không Bash, không đọc/sửa tệp
            "--strict-mcp-config",         # không nạp máy chủ MCP nào của máy
            "--setting-sources", "",       # không hook, không plugin, không quyền của người dùng
            "--disable-slash-commands",
            "--system-prompt", CLI_SYSTEM_PROMPT,
        ]
        if self._model:
            cmd += ["--model", self._model]
        if self._effort:
            cmd += ["--effort", self._effort]
        env = {k: v for k, v in os.environ.items() if k not in _CLI_ENV_DROP}
        proc = await asyncio.create_subprocess_exec(
            *cmd, cwd=self._workdir, env=env,
            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
        )
        try:
            # Lời dặn đi qua stdin: một chương kèm dàn ý dài hơn giới hạn độ dài dòng lệnh.
            out, err = await asyncio.wait_for(proc.communicate(text.encode("utf-8")), self._timeout)
        except asyncio.TimeoutError:
            proc.kill()
            await proc.wait()
            raise ClaudeCliTimeout(f"Claude Code quá {self._timeout:g}s chưa trả lời") from None
        stdout = out.decode("utf-8", "replace").strip()
        stderr = err.decode("utf-8", "replace").strip()
        try:
            data = json.loads(stdout)
        except json.JSONDecodeError:
            data = None
        if proc.returncode != 0 or not isinstance(data, dict) or data.get("is_error"):
            detail = (data or {}).get("result") if isinstance(data, dict) else None
            detail = detail or stderr or stdout or "không có lời nhắn"
            raise RuntimeError(f"Claude Code hỏng (mã {proc.returncode}): {str(detail)[:500]}")
        return str(data.get("result") or "")


class ClaudeCliClient:
    def __init__(self, binary: Path | str | None = None, workdir: Path | str | None = None,
                 timeout: float = CLI_TIMEOUT_SECONDS):
        found = str(binary) if binary else find_claude_cli()
        if not found:
            raise RuntimeError(
                f"STORY_LLM=claude-cli nhưng không thấy lệnh claude ({CLI_BIN_ENV}={os.getenv(CLI_BIN_ENV) or 'trống'})"
            )
        self._binary = found
        self._workdir = Path(workdir or os.getenv(CLI_DIR_ENV) or DEFAULT_CLI_DIR)
        self._workdir.mkdir(parents=True, exist_ok=True)
        self._timeout = timeout

    def start_chat(self) -> ClaudeCliChat:
        return ClaudeCliChat(self._binary, self._workdir, self._timeout)


async def make_client(provider: str | None = None):
    """Client có `start_chat()` theo mô hình đã chọn."""
    chosen = resolve_provider(provider)
    if chosen == CLAUDE:
        return ClaudeClient()
    if chosen == RELAY:
        return RelayClient(os.getenv(RELAY_DIR_ENV) or DEFAULT_RELAY_DIR)
    if chosen == CLAUDE_CLI:
        return ClaudeCliClient()
    from gemini_webapi import GeminiClient

    client = GeminiClient(os.environ["SECURE_1PSID"], os.environ["SECURE_1PSIDTS"])
    await client.init(timeout=30, auto_close=False, close_delay=300, auto_refresh=True)
    return client
