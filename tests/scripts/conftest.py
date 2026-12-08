import pytest


@pytest.fixture(autouse=True)
def _dan_y_ngan_cho_bai_kiem(monkeypatch):
    """Các bài kiểm ở đây dùng dàn ý 3-4 chương cho gọn; bước kiểm số chương của dàn ý
    (generator.FULL_OUTLINE_CHAPTERS, 08/12/2026) tắt mặc định và bật lại trong bài kiểm riêng."""
    monkeypatch.setattr("scripts.generator.FULL_OUTLINE_CHAPTERS", None)
