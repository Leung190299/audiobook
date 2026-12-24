"""Prompt sinh một bản ghi kho (title/hook/premise/twist...) từ một cụm từ khóa."""

from __future__ import annotations

from scripts.prompts import FULL_TARGET_MINUTES, MAX_HOOK_WORDS, MAX_QUESTION_WORDS, _JSON_QUOTE_RULE
from scripts.topics import TOPICS

TITLE_MAX_CHARS = 60
PREMISE_WORDS = (150, 220)
# 08/12/2026: twist phải chở đủ bốn mốc (đáy, đối mặt, cú lật, hậu quả) nên được dài hơn premise.
# Lượt thật đầu tiên (ChatGPT) viết 408 rồi 319 từ cho bốn mốc: 180-260 quá chật, nới lên 200-300.
TWIST_WORDS = (200, 300)
# 24/12/2026: bỏ "tôi" theo săn video vượt chuẩn (3/5 video gấp 8-99 lần trung vị kênh mở bằng "Tôi").
BANNED_TITLE_STARTS = ("trọng sinh", "cô út")
# Tiền tố thể loại người xem gõ kèm, không phải tên truyện (so không dấu, dài trước).
_PHRASE_PREFIXES = (
    ("nghe", "truyen", "audio"), ("truyen", "audio"), ("audio", "truyen"), ("nghe", "truyen"),
    ("truyen", "hay"), ("truyen", "ve"), ("truyen",),
)
OPENING_WORDS = (2, 5)  # cụm lõi dài chừng này thì tiêu đề mở bằng đúng cụm đó


def _plain(text: str) -> str:
    from keywords.scoring import strip_accents

    return strip_accents(text)


def core_phrase(phrase: str) -> str:
    """Cụm người xem gõ, bỏ tiền tố 'truyện audio' / 'nghe truyện' / 'truyện về'..."""
    words = phrase.lower().split()
    plain = [_plain(w) for w in words]
    for prefix in _PHRASE_PREFIXES:
        if tuple(plain[: len(prefix)]) == prefix and len(words) > len(prefix):
            return " ".join(words[len(prefix):])
    return " ".join(words)


def title_opening(phrase: str) -> str | None:
    """Chẩn đoán kênh 07/12/2026: truyện dài không được hiển thị vì tiêu đề không mang
    đúng chữ người ta gõ. Cụm lõi ngắn (2-5 chữ) thì tiêu đề phải MỞ ĐẦU bằng nó.
    None = không áp (cụm dài quá, hoặc mở bằng chữ bị cấm đứng đầu tiêu đề)."""
    core = core_phrase(phrase)
    lo, hi = OPENING_WORDS
    if not lo <= len(core.split()) <= hi or core.startswith(BANNED_TITLE_STARTS):
        return None
    return core


def title_case(text: str) -> str:
    return " ".join(w.capitalize() for w in text.split())


def _topics_block() -> str:
    return "\n".join(f"- {tid}: {t.name}; nhân vật chính: {t.protagonist}" for tid, t in TOPICS.items())


def build_keyword_story_prompt(
    phrase: str, evidence: list[str], rules: list[str], avoid_titles: list[str]
) -> str:
    ev = "\n".join(f"  - {e}" for e in evidence) or "  (chưa kênh nào làm cụm này -- cơ hội từ khóa mới)"
    avoid = "\n".join(f"  - {t}" for t in avoid_titles[-15:]) or "  (trống)"
    lo, hi = PREMISE_WORDS
    t_lo, t_hi = TWIST_WORDS
    minutes = f"{FULL_TARGET_MINUTES[0]}-{FULL_TARGET_MINUTES[1]}"
    opening = title_opening(phrase)
    opening_rule = (
        f"\n  title PHẢI MỞ ĐẦU bằng nguyên văn '{title_case(opening)}' (đúng chữ người xem gõ, viết có dấu), "
        "ngay sau đó mới tới hành vi quá đáng và cú đáp trả."
        if opening else ""
    )
    return f"""Bạn là biên tập viên kho truyện của một kênh YouTube truyện audio tiếng Việt chuyên
HÀI + VẢ MẶT gia đình, họ hàng, đời thường. Người xem đang gõ tìm cụm này trên YouTube:

TỪ KHÓA: {phrase}

Video của kênh khác đang có view tốt với cụm này (chỉ để biết người xem muốn gì, KHÔNG
được chép tình tiết hay tên):
{ev}

Hãy tạo MỘT truyện mới hoàn toàn mang đúng cụm từ khóa đó, trả về đúng một JSON:
{{
  "topic": "<một trong các id dưới>",
  "title": "<tiêu đề>",
  "hook": "<câu đầu tiên của chương 1>",
  "premise": "<tình huống gốc>",
  "twist": "<cú lật và cao trào>",
  "comment_question": "<câu hỏi bình luận>",
  "thumb_keywords": ["<cụm 2-4 chữ nằm nguyên văn trong title>"]
}}

Chủ đề (topic) hợp lệ:
{_topics_block()}

LUẬT BẮT BUỘC:
- title: tối đa {TITLE_MAX_CHARS} ký tự, viết hoa chữ đầu mỗi từ, PHẢI chứa các từ chính của TỪ KHÓA
  (người xem gõ gì thì tên truyện có chữ đó), dạng '<kẻ xấu theo quan hệ gia đình> + <hành vi
  quá đáng cụ thể>, <tôi đáp trả bằng một hành động/vật thể>'. Nhân vật chính xưng 'Tôi' trong
  tiêu đề, KHÔNG đặt tên riêng ('Chị Lan') vào tiêu đề; mọi từ phải là từ tiếng Việt thông dụng,
  đọc to lên nghe xuôi. KHÔNG mở đầu bằng 'Trọng Sinh' hay 'Cô Út'.{opening_rule}
  Không trùng các tên đã có:
{avoid}
- hook: tối đa {MAX_HOOK_WORDS} từ, là câu đầu tiên của chương 1: một câu thoại gắt đang diễn ra
  (có thể thêm 3-8 từ dẫn trước dấu hai chấm), dùng nháy đơn bên trong.
- premise: {lo}-{hi} từ, ngôi thứ ba kể về nhân vật 'tôi' có tên, tuổi, nghề, địa danh Việt Nam
  cụ thể; kẻ xấu gọi bằng quan hệ gia đình + hành vi quá đáng; 'tôi' đáp trả bằng giấy tờ,
  tiền, hoặc một hành động công khai. Nói rõ 'tôi' sẽ MẤT gì nếu thua (một thứ cụ thể, có con
  số) và vì sao 'tôi' chưa thể đáp trả ngay: kẻ xấu đang nắm một lợi thế thật (vai vế, giấy tờ,
  tiền, số đông). 'Tôi' KHÔNG nắm sẵn mọi bằng chứng từ đầu. Viết cho MỘT video {minutes} phút,
  không chia tập; không nhắc độ dài video trong truyện.
- twist: {t_lo}-{t_hi} từ, kể ba chương cuối theo đúng bốn mốc, có số liệu cụ thể (tiền, số lần, ngày):
  (1) ĐÁY: ván lớn nhất kẻ xấu thắng trước mặt người khác, và thứ 'tôi' mất ở ván đó;
  (2) ĐỐI MẶT: bằng chứng 'tôi' đưa ra, và ba chiêu phản đòn khác nhau của kẻ xấu (chối, kể công,
      đóng vai nạn nhân, kéo người khác về phe, bắt bẻ nguồn gốc giấy tờ), có lúc cả họ nghiêng về kẻ xấu;
  (3) CÚ LẬT: thứ quyết định mở ra khi kẻ xấu tưởng đã thắng. Nó có được là do 'tôi' chủ động làm
      một việc từ trước (ghi rõ việc gì, lúc nào); không ai tự dưng đứng lên cứu 'tôi';
  (4) hậu quả cụ thể kẻ xấu phải chịu ngay tại chỗ (mất gì, phải làm gì), không bạo lực, rồi một câu kết lắng.
- comment_question: tối đa {MAX_QUESTION_WORDS} từ, hỏi người nghe chọn phe, dạng '... 1 = ..., 2 = ...'.
- thumb_keywords: đúng 1 cụm 2-4 chữ xuất hiện nguyên văn trong title.
- Luật viết của kênh:
{chr(10).join(f"  - {r}" for r in rules)}
- Tên người, địa danh, món ăn Việt Nam; không bối cảnh Trung Quốc; không ma/kinh dị; không
  khiêu gợi; không bạo lực gia đình chi tiết; không đưa trẻ vị thành niên vào tình huống người lớn.
{_JSON_QUOTE_RULE}
"""


def build_keyword_story_retry_prompt(problems: list[str]) -> str:
    lines = "\n".join(f"- {p}" for p in problems)
    return f"""Bản vừa rồi chưa đạt:
{lines}

Sửa đúng các điểm trên, giữ nguyên những phần đã đạt, và trả về lại DUY NHẤT một JSON
đầy đủ các trường như trước (topic, title, hook, premise, twist, comment_question, thumb_keywords).
{_JSON_QUOTE_RULE}
"""


def build_keyword_story_edit_prompt(phrase: str, draft_json: str, recent_premises: list[str]) -> str:
    """Biên tập lần hai (10/11): bản nháp đạt luật nhưng mỏng hơn kho biên tập tay
    (ít số liệu, cú lật giải quyết nhanh, lặp địa danh). Yêu cầu đào sâu, giữ nguyên
    tiêu đề và từ khóa."""
    lo, hi = PREMISE_WORDS
    t_lo, t_hi = TWIST_WORDS
    used = "\n".join(f"  - {p}" for p in recent_premises[-6:]) or "  (chưa có)"
    return f"""Bạn là biên tập viên kỳ cựu của kênh. Dưới đây là bản nháp truyện cho từ khóa '{phrase}':

{draft_json}

Hãy BIÊN TẬP LẦN HAI, trả về lại DUY NHẤT một JSON đủ các trường như trên. "title" chỉ sửa
khi có chữ vô nghĩa, có tên riêng, hoặc vế sau không còn đúng hành động của 'tôi' ở cao trào sau khi
biên tập (vế đầu giữ từ khóa; vẫn ≤ {TITLE_MAX_CHARS} ký tự, nhân vật chính xưng 'Tôi'); "thumb_keywords" là 1 cụm 2-4 chữ nằm nguyên văn trong title cuối.
Được sửa mọi trường còn lại. Yêu cầu nâng chất:
- SỐ LIỆU CỤ THỂ: mỗi mốc xung đột có con số thật (tiền theo triệu/tỷ đồng, số năm, số lần,
  ngày tháng, diện tích) để người nghe tin; ít nhất 5 con số trong premise + twist.
- NHÂN VẬT PHỤ: thêm 1-2 nhân vật phụ có tên và vai trò rõ (người đứng về phía 'tôi' bất ngờ,
  kẻ phụ họa cho kẻ xấu, người làm chứng); tên Việt, khác nhau, không trùng tên nhân vật chính.
- CÚ LẬT HAI LỚP: lớp 1 là bằng chứng 'tôi' đã chuẩn bị sẵn; lớp 2 là sự thật lớn hơn, lộ ra
  NHỜ một việc 'tôi' đã chủ động làm từ trước (nhờ người tra sổ, xin sao lục, mời đúng người tới);
  'tôi' có thể chưa biết hết nội dung, nhưng chính 'tôi' khiến nó xuất hiện. Không để một người
  thứ ba tự dưng đứng lên cứu. Kẻ xấu nhận hậu quả cụ thể (mất gì, phải làm gì), không chỉ 'cúi đầu xấu hổ'.
- KẺ XẤU PHẢN ĐÒN: ở cuộc đối mặt kẻ xấu không cứng họng ngay; ghi rõ ba chiêu khác nhau kẻ xấu
  dùng để lật lại thế cờ, và lúc nào người chung quanh nghiêng về phía kẻ xấu.
- ĐIỂM ĐÁY: trước cuộc đối mặt phải có một ván kẻ xấu thắng lớn và 'tôi' mất một thứ thật, có
  con số hoặc tên người. Trong premise 'tôi' không được toàn năng, bình thản, nắm sẵn mọi giấy tờ.
- MIẾNG HÀI: ít nhất một chi tiết hài hoặc mỏ hỗn trong premise để đúng giọng kênh.
- KẾT LẮNG: câu cuối twist là một hình ảnh/câu thoại nhỏ, ấm, không giảng đạo lý.
- KHÔNG lặp bối cảnh, địa danh, nghề của các truyện gần đây dưới đây; chọn tỉnh/thành và nghề khác:
{used}
- premise {lo}-{hi} từ, twist {t_lo}-{t_hi} từ; hook tối đa {MAX_HOOK_WORDS} từ và tên riêng trong hook
  phải khớp truyện; comment_question tối đa {MAX_QUESTION_WORDS} từ dạng '... 1 = ..., 2 = ...'.
{_JSON_QUOTE_RULE}
"""
