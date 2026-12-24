from keywords.prompts import build_keyword_story_prompt, build_keyword_story_retry_prompt


def test_prompt_mang_tu_khoa_chu_de_luat_va_bang_chung():
    p = build_keyword_story_prompt("mẹ chồng giữ sổ đỏ", ["Kênh A: Mẹ Chồng Giữ Sổ Đỏ (x2.5)"], ["Ngôi 'tôi'."], ["Tên Cũ"])
    assert "TỪ KHÓA: mẹ chồng giữ sổ đỏ" in p
    assert "Kênh A: Mẹ Chồng Giữ Sổ Đỏ (x2.5)" in p
    assert "- ho_hang_viet:" in p and "- bo_me_trong_sinh:" in p
    assert "Ngôi 'tôi'." in p and "Tên Cũ" in p
    assert "KHÔNG mở đầu bằng 'Trọng Sinh' hay 'Cô Út'" in p
    assert "KHÔNG mở đầu bằng 'Tôi'" not in p
    assert "TUYỆT ĐỐI KHÔNG dùng dấu nháy kép" in p


def test_prompt_khong_co_bang_chung_thi_noi_ro_co_hoi_moi():
    assert "chưa kênh nào làm cụm này" in build_keyword_story_prompt("em chồng vay app đen", [], [], [])


def test_prompt_hoi_lai_liet_ke_loi():
    p = build_keyword_story_retry_prompt(["title dài 65 ký tự", "hook dài quá 20 từ"])
    assert "- title dài 65 ký tự" in p and "- hook dài quá 20 từ" in p and "DUY NHẤT một JSON" in p


def test_prompt_bien_tap_lan_hai_giu_tieu_de_va_tranh_boi_canh_cu():
    from keywords.prompts import build_keyword_story_edit_prompt

    p = build_keyword_story_edit_prompt("bố mẹ nuôi", '{"title": "X"}', ["Ở phường Ô Chợ Dừa, Hà Nội, tôi là Mai"])
    assert '"title" chỉ sửa' in p and "Ô Chợ Dừa" in p
    assert "CÚ LẬT HAI LỚP" in p and "SỐ LIỆU CỤ THỂ" in p and "NHÂN VẬT PHỤ" in p


def test_prompt_cum_ngan_bat_tieu_de_mo_dau_bang_dung_cum():
    p = build_keyword_story_prompt("truyện audio viện dưỡng lão tư nhân", [], [], [])
    assert "PHẢI MỞ ĐẦU bằng nguyên văn 'Viện Dưỡng Lão Tư Nhân'" in p
    dai = build_keyword_story_prompt("truyện audio mẹ kế nuôi con chồng thành tài rồi bị đuổi", [], [], [])
    assert "PHẢI MỞ ĐẦU bằng nguyên văn" not in dai


# --- cao trào (08/12/2026: truyện nghe phẳng vì kẻ xấu thua ngay và người ngoài tự cứu 'tôi') ---


def test_prompt_tao_truyen_doi_day_phan_don_va_thu_co_the_mat():
    p = build_keyword_story_prompt("mẹ chồng giữ sổ đỏ", [], [], [])
    for moc in ("ĐÁY", "ĐỐI MẶT", "phản đòn", "CÚ LẬT", "sẽ MẤT gì nếu thua"):
        assert moc in p, moc
    assert "chủ động" in p
    # Kênh làm video 18-22 phút từ 17/11; câu cũ làm truyện ghi "video 40 phút" vào tình huống.
    assert "35-45 phút" not in p and "18-22 phút" in p


def test_prompt_bien_tap_cu_lat_lop_hai_phai_do_toi_lam_ra():
    from keywords.prompts import build_keyword_story_edit_prompt

    p = build_keyword_story_edit_prompt("bố mẹ nuôi", '{"title": "X"}', [])
    assert "CÚ LẬT HAI LỚP" in p
    assert "NHỜ một việc 'tôi' đã chủ động làm" in p
    assert "KẺ XẤU PHẢN ĐÒN" in p and "ĐIỂM ĐÁY" in p
    assert "chính 'tôi' cũng chỉ biết ở cao trào (một người thứ ba" not in p


def test_twist_duoc_dai_hon_premise_de_du_bon_moc():
    from keywords.prompts import PREMISE_WORDS, TWIST_WORDS

    assert TWIST_WORDS[0] >= PREMISE_WORDS[0] and TWIST_WORDS[1] > PREMISE_WORDS[1]
