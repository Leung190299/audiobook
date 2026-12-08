from scripts.prompts import build_chapter_prompt, build_outline_prompt


def test_build_outline_prompt_includes_trope_details():
    prompt = build_outline_prompt("Trọng sinh báo thù", "Mô tả test.")

    assert "Trọng sinh báo thù" in prompt
    assert "Mô tả test." in prompt
    assert "16 chương" in prompt
    assert "10.000–13.000" in prompt


def test_build_chapter_prompt_enforces_minimum_words():
    prompt = build_chapter_prompt(3, 8, "Chương 3: Bí mật", "Tóm tắt chương 3.")

    assert "Chương 3/8" in prompt
    assert "Bí mật" in prompt
    assert "Tóm tắt chương 3." in prompt
    assert "650" in prompt
    assert "800" in prompt


def test_outline_prompt_yeu_cau_cliffhanger_dung_chuong_cuoi_tap():
    prompt = build_outline_prompt("Trọng sinh", "Mô tả.")

    assert "3 TẬP" in prompt
    assert "Tập 1/3: chương 1–5" in prompt
    assert "Tập 2/3: chương 6–11" in prompt
    assert "chương 5, 11 PHẢI nói rõ cliffhanger" in prompt
    assert '"hook"' in prompt
    assert '"comment_question"' in prompt


def test_chapter_prompt_chuong_1_mo_thang_vao_xung_dot():
    prompt = build_chapter_prompt(1, 16, "Mở đầu", "Tóm tắt.")
    assert "CHƯƠNG MỞ ĐẦU" in prompt
    assert "cliffhanger" not in prompt.lower()


def test_chapter_prompt_chuong_1_phut_dau_o_li_trong_canh_ca_hai_dinh_dang():
    """Analytics 06/11: vực chung ở 0:47-0:51 khi lời kể rời cảnh để nhắc chuyện cũ."""
    for fmt in ("episodes", "full"):
        prompt = build_chapter_prompt(1, 16, "Mở đầu", "Tóm tắt.", fmt=fmt)
        assert "200 TỪ ĐẦU TIÊN" in prompt and "KHÔNG hồi tưởng" in prompt
    assert "200 TỪ ĐẦU TIÊN" not in build_chapter_prompt(2, 16, "Giữa", "Tóm tắt.", fmt="full")


def test_chapter_prompt_chuong_cuoi_tap_phai_cliffhanger():
    for n in (5, 11):
        prompt = build_chapter_prompt(n, 16, "Cuối tập", "Tóm tắt.")
        assert "CHƯƠNG CUỐI TẬP" in prompt
        assert "cliffhanger" in prompt


def test_chapter_prompt_chuong_thuong_va_chuong_ket():
    assert "CHƯƠNG" not in build_chapter_prompt(7, 16, "Giữa", "Tóm tắt.").split("YÊU CẦU BẮT BUỘC")[1][:40]
    assert "CHƯƠNG KẾT" in build_chapter_prompt(16, 16, "Kết", "Tóm tắt.")


def test_prompt_mo_dau_ep_dung_truoc_khi_mo_bang_chung_va_cam_ke_ket_cuc():
    """08/11: bản Mở đầu của Gemini cho truyện #114 kể luôn kết cục (hủy hôn,
    cắm nợ, đa cấp). Prompt phải ép chọn khoảnh khắc TRƯỚC khi bằng chứng mở
    và cấm đích danh mọi chi tiết sau màn lật."""
    from scripts.prompts import PROLOGUE_WORDS, build_prologue_prompt

    prompt = build_prologue_prompt()

    assert "SẮP mở bằng chứng" in prompt
    assert "CHƯA AI biết trong đó là gì" in prompt
    assert "KHÔNG viết bất cứ điều gì xảy ra SAU khi bằng chứng được mở" in prompt
    assert "ai hủy hôn" in prompt and "số tiền/món nợ/bí mật" in prompt
    assert "Nhưng để hiểu vì sao" in prompt
    assert f"{PROLOGUE_WORDS[0]}-{PROLOGUE_WORDS[1]} từ" in prompt


def test_full_chuong_1_bam_canh_tieu_de_hua_va_khong_dan_dat():
    prompt = build_chapter_prompt(1, 8, "Mở màn", "Tóm tắt.", fmt="full",
                                  title="Mẹ Chồng Đòi Sổ Đỏ, Tôi Đưa Giấy Vay Nợ")
    assert "Mẹ Chồng Đòi Sổ Đỏ, Tôi Đưa Giấy Vay Nợ" in prompt
    assert "150 TỪ ĐẦU TIÊN" in prompt and "KHÔNG kể trước cao trào" in prompt
    assert "PHẢI là chính cảnh mà tiêu đề hứa" not in build_chapter_prompt(2, 8, "C2", "T.", fmt="full", title="X")


def test_do_dai_full_khoang_20_phut_va_theo_toc_do_doc(monkeypatch, tmp_path):
    from scripts import prompts

    monkeypatch.setenv("STORY_LLM", "gemini")
    yaml_path = tmp_path / "voice.yaml"
    yaml_path.write_text("speed: 1.0\n", encoding="utf-8")
    monkeypatch.setattr(prompts, "VOICE_CONFIG_PATH", yaml_path)
    lo, hi = prompts.full_words_range()
    assert 4_500 <= lo < hi <= 6_000, (lo, hi)          # 18-22 phút ở 4,4 từ/giây
    yaml_path.write_text("speed: 1.15\n", encoding="utf-8")
    lo2, hi2 = prompts.full_words_range()
    assert lo2 > lo and 5_000 <= lo2 < hi2 <= 7_000, (lo2, hi2)
    assert prompts.FULL_CHAPTERS_RANGE == (7, 9)
    monkeypatch.setattr(prompts, "VOICE_CONFIG_PATH", tmp_path / "missing.yaml")
    assert prompts.tts_speed() == 1.0


# --- Đường căng thẳng (08/12/2026: người dùng nghe lại, thấy truyện không có cao trào) ---


def test_vai_cua_chuong_theo_vi_tri_tu_cuoi():
    from scripts.prompts import tension_role

    assert [tension_role(n, 8) for n in range(1, 9)] == [
        "mo", "leo", "leo", "leo", "leo", "day", "doi_mat", "ha_man"]
    assert [tension_role(n, 7) for n in (5, 6, 7)] == ["day", "doi_mat", "ha_man"]
    # Truyện quá ngắn không đủ chỗ cho đáy: giữ hai vai cuối.
    assert [tension_role(n, 3) for n in (1, 2, 3)] == ["mo", "doi_mat", "ha_man"]


def test_chuong_giua_ket_bang_moi_nguy_moi():
    p = build_chapter_prompt(3, 8, "Chương 3", "Tóm tắt.", fmt="full", topic_mode=True)
    assert "quá đáng hơn chương trước" in p
    assert "mối nguy mới" in p
    assert "nhịp sảng" in p


def test_chuong_day_ke_xau_thang_va_khong_co_nhip_sang():
    p = build_chapter_prompt(6, 8, "Chương 6", "Tóm tắt.", fmt="full", topic_mode=True)
    assert "chương ĐÁY" in p
    assert "kẻ xấu thắng" in p
    assert "mất một thứ cụ thể" in p
    # Luật giọng kênh đòi mỗi chương một nhịp sảng; chương đáy thì không.
    assert "1 nhịp sảng" not in p and "miếng hài" in p


def test_chuong_doi_mat_bat_ke_xau_phan_don_va_dung_truoc_cu_lat():
    p = build_chapter_prompt(7, 8, "Chương 7", "Tóm tắt.", fmt="full", topic_mode=True)
    assert "chương ĐỐI MẶT" in p
    assert "TỪNG MÓN" in p
    assert "ít nhất ba lượt phản đòn" in p
    assert "KHÔNG để kẻ xấu cứng họng ngay" in p
    assert "chưa mở" in p


def test_chuong_ha_man_dien_hau_qua_tai_cho_va_ket_ngan():
    p = build_chapter_prompt(8, 8, "Chương 8", "Tóm tắt.", fmt="full", topic_mode=True)
    assert "chương HẠ MÀN" in p
    assert "NHỜ việc 'tôi' đã làm" in p
    assert "NGAY TẠI CHỖ" in p
    assert "100 từ cuối" in p
    assert "Không bỏ lửng" in p


def test_tat_duong_cang_thang_thi_giu_luat_cu_theo_dan_y_da_duyet():
    p7 = build_chapter_prompt(7, 8, "Chương 7", "Tóm tắt.", fmt="full", topic_mode=True, tension=False)
    p8 = build_chapter_prompt(8, 8, "Chương 8", "Tóm tắt.", fmt="full", topic_mode=True, tension=False)
    assert "ĐỐI MẶT" not in p7 and "Chương áp chót" in p7
    assert "HẠ MÀN" not in p8 and "CHƯƠNG KẾT" in p8


def test_dan_y_chu_de_co_duong_cang_thang():
    from scripts.prompts import build_topic_outline_prompt
    from scripts.topics import TOPICS

    p = build_topic_outline_prompt(TOPICS["ho_hang_viet"], "quê", "full", [])
    assert "ĐƯỜNG CĂNG THẲNG" in p
    assert "Cuối chương:" in p
