import json

from keywords.story import append_auto_story, next_auto_id, slugify, to_bank_record, validate_story

PHRASE = "mẹ chồng giữ sổ đỏ"


def _ok():
    return {
        "topic": "ho_hang_viet",
        "title": "Mẹ Chồng Giữ Sổ Đỏ Tôi Mua, Tôi Mời Công Chứng Đến Bàn Ăn",
        "hook": "Mẹ chồng gõ đũa: 'Sổ đỏ để mẹ giữ cho chắc, con dâu thì biết gì.'",
        "premise": " ".join(["từ"] * 180),
        "twist": " ".join(["từ"] * 180),
        "comment_question": "Sổ đỏ nhà bạn ai giữ? 1 = Mình, 2 = Mẹ chồng",
        "thumb_keywords": ["Công Chứng"],
    }


def test_ban_ghi_dat_thi_khong_loi():
    assert validate_story(_ok(), PHRASE, ["Truyện khác"]) == []


def test_thieu_truong_bao_ngay():
    d = _ok(); del d["twist"]
    assert validate_story(d, PHRASE, []) == ["thiếu trường twist"]


def test_tieu_de_phai_mang_tu_khoa():
    d = _ok(); d["title"] = "Tôi Mời Công Chứng Đến Bàn Ăn"; d["thumb_keywords"] = ["Công Chứng"]
    problems = validate_story(d, PHRASE, [])
    assert any("từ khóa" in p for p in problems)
    assert not any("không được mở đầu" in p for p in problems)


def test_tieu_de_duoc_mo_dau_bang_toi():
    # 24/12/2026: săn video vượt chuẩn, 3/5 video gấp 8-99 lần trung vị kênh mở bằng 'Tôi'.
    d = _ok(); d["title"] = "Tôi Nhìn Thấy Số Nợ Trên Đầu Từng Người Họ Hàng"; d["thumb_keywords"] = ["Số Nợ"]
    assert validate_story(d, "tôi nhìn thấy số nợ", []) == []


def test_van_cam_mo_dau_bang_trong_sinh_va_co_ut():
    for title in ("Trọng Sinh Về Ngày Mẹ Chồng Giữ Sổ Đỏ", "Cô Út Mẹ Chồng Giữ Sổ Đỏ Tôi Mua"):
        d = _ok(); d["title"] = title
        assert any("không được mở đầu" in p for p in validate_story(d, PHRASE, []))


def test_bat_cac_gioi_han_do_dai_va_nhay_kep():
    d = _ok()
    d["title"] = "M" * 61
    d["hook"] = " ".join(["a"] * 21)
    d["comment_question"] = " ".join(["a"] * 26)
    d["premise"] = "ngắn"
    d["twist"] = 'có "nháy kép" ' + " ".join(["từ"] * 180)
    d["thumb_keywords"] = ["Không có"]
    problems = validate_story(d, PHRASE, [])
    for key in ("title dài", "hook dài", "comment_question dài", "premise có", "nháy kép", "thumb_keywords"):
        assert any(key in p for p in problems), (key, problems)


def test_topic_la_va_tieu_de_trung():
    d = _ok(); d["topic"] = "tinh_cam"
    problems = validate_story(d, PHRASE, [d["title"].upper()])
    assert any("topic" in p for p in problems) and any("trùng" in p for p in problems)


def test_ban_ghi_kho_co_du_truong_va_uu_tien_A(tmp_path):
    rec = to_bank_record(_ok(), 1000, PHRASE)
    assert rec["id"] == 1000 and rec["priority"] == "A" and rec["series"] == "Truyện lẻ"
    assert rec["keyword"] == PHRASE and rec["thumb_keywords"] == ["Công Chứng"]
    path = tmp_path / "story_bank.auto.json"
    assert next_auto_id(path) == 1000
    append_auto_story(rec, path)
    append_auto_story(to_bank_record(_ok(), 1001, PHRASE), path)
    assert [r["id"] for r in json.loads(path.read_text(encoding="utf-8"))["stories"]] == [1000, 1001]
    assert next_auto_id(path) == 1002


def test_slug_bo_dau():
    assert slugify("Mẹ Chồng Giữ Sổ Đỏ") == "me-chong-giu-so-do"


def test_tu_khoa_thumbnail_phai_2_den_4_chu():
    d = _ok(); d["thumb_keywords"] = ["Mẹ Chồng Giữ Sổ Đỏ Tôi Mua"]
    assert any("2-4 chữ" in p for p in validate_story(d, PHRASE, []))


def test_ten_rieng_trong_hook_phai_co_trong_truyen():
    d = _ok(); d["hook"] = "Bà Loan quát: 'Mày là con nuôi, đem sổ đỏ sang tên em trai!'"
    d["premise"] = "Mai được ông bà Tám nhận nuôi. " + " ".join(["từ"] * 170)
    problems = validate_story(d, PHRASE, [])
    assert any("'Loan'" in p for p in problems)
    d["hook"] = "Bà Tám quát: 'Mày là con nuôi, đem sổ đỏ sang tên em trai!'"
    assert not any("trong hook" in p for p in validate_story(d, PHRASE, []))


def test_title_khong_duoc_mang_ten_rieng():
    d = _ok(); d["title"] = "Mẹ Chồng Giữ Sổ Đỏ, Chị Lan Mời Công Chứng Đến Bàn Ăn"; d["thumb_keywords"] = ["Công Chứng"]
    d["premise"] = "Chị Lan 32 tuổi về làm dâu bà Thục. " + " ".join(["từ"] * 170)
    assert any("tên riêng" in p and "Lan" in p for p in validate_story(d, PHRASE, []))
    # Tiêu đề viết hoa kiểu Title Case không bị coi 'Chồng' là tên.
    assert validate_story(_ok(), PHRASE, []) == []


def test_tu_dau_cau_thoai_viet_hoa_khong_bi_coi_la_ten():
    from keywords.story import _proper_names

    assert _proper_names("Mẹ nuôi quát: 'Con Đừng hòng chiếm nhà này!'") == []
    assert _proper_names("Bà Phượng quát: 'Mày Trả sổ đỏ đây!'") == ["Phượng"]


def test_tieu_de_trung_khuon_ba_chu_dau_hoac_cuoi_bi_chan():
    from keywords.story import title_template_clash

    co = ["Bác Họ Đòi Tước Sạch Người Thừa Kế, Tôi Mang Di Chúc",
          "Bố Mẹ Nuôi Đòi Sang Tên Đất, Tôi Lôi 42 Tờ Biên Lai"]
    assert title_template_clash("Bác Họ Đòi Chia Đất Làng Quê, Tôi Lôi Sổ Đỏ Ra", co) == co[0]
    assert title_template_clash("Mẹ Kế Giấu Sổ Đỏ, Tôi Lôi 42 Tờ Biên Lai", co) == co[1]
    assert title_template_clash("Mẹ Kế Giấu Sổ Đỏ, Tôi Mời Công Chứng Đến Nhà", co) is None
    d = _ok(); d["title"] = "Bác Họ Đòi Chia Đất Làng Quê, Tôi Mời Công Chứng"; d["thumb_keywords"] = ["Công Chứng"]
    assert any("trùng khuôn" in p for p in validate_story(d, "bác họ đòi chia đất", co))


# --- tiêu đề mở bằng đúng cụm người xem gõ (07/12/2026) ------------------------

def test_core_phrase_bo_tien_to_the_loai():
    from keywords.story import core_phrase

    assert core_phrase("truyện audio nhà chồng ở miễn phí") == "nhà chồng ở miễn phí"
    assert core_phrase("nghe truyện người già") == "người già"
    assert core_phrase("truyen ve nhan qua bao ung") == "nhan qua bao ung"
    assert core_phrase("truyện hay làng quê") == "làng quê"
    assert core_phrase("viện dưỡng lão tư nhân") == "viện dưỡng lão tư nhân"


def _vdl(title, thumb):
    d = _ok(); d["title"] = title; d["thumb_keywords"] = [thumb]
    return validate_story(d, "truyện audio viện dưỡng lão tư nhân", [])


def test_cum_ngan_thi_tieu_de_phai_mo_dau_bang_dung_cum_do():
    assert _vdl("Viện Dưỡng Lão Tư Nhân Thu Thêm Phí, Tôi Lôi Hợp Đồng", "Hợp Đồng") == []
    problems = _vdl("Con Trai Gửi Tôi Vào Viện Dưỡng Lão Tư Nhân, Tôi Lôi Sổ", "Lôi Sổ")
    assert len(problems) == 1 and "MỞ ĐẦU" in problems[0] and "Viện Dưỡng Lão Tư Nhân" in problems[0]


def test_cum_khong_dau_van_khop_tieu_de_co_dau():
    d = _ok(); d["title"] = "Nhân Quả Báo Ứng Đến Sớm, Tôi Mở Camera Giữa Đám Giỗ"; d["thumb_keywords"] = ["Mở Camera"]
    assert validate_story(d, "truyen ve nhan qua bao ung", []) == []


def test_cum_dai_hoac_mo_bang_chu_cam_thi_chi_can_chua_tu_khoa():
    d = _ok(); d["title"] = "Mẹ Chồng Trọng Sinh Về Thập Niên 90, Tôi Mở Sổ Nợ"; d["thumb_keywords"] = ["Sổ Nợ"]
    assert validate_story(d, "truyện audio trọng sinh về thập niên 90", []) == []
    d = _ok(); d["title"] = "Em Chồng Ăn Cá Tôi Mua, Mẹ Chồng Cho Cả Nhà Ăn Đậu Phụ"; d["thumb_keywords"] = ["Đậu Phụ"]
    assert validate_story(d, "truyện audio mẹ chồng mang cá tôi mua cho em chồng cho cả nhà ăn đậu phụ", []) == []


def test_twist_dai_theo_khoang_rieng_cua_twist():
    from keywords.prompts import TWIST_WORDS

    d = _ok()
    d["twist"] = " ".join(["từ"] * TWIST_WORDS[1])
    assert validate_story(d, PHRASE, []) == []
    d["twist"] = " ".join(["từ"] * (TWIST_WORDS[1] + 60))
    assert any(p.startswith("twist có") for p in validate_story(d, PHRASE, []))
