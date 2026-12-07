"""Test tích hợp cho run_daily.sh.

Chạy script thật, nhưng thay `uv run python -m` bằng tests/fake_stage.sh qua biến
AUDIOBOOK_RUNNER. Bắt được đúng loại lỗi tốn kém nhất: regex parse sai, biến nối
nhầm giữa các stage, nhánh lỗi không thoát — những thứ mà bình thường phải chạy
thật 50 phút mới lộ.

Giới hạn đã biết: test này chạy trên `sed` của máy đang chạy test. Trên macOS đó là
BSD sed, trên CI Linux là GNU sed — các pattern trong run_daily.sh viết theo POSIX
ERE nên hợp lệ ở cả hai, nhưng test chỉ thật sự chứng minh cho cái đang chạy.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
RUN_DAILY = REPO_ROOT / "run_daily.sh"
FAKE_STAGE = Path(__file__).resolve().parent / "fake_stage.sh"

EXPECTED_SCRIPT = "output/scripts/me_chong_giau_cua-20260813T011000Z.json"
EXPECTED_AUDIO_JSON = "output/audio/me_chong_giau_cua-20260813T012500Z.json"
EXPECTED_IMAGES_JSON = "output/images/me_chong_giau_cua-20260813T013500Z.json"
EXPECTED_MANIFEST = "output/episodes/me_chong_giau_cua-20260813T015000Z-episodes.json"
EXPECTED_RENAMED = "output/episodes/me-chong-giau-so-do-tap-1.mp4"
EXPECTED_THUMBNAIL = "output/thumbnails/me_chong_giau_cua-20260813T015100Z.png"
EXPECTED_METADATA_INDEX = "output/metadata/me_chong_giau_cua-20260813T015000Z-episodes.json"
EXPECTED_SHORTS_PREFIX = "output/shorts/me_chong_giau_cua-20260813T015300Z"
EXPECTED_SHORT_COUNT = "2"
EXPECTED_FULL_MANIFEST = "output/episodes/me_chong_giau_cua-20260813T015000Z-full.json"
EXPECTED_FULL_INDEX = "output/metadata/me_chong_giau_cua-20260813T015000Z-full.json"
EXPECTED_FULL_RENAMED = "output/episodes/me-chong-giau-so-do.mp4"

# Các test dưới phần "đường đi thuận lợi" viết cho dây chuyền 22/09 (bắt trend +
# 3 tập). Từ 24/09 mặc định là chủ đề xoay vòng + FULL, nên _run() tự thêm hai
# cờ này cho chúng; test của chế độ mới gọi _run(..., legacy=False).
LEGACY_ARGS = ["--trend", "--format", "episodes"]


class Run:
    """Kết quả một lượt chạy run_daily.sh trong sandbox tạm."""

    def __init__(self, proc: subprocess.CompletedProcess, root: Path, calls_file: Path):
        self.proc = proc
        self.root = root
        # fake_stage.sh gộp lệnh nhiều dòng về một dòng bằng `tr`, để lại khoảng
        # trắng thừa ở cuối — cắt đi cho so sánh bằng == đọc được dễ hơn.
        self.calls = [
            stripped
            for line in calls_file.read_text(encoding="utf-8").splitlines()
            if (stripped := line.strip())
        ]

    @property
    def exit_code(self) -> int:
        return self.proc.returncode

    @property
    def stdout(self) -> str:
        return self.proc.stdout

    def call_for(self, module: str) -> str | None:
        for line in self.calls:
            if line == module or line.startswith(f"{module} "):
                return line
        return None

    def called(self, module: str) -> bool:
        return any(line.split(" ")[0] == module for line in self.calls)


def _run(
    tmp_path: Path,
    args: list[str] | None = None,
    legacy: bool = True,
    dotenv: str | None = None,
    video_nen: bool = False,
    **env_overrides,
) -> Run:
    args = list(args or [])
    if legacy and not {"--trope", "--topic", "--khong-ton-tai"} & set(args):
        args = LEGACY_ARGS + args
    elif legacy and "--trope" in args:
        args = ["--format", "episodes"] + args
    root = tmp_path / "repo"
    root.mkdir()
    if video_nen:
        # Có video trong assets/backgrounds/ thì run_daily bỏ stage 3. Đuôi viết
        # hoa có chủ đích: phải nhận .MP4 như .mp4.
        nen = root / "assets" / "backgrounds"
        nen.mkdir(parents=True)
        (nen / "doc.MP4").write_bytes(b"mp4")
    shutil.copy(RUN_DAILY, root / "run_daily.sh")
    (root / "run_daily.sh").chmod(0o755)
    if dotenv is not None:
        (root / ".env").write_text(dotenv, encoding="utf-8")

    # TITLE= đọc title từ file metadata JSON thật (dùng cho notify.cli), nên phải
    # dựng sẵn file đó.
    for index in (EXPECTED_METADATA_INDEX, EXPECTED_FULL_INDEX):
        metadata_path = root / index
        metadata_path.parent.mkdir(parents=True, exist_ok=True)
        metadata_path.write_text(
            json.dumps({"story_title": "Mẹ chồng giấu sổ đỏ", "episodes": []}, ensure_ascii=False),
            encoding="utf-8",
        )

    calls_file = tmp_path / "calls.log"
    calls_file.touch()

    env = {
        **{k: v for k, v in os.environ.items() if not k.startswith("AUDIOBOOK_")},
        "AUDIOBOOK_RUNNER": str(FAKE_STAGE),
        "FAKE_LOG": str(calls_file),
        # Stage 0 từ khóa (10/11) mặc định bật ngoài đời; test cũ tả đường đi
        # "kho chọn theo ngày" nên tắt ở đây, test riêng bật lại bằng env_overrides.
        "AUDIOBOOK_KEYWORDS": "0",
    }
    env.update({k: v for k, v in env_overrides.items() if v is not None})

    proc = subprocess.run(
        ["bash", str(root / "run_daily.sh"), *(args or [])],
        capture_output=True,
        text=True,
        env=env,
        timeout=60,
    )
    return Run(proc, root, calls_file)


# --- đường đi thuận lợi -------------------------------------------------------


def test_mac_dinh_dung_video_khong_dang_youtube(tmp_path: Path):
    run = _run(tmp_path)
    assert run.exit_code == 0, run.proc.stderr
    for module in [
        "trend.cli", "scripts.cli", "tts.cli", "images.cli",
        "episodes.cli", "thumbnail.cli", "metadata.cli", "shorts.cli",
    ]:
        assert run.called(module), f"chưa gọi {module}\n{run.calls}"
    # Đăng YouTube phải là việc tự chọn, không được tự động chạy.
    assert not run.called("upload.episodes_cli")


def test_co_co_upload_thi_chay_them_stage_8(tmp_path: Path):
    run = _run(tmp_path, ["--upload"])
    assert run.exit_code == 0, run.proc.stderr
    assert run.called("upload.episodes_cli")


def test_y_tuong_va_slug_tu_stage_0_duoc_truyen_sang_stage_1(tmp_path: Path):
    run = _run(tmp_path)
    call = run.call_for("scripts.cli")
    assert "--idea-file output/ideas/me_chong_giau_cua-20260813T010000Z.txt" in call
    assert "--label me_chong_giau_cua" in call


def test_stage_4_nhan_dung_3_duong_dan_theo_dung_thu_tu(tmp_path: Path):
    # Đây là chỗ dễ nhầm nhất: script JSON, TTS JSON, images JSON — không phải .wav/.png.
    run = _run(tmp_path)
    assert run.call_for("episodes.cli") == (
        f"episodes.cli {EXPECTED_SCRIPT} {EXPECTED_AUDIO_JSON} {EXPECTED_IMAGES_JSON} --format episodes"
    )


def test_stage_2_va_3_deu_nhan_script_cua_stage_1_khong_nham_lan_metadata(tmp_path: Path):
    run = _run(tmp_path)
    assert run.call_for("tts.cli") == f"tts.cli {EXPECTED_SCRIPT}"
    assert run.call_for("images.cli") == f"images.cli {EXPECTED_SCRIPT} {EXPECTED_AUDIO_JSON}"


def test_stage_5_va_6_nhan_manifest_cua_stage_4(tmp_path: Path):
    run = _run(tmp_path)
    assert run.call_for("thumbnail.cli") == (
        f"thumbnail.cli {EXPECTED_SCRIPT} --episodes {EXPECTED_MANIFEST}"
    )
    assert run.call_for("metadata.cli") == (
        f"metadata.cli {EXPECTED_SCRIPT} --episodes {EXPECTED_MANIFEST}"
    )


def test_stage_7_short_nhan_audio_va_images_json(tmp_path: Path):
    # Short cắt theo mốc câu trong audio JSON của stage 2, không cần script hay video.
    run = _run(tmp_path)
    assert run.call_for("shorts.cli") == (
        f"shorts.cli {EXPECTED_AUDIO_JSON} {EXPECTED_IMAGES_JSON} --script {EXPECTED_SCRIPT}"
    )


def test_short_van_chay_khi_khong_dang_youtube(tmp_path: Path):
    # Nhánh thoát sớm của --no-upload không được nhảy qua stage short.
    run = _run(tmp_path)
    assert run.exit_code == 0
    assert run.called("shorts.cli")


def test_so_phan_short_duoc_ghi_vao_log(tmp_path: Path):
    # Chứng minh run_daily.sh đã parse đúng số phần từ dòng tổng kết của stage 7
    # và ghi vào run.log. Hồi regex sai sẽ không có test nào phát hiện.
    run = _run(tmp_path)
    assert run.exit_code == 0
    log_dirs = list((run.root / "output" / "daily").iterdir())
    assert len(log_dirs) == 1

    run_log = (log_dirs[0] / "run.log").read_text(encoding="utf-8")
    # Phải khớp đúng dòng `log "  Short: $SHORT_COUNT phần trong output/shorts"` do
    # run_daily.sh tự ghép từ biến đã parse — không phải chỉ tìm chuỗi trong
    # run.log: log riêng của stage 7 (chứa nguyên văn "Đã render 2 short vào
    # output/shorts") được cat vào run.log trước khi extract chạy, nên tìm đúng
    # chuỗi đó vẫn khớp kể cả khi regex parse hỏng hoàn toàn. Dòng tóm tắt do
    # run_daily.sh tự ghi ("Short: 2 phần trong ...") không trùng với dòng thô đó,
    # nên assert này chỉ pass khi SHORT_COUNT thật sự được parse ra "2".
    assert f"Short: {EXPECTED_SHORT_COUNT} trích đoạn trong output/shorts" in run_log
    assert "Tập: 3 tập trong output/episodes" in run_log


def test_stage_8_upload_nhan_danh_sach_tap_va_prefix_short(tmp_path: Path):
    run = _run(tmp_path, ["--upload"])
    call = run.call_for("upload.episodes_cli")
    assert call == f"upload.episodes_cli {EXPECTED_METADATA_INDEX} --shorts-prefix {EXPECTED_SHORTS_PREFIX}"


def test_short_hong_thi_upload_khong_co_prefix_short(tmp_path: Path):
    run = _run(tmp_path, ["--upload"], FAKE_FAIL_MODULE="shorts.cli")
    assert run.call_for("upload.episodes_cli") == f"upload.episodes_cli {EXPECTED_METADATA_INDEX}"


def test_thong_bao_khi_chi_dung_video_mang_ten_file_khong_mang_link(tmp_path: Path):
    run = _run(tmp_path)
    call = run.call_for("notify.cli")
    assert "success" in call
    assert "Mẹ chồng giấu sổ đỏ" in call  # tiêu đề đọc từ metadata JSON thật
    assert EXPECTED_RENAMED in call
    # Chưa đăng thì không được bịa ra link YouTube.
    assert "--url" not in call


def test_thong_bao_khi_co_upload_mang_them_link_youtube(tmp_path: Path):
    call = _run(tmp_path, ["--upload"]).call_for("notify.cli")
    assert "--url https://youtu.be/FAKE12345" in call


def test_stage_6_khong_doi_ten_thi_coi_nhu_hong(tmp_path: Path):
    # Chế độ tập luôn đổi tên; thiếu dòng đó là stage 6 in sai định dạng.
    run = _run(tmp_path, ["--upload"], FAKE_NO_RENAME="1")
    assert run.exit_code == 1
    assert not run.called("upload.episodes_cli")


# --- các nhánh rẽ -------------------------------------------------------------


def test_trope_chi_dinh_thi_bo_qua_stage_0(tmp_path: Path):
    run = _run(tmp_path, ["--trope", "trong_sinh_bao_thu"])
    assert run.exit_code == 0
    assert not run.called("trend.cli")
    assert run.call_for("scripts.cli") == "scripts.cli trong_sinh_bao_thu --format episodes"


def test_co_no_upload_cu_van_chay_duoc_cho_tuong_thich(tmp_path: Path):
    run = _run(tmp_path, ["--no-upload"])
    assert run.exit_code == 0
    assert run.called("metadata.cli")
    assert not run.called("upload.episodes_cli")


def test_tham_so_la_thi_bao_loi_ngay(tmp_path: Path):
    run = _run(tmp_path, ["--khong-ton-tai"])
    assert run.exit_code == 2
    assert not run.calls


# --- nhánh hỏng ---------------------------------------------------------------


@pytest.mark.parametrize(
    "module,stage_name",
    [
        ("trend.cli", "Stage 0"),
        ("scripts.cli", "Stage 1"),
        ("tts.cli", "Stage 2"),
        ("episodes.cli", "Stage 4"),
        ("upload.episodes_cli", "Stage 8"),
    ],
)
def test_stage_hong_thi_dung_ngay_va_bao_ngay(tmp_path: Path, module, stage_name):
    args = ["--upload"] if module == "upload.episodes_cli" else None
    run = _run(tmp_path, args, FAKE_FAIL_MODULE=module)
    assert run.exit_code == 1
    assert stage_name in run.stdout

    failures = [c for c in run.calls if c.startswith("notify.cli failure")]
    assert len(failures) == 1, f"phải bắn đúng một thông báo lỗi, có {len(failures)}\n{run.calls}"
    assert "--detail-file" in failures[0]

    # Stage crash và stage in output lạ là hai kiểu hỏng khác nhau — báo nhầm loại
    # là 9 giờ sáng ngồi mò nhầm chỗ. Đây cũng là cái chốt giữ `exit 1` trong
    # run_stage: bỏ nó đi thì lỗi crash sẽ bị báo thành lỗi parse.
    assert "không parse được output" not in failures[0], (
        f"stage crash bị báo nhầm thành lỗi parse: {failures[0]}"
    )

    # Không được chạy tiếp stage sau khi đã hỏng.
    order = ["trend.cli", "scripts.cli", "tts.cli", "images.cli",
             "episodes.cli", "thumbnail.cli", "metadata.cli", "shorts.cli", "upload.episodes_cli"]
    for later in order[order.index(module) + 1:]:
        assert not run.called(later), f"vẫn chạy {later} sau khi {module} hỏng"


def test_stage_chay_xong_nhung_in_output_la_thi_van_dung_lai(tmp_path: Path):
    # Đây là kiểu hỏng âm thầm: stage exit 0, nhưng đổi định dạng print() nên
    # regex không khớp. Nếu không chặn, các stage sau nhận đường dẫn rỗng.
    run = _run(tmp_path, FAKE_GARBAGE_MODULE="tts.cli")
    assert run.exit_code == 1
    assert "Không đọc được đường dẫn" in run.stdout
    assert not run.called("images.cli")

    failure_call = next((c for c in run.calls if c.startswith("notify.cli failure")), None)
    assert failure_call is not None
    assert "không parse được output" in failure_call


def test_stage_7_short_hong_khong_lam_dung_luot_chay(tmp_path: Path):
    # Stage 7 giờ là tính toán thuần (cắt file theo mốc câu, không gọi Gemini)
    # nhưng vẫn có thể hỏng vì lý do khác (Remotion, props sai...). Video dài,
    # thumbnail, metadata SEO đã xong hết trước đó nên short hỏng không được
    # làm cả lượt chạy báo thất bại.
    run = _run(tmp_path, FAKE_FAIL_MODULE="shorts.cli")
    assert run.exit_code == 0, run.proc.stderr
    assert "Stage 7" in run.stdout
    assert "CẢNH BÁO" in run.stdout
    # Lệnh dựng lại tay phải dùng audio JSON của stage 2, không phải script JSON.
    assert f"shorts.cli \"{EXPECTED_AUDIO_JSON}\"" in run.stdout

    assert not any(c.startswith("notify.cli failure") for c in run.calls)
    assert any(c.startswith("notify.cli success") for c in run.calls)


def test_stage_7_short_output_la_khong_lam_dung_luot_chay(tmp_path: Path):
    # Kiểu hỏng âm thầm của stage 7 (exit 0, output không parse được) cũng
    # không được chặn lượt chạy — khác hẳn quy tắc của các stage khác.
    run = _run(tmp_path, FAKE_GARBAGE_MODULE="shorts.cli")
    assert run.exit_code == 0, run.proc.stderr

    assert not any(c.startswith("notify.cli failure") for c in run.calls)
    assert any(c.startswith("notify.cli success") for c in run.calls)


def test_co_upload_va_short_hong_thi_van_chay_stage_8(tmp_path: Path):
    # Stage 7 non-fatal: nếu short hỏng nhưng có --upload, stage 8 phải chạy.
    # Đây là test cho commit design này — short hỏng không được dừng toàn bộ
    # vì video dài, thumbnail, metadata đã xong.
    run = _run(tmp_path, ["--upload"], FAKE_FAIL_MODULE="shorts.cli")
    assert run.exit_code == 0, run.proc.stderr
    assert "Stage 7" in run.stdout
    assert "CẢNH BÁO" in run.stdout

    # Upload phải chạy dù short hỏng.
    assert run.called("upload.episodes_cli")
    # Báo thành công, không báo lỗi.
    assert not any(c.startswith("notify.cli failure") for c in run.calls)
    assert any(c.startswith("notify.cli success") for c in run.calls)


# --- log ----------------------------------------------------------------------


def test_moi_stage_ghi_log_rieng_de_lan_lai_khi_hong(tmp_path: Path):
    run = _run(tmp_path)
    log_dirs = list((run.root / "output" / "daily").iterdir())
    assert len(log_dirs) == 1

    files = sorted(p.name for p in log_dirs[0].iterdir())
    assert files == [
        "00-trend.log", "01-script.log", "02-tts.log", "03-images.log",
        "04-episodes.log", "05-thumbnail.log", "06-metadata.log", "07-short.log", "07b-tiktok.log",
        "run.log",
    ]

    run_log = (log_dirs[0] / "run.log").read_text(encoding="utf-8")
    assert "me_chong_giau_cua" in run_log
    assert EXPECTED_RENAMED in run_log


# --- 24/09/2026: chủ đề + định dạng FULL (mặc định mới) ------------------------


def test_mac_dinh_la_story_auto_va_full_khong_bat_trend(tmp_path: Path):
    # Từ 24/09: không cờ nào -> lấy truyện từ kho, không còn --topic auto.
    run = _run(tmp_path, legacy=False)
    assert run.exit_code == 0, run.proc.stderr + run.stdout
    assert not run.called("trend.cli")
    assert run.call_for("scripts.cli") == "scripts.cli --story 42 --format full"
    assert run.call_for("episodes.cli") == (
        f"episodes.cli {EXPECTED_SCRIPT} {EXPECTED_AUDIO_JSON} {EXPECTED_IMAGES_JSON} --format full"
    )
    assert run.call_for("thumbnail.cli") == f"thumbnail.cli {EXPECTED_SCRIPT} --episodes {EXPECTED_FULL_MANIFEST}"
    assert run.call_for("metadata.cli") == f"metadata.cli {EXPECTED_SCRIPT} --episodes {EXPECTED_FULL_MANIFEST}"
    assert not run.called("upload.episodes_cli")
    notify = run.call_for("notify.cli")
    assert "success" in notify and EXPECTED_FULL_RENAMED in notify
    assert "--slug ho_hang_viet" in notify  # id chủ đề thật, không phải "auto"
    run_log = next((run.root / "output" / "daily").iterdir()) / "run.log"
    text = run_log.read_text(encoding="utf-8")
    assert "Chủ đề hôm nay: ho_hang_viet" in text
    assert "Full: 1 video trong output/episodes" in text


def test_topic_auto_format_full_co_upload(tmp_path: Path):
    run = _run(tmp_path, ["--topic", "auto", "--format", "full", "--upload"], legacy=False)
    assert run.exit_code == 0, run.proc.stderr + run.stdout
    assert run.call_for("upload.episodes_cli") == (
        f"upload.episodes_cli {EXPECTED_FULL_INDEX} --shorts-prefix {EXPECTED_SHORTS_PREFIX} --no-schedule"
    )
    assert "--url https://youtu.be/FAKEFULL1" in run.call_for("notify.cli")


# --- kho video và lịch 7 ngày (05/11/2026) ---


def test_full_upload_kho_con_video_thi_hen_roi_thoi_khong_dung(tmp_path: Path):
    run = _run(tmp_path, ["--upload"], legacy=False, FAKE_RELEASE="scheduled")
    assert run.exit_code == 0, run.proc.stderr + run.stdout
    assert run.calls == ["upload.release"]
    assert "không dựng truyện mới" in run.stdout


def test_full_upload_lich_kin_cung_khong_dung(tmp_path: Path):
    run = _run(tmp_path, ["--upload"], legacy=False, FAKE_RELEASE="full")
    assert run.exit_code == 0
    assert not run.called("scripts.cli")


def test_full_upload_kho_trong_thi_dung_dang_vao_kho_roi_hen(tmp_path: Path):
    run = _run(tmp_path, ["--upload"], legacy=False)
    assert run.exit_code == 0, run.proc.stderr + run.stdout
    assert [c for c in run.calls if c.startswith("upload.release")] == ["upload.release", "upload.release"]
    assert run.called("scripts.cli")
    assert run.call_for("upload.episodes_cli").endswith("--no-schedule")
    assert run.calls.index("upload.release", 1) > run.calls.index(run.call_for("upload.episodes_cli"))


def test_kho_loi_that_thi_dung_va_bao(tmp_path: Path):
    run = _run(tmp_path, ["--upload"], legacy=False, FAKE_FAIL_MODULE="upload.release")
    assert run.exit_code == 1
    assert not run.called("scripts.cli")
    assert "--stage Kho & lịch 7 ngày" in run.call_for("notify.cli")


def test_khong_upload_thi_khong_dong_toi_kho(tmp_path: Path):
    run = _run(tmp_path, legacy=False)
    assert run.exit_code == 0, run.proc.stderr
    assert not run.called("upload.release")


def test_format_episodes_van_hen_gio_kieu_cu_khong_qua_kho(tmp_path: Path):
    run = _run(tmp_path, ["--upload"])  # legacy: --format episodes
    assert run.exit_code == 0, run.proc.stderr
    assert not run.called("upload.release")
    assert "--no-schedule" not in run.call_for("upload.episodes_cli")


def test_topic_chi_dinh_va_format_tu_env(tmp_path: Path):
    run = _run(tmp_path, ["--topic", "bo_me_trong_sinh"], legacy=False,
               AUDIOBOOK_FORMAT="episodes", FAKE_TOPIC="bo_me_trong_sinh")
    assert run.exit_code == 0, run.proc.stderr + run.stdout
    assert run.call_for("scripts.cli") == "scripts.cli --topic bo_me_trong_sinh --format episodes"
    assert run.call_for("episodes.cli").endswith("--format episodes")
    assert "--slug bo_me_trong_sinh" in run.call_for("notify.cli")


def test_env_audiobook_topic_thay_auto_khi_kho_het_truyen(tmp_path: Path):
    # AUDIOBOOK_TOPIC chỉ còn tác dụng ở nhánh dự phòng khi kho hết truyện.
    run = _run(tmp_path, legacy=False, AUDIOBOOK_TOPIC="nghe_la_hong_bien", FAKE_NO_STORY="1")
    assert run.call_for("scripts.cli") == "scripts.cli --topic nghe_la_hong_bien --format full"


def test_full_khong_doi_ten_thi_coi_nhu_hong(tmp_path: Path):
    run = _run(tmp_path, ["--upload"], legacy=False, FAKE_NO_RENAME="1")
    assert run.exit_code == 1
    assert not run.called("upload.episodes_cli")


@pytest.mark.parametrize(
    "args",
    [["--format", "dai"], ["--topic", "ho_hang_viet", "--trend"], ["--trope", "x", "--topic", "auto"]],
)
def test_co_sai_hoac_xung_dot_thi_bao_loi_ngay(tmp_path: Path, args):
    run = _run(tmp_path, args, legacy=False)
    assert run.exit_code == 2
    assert not run.calls


def test_doc_format_va_topic_tu_file_env(tmp_path: Path):
    run = _run(
        tmp_path,
        legacy=False,
        dotenv='SECURE_1PSID=x\nAUDIOBOOK_FORMAT=episodes  # chia tập\nAUDIOBOOK_TOPIC="nghe_la_hong_bien"\n',
        FAKE_TOPIC="nghe_la_hong_bien",
        FAKE_NO_STORY="1",
    )
    assert run.exit_code == 0, run.proc.stderr + run.stdout
    assert run.call_for("scripts.cli") == "scripts.cli --topic nghe_la_hong_bien --format episodes"


# --- kho truyện: --story, mặc định mới, --dry-run-pick ---


def test_khong_co_co_nao_thi_lay_truyen_tu_kho(tmp_path: Path):
    run = _run(tmp_path, legacy=False)

    assert run.exit_code == 0, run.proc.stderr
    assert run.call_for("scripts.cli").startswith("scripts.cli --story 42")
    assert "Truyện từ kho: #42" in run.stdout


def test_story_chi_dinh_khong_goi_bo_chon(tmp_path: Path):
    run = _run(tmp_path, ["--story", "7"], legacy=False)

    assert run.exit_code == 0, run.proc.stderr
    assert run.call_for("scripts.cli").startswith("scripts.cli --story 7")
    # Chỉ định thẳng thì không cần hỏi kho chọn hộ.
    assert not any(c.startswith("scripts.story_bank --pick") for c in run.calls)


def test_kho_het_truyen_thi_roi_ve_topic_auto_va_canh_bao(tmp_path: Path):
    run = _run(tmp_path, legacy=False, FAKE_NO_STORY="1")

    assert run.exit_code == 0, run.proc.stderr
    assert "CẢNH BÁO" in run.stdout and "kho truyện" in run.stdout
    assert run.call_for("scripts.cli").startswith("scripts.cli --topic auto")


def test_dry_run_pick_chi_in_lich_roi_thoat(tmp_path: Path):
    run = _run(tmp_path, ["--dry-run-pick"], legacy=False)

    assert run.exit_code == 0, run.proc.stderr
    assert "Lịch truyện" in run.stdout
    assert "Truyện giả số 1" in run.stdout and "Truyện giả số 7" in run.stdout
    # Không dựng gì: không stage nào được gọi ngoài chính bộ xem trước.
    assert not run.called("scripts.cli")
    assert not run.called("tts.cli")
    assert not run.called("notify.cli")


def test_story_va_topic_loai_tru_nhau(tmp_path: Path):
    run = _run(tmp_path, ["--story", "7", "--topic", "ho_hang_viet"], legacy=False)

    assert run.exit_code == 2
    assert "loại trừ nhau" in run.proc.stderr


def test_ghi_shorts_prefix_vao_chi_muc_ngay_sau_stage_7(tmp_path):
    """Stage 7 đặt tên short theo dấu thời gian riêng, không dò ngược được từ
    chỉ mục. Phải ghi lại NGAY, và ghi cả khi không có --upload -- lịch dựng
    09:00 hằng ngày không dùng cờ đó."""
    run = _run(tmp_path, legacy=False)

    assert run.exit_code == 0
    ghi = run.call_for("scripts.post_shorts")
    assert ghi is not None, f"không thấy lượt ghi nào: {run.calls}"
    assert "--record" in ghi
    assert "-full.json" in ghi
    assert "output/shorts/me_chong_giau_cua-20260813T015300Z" in ghi


def test_stage_7_hong_thi_khong_ghi_shorts_prefix(tmp_path):
    """Không có short thì đừng ghi tiền tố trỏ vào hư không."""
    run = _run(tmp_path, legacy=False, FAKE_FAIL_MODULE="shorts.cli")

    assert run.exit_code == 0  # stage 7 hỏng không làm vỡ lượt chạy
    assert not run.called("scripts.post_shorts")


def test_danh_dau_truyen_da_dung_sau_khi_dung_xong(tmp_path):
    """Không đánh dấu thì hôm sau --story auto chọn lại đúng truyện đó và dựng
    lại từ đầu; lượt 28/09 mất gần 2 tiếng rồi đổ vì tên file trùng."""
    run = _run(tmp_path, ["--story", "42"], legacy=False)

    assert run.exit_code == 0
    danh_dau = [c for c in run.calls if "--mark-used" in c]
    assert len(danh_dau) == 1, f"mong đúng 1 lượt đánh dấu: {run.calls}"
    assert "42" in danh_dau[0]


def test_nhanh_topic_cu_khong_danh_dau_kho(tmp_path):
    """--topic không lấy truyện từ kho, đánh dấu là sai dữ liệu."""
    run = _run(tmp_path, ["--topic", "ho_hang_viet"], legacy=False)

    assert run.exit_code == 0
    assert not [c for c in run.calls if "--mark-used" in c]


# --- có video nền thì bỏ stage 3 (05/10/2026) ---------------------------------


def test_co_video_nen_thi_bo_stage_3(tmp_path):
    """Video dài và short đều dựng trên video nền; ảnh sinh ra không ai xem mà
    tốn ~30 phút mỗi truyện."""
    run = _run(tmp_path, ["--story", "42"], legacy=False, video_nen=True)

    assert run.exit_code == 0, run.stdout
    assert not run.called("images.cli"), "có video nền mà vẫn sinh ảnh"
    ep = run.call_for("episodes.cli")
    assert ep is not None and "images" not in ep, f"stage 4 vẫn nhận ảnh: {ep}"
    sh = run.call_for("shorts.cli")
    assert sh is not None and "images" not in sh, f"stage 7 vẫn nhận ảnh: {sh}"


def test_khong_co_video_nen_thi_van_sinh_anh_nhu_cu(tmp_path):
    run = _run(tmp_path, ["--story", "42"], legacy=False)

    assert run.exit_code == 0
    assert run.called("images.cli")
    assert "images" in (run.call_for("episodes.cli") or "")


def test_stage_7b_tiktok_nhan_audio_va_script(tmp_path: Path):
    # Clip TikTok 3-5 phút (19/10) cắt từ cùng audio stage 2, cần kịch bản để
    # biết chủ đề (hashtag).
    run = _run(tmp_path)
    assert run.call_for("shorts.tiktok") == f"shorts.tiktok {EXPECTED_AUDIO_JSON} --script {EXPECTED_SCRIPT}"


def test_stage_7b_tiktok_hong_khong_lam_dung_luot_chay(tmp_path: Path):
    run = _run(tmp_path, FAKE_FAIL_MODULE="shorts.tiktok")
    assert run.exit_code == 0, run.proc.stderr
    assert "CẢNH BÁO: Stage 7b" in run.stdout
    assert not any(c.startswith("notify.cli failure") for c in run.calls)
    assert any(c.startswith("notify.cli success") for c in run.calls)


# --- stage 0 từ khóa (10/11) --------------------------------------------------------


def test_stage_0_tu_khoa_ra_truyen_thi_stage_1_dung_truyen_do(tmp_path: Path):
    run = _run(tmp_path, legacy=False, AUDIOBOOK_KEYWORDS="1")
    assert run.exit_code == 0, run.proc.stderr + run.stdout
    assert run.called("keywords.cli")
    assert not run.called("scripts.story_bank") or "--pick" not in (run.call_for("scripts.story_bank") or "")
    assert run.call_for("scripts.cli") == "scripts.cli --story 1001 --format full"
    run_log = next((run.root / "output" / "daily").iterdir()) / "run.log"
    text = run_log.read_text(encoding="utf-8")
    assert "Từ khóa hôm nay: mẹ chồng giữ sổ đỏ (truyện mới #1001)" in text
    # Cuối lượt vẫn đánh dấu đã dựng để sáng mai không dựng lại.
    assert "scripts.story_bank --mark-used 1001" in run.calls


def test_stage_0_khong_co_cum_dat_nguong_thi_roi_ve_kho(tmp_path: Path):
    run = _run(tmp_path, legacy=False, AUDIOBOOK_KEYWORDS="1", FAKE_NO_KEYWORDS="1")
    assert run.exit_code == 0, run.proc.stderr + run.stdout
    assert run.called("keywords.cli")
    assert run.call_for("scripts.cli") == "scripts.cli --story 42 --format full"
    run_log = next((run.root / "output" / "daily").iterdir()) / "run.log"
    assert "Không có cụm từ khóa đạt ngưỡng" in run_log.read_text(encoding="utf-8")


def test_stage_0_loi_that_cung_chi_canh_bao_roi_ve_kho(tmp_path: Path):
    run = _run(tmp_path, legacy=False, AUDIOBOOK_KEYWORDS="1", FAKE_FAIL_MODULE="keywords.cli")
    assert run.exit_code == 0, run.proc.stderr + run.stdout
    assert run.call_for("scripts.cli") == "scripts.cli --story 42 --format full"
    run_log = next((run.root / "output" / "daily").iterdir()) / "run.log"
    assert "stage 0 từ khóa lỗi" in run_log.read_text(encoding="utf-8")


def test_co_no_keywords_thi_khong_goi_stage_0(tmp_path: Path):
    run = _run(tmp_path, ["--no-keywords"], legacy=False, AUDIOBOOK_KEYWORDS="1")
    assert run.exit_code == 0, run.proc.stderr + run.stdout
    assert not run.called("keywords.cli")
    assert run.call_for("scripts.cli") == "scripts.cli --story 42 --format full"


def test_story_chi_dinh_thi_khong_goi_stage_0(tmp_path: Path):
    run = _run(tmp_path, ["--story", "7"], legacy=False, AUDIOBOOK_KEYWORDS="1")
    assert run.exit_code == 0, run.proc.stderr + run.stdout
    assert not run.called("keywords.cli")
    assert run.call_for("scripts.cli") == "scripts.cli --story 7 --format full"


# --- 3-4 truyện/tuần và tắt Shorts (19/11/2026) ---------------------------------


def test_khong_phai_ngay_dang_thi_luot_upload_thoat_som(tmp_path: Path):
    from datetime import datetime as _dt

    khac = str((_dt.now().weekday() + 1) % 7)
    run = _run(tmp_path, ["--upload"], AUDIOBOOK_RELEASE_WEEKDAYS=khac)
    assert run.proc.returncode == 0
    assert "không phải ngày đăng" in run.proc.stdout
    assert run.calls == []


def test_dung_ngay_dang_thi_chay_binh_thuong(tmp_path: Path):
    from datetime import datetime as _dt

    run = _run(tmp_path, ["--upload"], AUDIOBOOK_RELEASE_WEEKDAYS=f"{_dt.now().weekday()},6")
    assert run.call_for("upload.episodes_cli") is not None


def test_dung_tay_khong_upload_thi_khong_bi_chan_theo_thu(tmp_path: Path):
    from datetime import datetime as _dt

    khac = str((_dt.now().weekday() + 1) % 7)
    run = _run(tmp_path, AUDIOBOOK_RELEASE_WEEKDAYS=khac)
    assert run.proc.returncode == 0 and run.call_for("episodes.cli") is not None


def test_tat_shorts_thi_bo_stage_7_7b_va_upload_khong_prefix(tmp_path: Path):
    run = _run(tmp_path, ["--upload"], AUDIOBOOK_SHORTS="0")
    assert run.proc.returncode == 0
    assert run.call_for("shorts.cli") is None and run.call_for("shorts.tiktok") is None
    assert run.call_for("upload.episodes_cli") == f"upload.episodes_cli {EXPECTED_METADATA_INDEX}"
    assert "Shorts tắt" in run.proc.stdout


# --- người que (27/11/2026) ---------------------------------------------------

FAKE_STICK = Path(__file__).resolve().parent / "fake_stick.sh"


def _stick_kit(tmp_path: Path) -> str:
    kit = tmp_path / "kit"
    kit.mkdir()
    shutil.copy(FAKE_STICK, kit / "stick")
    (kit / "stick").chmod(0o755)
    return str(kit)


def _stick_calls(run: Run) -> list[str]:
    return [line for line in run.calls if line.startswith("stick ")]


def test_nguoi_que_thay_stage_3_7_bang_import_va_auto(tmp_path: Path):
    run = _run(tmp_path, ["--upload"], legacy=False, video_nen=True,
               AUDIOBOOK_RENDERER="stickman", STICK_KIT=_stick_kit(tmp_path), FAKE_STORY_ID="1011")
    assert run.exit_code == 0, run.stdout
    for module in ("images.cli", "episodes.cli", "thumbnail.cli", "metadata.cli", "shorts.cli", "shorts.tiktok"):
        assert not run.called(module), module
    calls = _stick_calls(run)
    assert len(calls) == 2, calls
    imp, auto = calls
    assert imp.startswith("stick import story-1011-")
    assert f"--script {EXPECTED_SCRIPT} --audio {EXPECTED_AUDIO_JSON} --story-id 1011" in imp
    slug = imp.split(" ")[2]
    assert auto == f"stick auto {slug}"
    upload = run.call_for("upload.episodes_cli")
    assert upload is not None
    assert f"stories/{slug}/upload/{slug}-full.json --no-schedule" in upload
    assert "--shorts-prefix" not in upload
    assert run.call_for("scripts.story_bank --mark-used 1011") is not None
    assert run.called("upload.release")
    assert "Người que xong" in run.stdout


def test_nguoi_que_short_moc_thi_dang_kem_mot_short_cua_bo_nguoi_que(tmp_path: Path):
    """07/12/2026: AUDIOBOOK_SHORTS=hook -- mỗi tập một Short móc do bộ người que
    dựng (tiền tố nằm trong chỉ mục), không chạy stage 7 cũ (3 trích đoạn)."""
    run = _run(tmp_path, ["--upload"], legacy=False, video_nen=True, AUDIOBOOK_SHORTS="hook",
               AUDIOBOOK_RENDERER="stickman", STICK_KIT=_stick_kit(tmp_path), FAKE_STORY_ID="1011", FAKE_STICK_SHORT="1")
    assert run.exit_code == 0, run.stdout
    assert not run.called("shorts.cli")
    slug = _stick_calls(run)[0].split(" ")[2]
    upload = run.call_for("upload.episodes_cli")
    assert f"stories/{slug}/upload/{slug}-full.json --shorts-prefix " in upload
    assert upload.endswith(f"stories/{slug}/upload/{slug}-shorts --no-schedule")
    assert "Short móc" in run.stdout


def test_nguoi_que_short_moc_ma_bo_nguoi_que_khong_dung_short_thi_canh_bao(tmp_path: Path):
    run = _run(tmp_path, ["--upload"], legacy=False, video_nen=True, AUDIOBOOK_SHORTS="hook",
               AUDIOBOOK_RENDERER="stickman", STICK_KIT=_stick_kit(tmp_path), FAKE_STORY_ID="1011")
    assert run.exit_code == 0, run.stdout
    assert "--shorts-prefix" not in run.call_for("upload.episodes_cli")
    assert "không dựng Short nào" in run.stdout


def test_nguoi_que_shorts_tat_thi_khong_dang_short_du_chi_muc_co(tmp_path: Path):
    run = _run(tmp_path, ["--upload"], legacy=False, video_nen=True, AUDIOBOOK_SHORTS="0",
               AUDIOBOOK_RENDERER="stickman", STICK_KIT=_stick_kit(tmp_path), FAKE_STORY_ID="1011", FAKE_STICK_SHORT="1")
    assert run.exit_code == 0, run.stdout
    assert "--shorts-prefix" not in run.call_for("upload.episodes_cli")


def test_short_moc_voi_khung_tinh_thi_khong_chay_stage_7_cu(tmp_path: Path):
    run = _run(tmp_path, legacy=False, video_nen=True, AUDIOBOOK_SHORTS="hook")
    assert run.exit_code == 0, run.stdout
    assert not run.called("shorts.cli") and not run.called("shorts.tiktok")


def test_nguoi_que_doc_tu_file_env_va_khong_can_upload(tmp_path: Path):
    kit = _stick_kit(tmp_path)
    run = _run(tmp_path, legacy=False, video_nen=True, dotenv=f"AUDIOBOOK_RENDERER=stickman\nSTICK_KIT={kit}\n")
    assert run.exit_code == 0, run.stdout
    assert len(_stick_calls(run)) == 2
    assert not run.called("episodes.cli")
    assert not run.called("upload.episodes_cli")
    assert "✔ Đã dựng xong" in run.stdout


def test_mac_dinh_frame_khong_goi_bo_nguoi_que(tmp_path: Path):
    run = _run(tmp_path, legacy=False, video_nen=True, STICK_KIT=_stick_kit(tmp_path))
    assert run.exit_code == 0, run.stdout
    assert _stick_calls(run) == []
    assert run.called("episodes.cli") and run.called("metadata.cli")


def test_nguoi_que_hong_thi_dung_va_bao(tmp_path: Path):
    run = _run(tmp_path, legacy=False, video_nen=True, AUDIOBOOK_RENDERER="stickman",
               STICK_KIT=_stick_kit(tmp_path), FAKE_STICK_FAIL="auto")
    assert run.exit_code == 1
    assert "Stage 4s: Người que (auto) THẤT BẠI" in run.stdout
    assert not run.called("upload.episodes_cli")
    assert run.call_for("notify.cli") is not None and "failure" in run.call_for("notify.cli")


def test_nguoi_que_thieu_bo_lenh_thi_bao_ngay(tmp_path: Path):
    run = _run(tmp_path, legacy=False, video_nen=True, AUDIOBOOK_RENDERER="stickman",
               STICK_KIT=str(tmp_path / "khong-co"))
    assert run.exit_code == 1
    assert "Không thấy bộ lệnh người que" in run.stdout
    assert run.called("tts.cli")


@pytest.mark.parametrize("env", [{"AUDIOBOOK_RENDERER": "sơn dầu"}, {"AUDIOBOOK_RENDERER": "stickman", "AUDIOBOOK_FORMAT": "episodes"}])
def test_nguoi_que_cau_hinh_sai_thi_bao_loi_ngay(tmp_path: Path, env):
    run = _run(tmp_path, legacy=False, **env)
    assert run.exit_code == 2
    assert run.calls == []
