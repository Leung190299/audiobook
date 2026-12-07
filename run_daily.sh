#!/bin/bash
# Dựng trọn một truyện audio mỗi ngày: chọn chủ đề -> 7 stage -> báo khi xong.
# Mặc định KHÔNG đăng lên YouTube — bạn tự up. Thêm --upload nếu muốn tự động đăng.
#
#   ./run_daily.sh                              # truyện từ kho (--story auto), định dạng full
#   ./run_daily.sh --story 42                   # chỉ định truyện trong data/story_bank.json
#   ./run_daily.sh --dry-run-pick               # chỉ in lịch 7 ngày tới rồi thoát
#   ./run_daily.sh --no-keywords                # bỏ stage 0 từ khóa, lấy thẳng truyện trong kho
#   ./run_daily.sh --topic ho_hang_viet         # kiểu cũ: để Gemini tự nghĩ cốt theo chủ đề
#   ./run_daily.sh --format episodes            # chia 3 tập như 22/09 thay vì 1 video full
#   ./run_daily.sh --trend                      # kiểu cũ: bắt trend (stage 0) thay vì chủ đề
#   ./run_daily.sh --trope trong_sinh_bao_thu   # kiểu cũ: trope có sẵn trong config/tropes.yaml
#   ./run_daily.sh --upload                     # dựng xong đăng luôn lên YouTube
#
# Từ 24/09/2026 truyện lấy từ kho biên tập sẵn data/story_bank.json (--story auto,
# chọn theo ngày LÊN SÓNG chứ không phải ngày dựng). Hết truyện phù hợp thì rơi về
# --topic auto kiểu cũ và in cảnh báo. Chủ đề xoay vòng theo thứ trong tuần
# (AUDIOBOOK_TOPIC_ROTATION trong .env) và định dạng FULL (AUDIOBOOK_FORMAT, mặc
# định full): 1 video 35-45 phút có cold open + card kết, 2 thumbnail A/B, 2 Shorts
# từ 2 đoạn hài/sảng nhất. Với --upload: vào kho riêng tư rồi upload.release hẹn
# 20h cho tối trống gần nhất trong 7 ngày (chỉ dựng mới khi kho trống).
# --format episodes giữ nguyên dây chuyền 3 tập của 22/09.
#
# Mỗi lượt ghi log vào output/daily/<ngày>/. Lỗi ở bất kỳ stage nào cũng dừng ngay
# và bắn Telegram kèm phần cuối log của stage đó — trừ Stage 7 (short), stage này
# hỏng không được làm cả lượt chạy báo thất bại (xem chú thích ở Stage 7).

set -uo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$REPO_ROOT" || exit 1

# launchd chạy với PATH tối thiểu và không có locale — nạp lại cả hai, nếu không
# `uv` sẽ không tìm thấy và `sed` sẽ vỡ khi gặp tiếng Việt có dấu.
export PATH="/opt/homebrew/bin:/usr/local/bin:$HOME/.local/bin:$PATH"
export LANG="${LANG:-en_US.UTF-8}"
export LC_ALL="${LC_ALL:-en_US.UTF-8}"
export PYTHONIOENCODING=utf-8

# nvm cài node ngoài mọi thư mục hệ thống, và launchd không nạp shell profile — nên
# `npx` biến mất và Stage 4 chết khi gọi Remotion. Đã xảy ra thật: lượt hẹn giờ đầu
# tiên (09:00 ngày 04/09) chạy hết 61 phút TTS + ảnh rồi mới đổ ở stage 4 vì
# FileNotFoundError: 'npx'. Nạp nvm thay vì ghi cứng số hiệu bản node, để nâng cấp
# node không làm hỏng lịch chạy.
if ! command -v npx >/dev/null 2>&1 && [[ -s "$HOME/.nvm/nvm.sh" ]]; then
  # shellcheck source=/dev/null
  . "$HOME/.nvm/nvm.sh" --no-use >/dev/null 2>&1 || true
  nvm use default >/dev/null 2>&1 || true
fi

# Thiếu lệnh nào thì dừng NGAY, đừng đốt một tiếng đồng hồ rồi mới báo. Đây chính
# là bài học của lượt hỏng nói trên: lỗi nằm ở dòng đầu tiên nhưng lộ ra ở phút 61.
for _cmd in uv npx; do
  if ! command -v "$_cmd" >/dev/null 2>&1; then
    echo "Không tìm thấy lệnh '$_cmd' trong PATH. Lượt chạy dừng trước khi bắt đầu." >&2
    echo "PATH hiện tại: $PATH" >&2
    exit 3
  fi
done

# Cách gọi từng stage. Test tích hợp thay biến này bằng stage giả để kiểm tra
# dây chuyền parse stdout mà không phải chạy thật 50 phút.
RUNNER="${AUDIOBOOK_RUNNER:-uv run python -m}"

RUN_DATE="$(date +%Y-%m-%d)"
LOG_DIR="$REPO_ROOT/output/daily/$RUN_DATE"
mkdir -p "$LOG_DIR"
LOG_FILE="$LOG_DIR/run.log"
START_TS=$(date +%s)

# bash không tự nạp .env (python nạp qua load_dotenv): đọc riêng hai biến điều
# khiển dây chuyền. Biến môi trường đã đặt thì ưu tiên hơn .env.
env_get() {
  [[ -f "$REPO_ROOT/.env" ]] || return 0
  sed -n -E "s/^$1=[\"']?([^\"'#]*)[\"']?[[:space:]]*(#.*)?$/\1/p" "$REPO_ROOT/.env" | tail -1 | tr -d '[:space:]'
}
: "${AUDIOBOOK_FORMAT:=$(env_get AUDIOBOOK_FORMAT)}"
: "${AUDIOBOOK_TOPIC:=$(env_get AUDIOBOOK_TOPIC)}"
# Đánh giá kênh 19/11: 3-4 truyện/tuần và dừng Shorts "Trích đoạn".
# AUDIOBOOK_SHORTS: 0 = không Short; 1 = 3 trích đoạn kiểu cũ (stage 7, khung tĩnh);
# hook = một Short móc mỗi tập do bộ người que dựng (thử nghiệm 2 tuần từ 07/12).
: "${AUDIOBOOK_RELEASE_WEEKDAYS:=$(env_get AUDIOBOOK_RELEASE_WEEKDAYS)}"
: "${AUDIOBOOK_SHORTS:=$(env_get AUDIOBOOK_SHORTS)}"
USE_SHORTS="${AUDIOBOOK_SHORTS:-1}"
if [[ -z "$USE_SHORTS" ]]; then USE_SHORTS=1; fi
# 27/11/2026: cách dựng hình. frame = khung tĩnh + video nền (Remotion, mặc định);
# stickman = hoạt hình người que bằng bộ lệnh lemo/stickman/kit (vẽ ~150 tranh,
# 7,5-9,5 giờ) -- stage 3-7 thay bằng Stage 4s, stage 8/9 giữ nguyên.
: "${AUDIOBOOK_RENDERER:=$(env_get AUDIOBOOK_RENDERER)}"
RENDERER="${AUDIOBOOK_RENDERER:-frame}"
if [[ -z "$RENDERER" ]]; then RENDERER=frame; fi
: "${STICK_KIT:=$(env_get STICK_KIT)}"
STICK_KIT="${STICK_KIT:-$REPO_ROOT/../lemo/stickman/kit}"

TROPE_ID=""
TOPIC_ARG=""
STORY_ARG=""
DRY_RUN_PICK=0
# Stage 0 từ khóa (10/11): tìm cụm người xem đang gõ, dò kho, không có thì tự viết
# truyện mới. Tắt bằng --no-keywords hoặc AUDIOBOOK_KEYWORDS=0 trong môi trường.
USE_KEYWORDS="${AUDIOBOOK_KEYWORDS:-1}"
# Số ngày in ra khi --dry-run-pick.
DRY_RUN_PICK_DAYS="${AUDIOBOOK_PICK_DAYS:-7}"
USE_TREND=0
FORMAT="${AUDIOBOOK_FORMAT:-full}"
[[ -z "$FORMAT" ]] && FORMAT=full
# Mặc định chỉ dựng video, không đăng. Đăng lên YouTube cần token OAuth và một
# project đã qua audit của Google mới ra public được — không đáng để bật mặc định.
DO_UPLOAD=0
while [[ $# -gt 0 ]]; do
  case "$1" in
    --trope) TROPE_ID="${2:-}"; shift 2 ;;
    --topic) TOPIC_ARG="${2:-}"; shift 2 ;;
    --story) STORY_ARG="${2:-}"; shift 2 ;;
    --dry-run-pick) DRY_RUN_PICK=1; shift ;;
    --no-keywords) USE_KEYWORDS=0; shift ;;
    --format) FORMAT="${2:-}"; shift 2 ;;
    --trend) USE_TREND=1; shift ;;
    --upload) DO_UPLOAD=1; shift ;;
    --no-upload) shift ;;  # giữ lại cho tương thích, giờ đã là mặc định
    *) echo "Tham số không hiểu: $1" >&2; exit 2 ;;
  esac
done

case "$FORMAT" in
  full|episodes) ;;
  *) echo "--format phải là full hoặc episodes, nhận '$FORMAT'" >&2; exit 2 ;;
esac
case "$RENDERER" in
  frame|stickman) ;;
  *) echo "AUDIOBOOK_RENDERER phải là frame hoặc stickman, nhận '$RENDERER'" >&2; exit 2 ;;
esac
if [[ "$RENDERER" == "stickman" && "$FORMAT" != "full" ]]; then
  echo "AUDIOBOOK_RENDERER=stickman chỉ dựng được định dạng full." >&2; exit 2
fi
SOURCES=0
[[ -n "$TROPE_ID" ]] && SOURCES=$((SOURCES + 1))
[[ -n "$TOPIC_ARG" ]] && SOURCES=$((SOURCES + 1))
[[ -n "$STORY_ARG" ]] && SOURCES=$((SOURCES + 1))
[[ "$USE_TREND" -eq 1 ]] && SOURCES=$((SOURCES + 1))
if (( SOURCES > 1 )); then
  echo "--trope, --topic, --story và --trend loại trừ nhau, chỉ chọn một." >&2
  exit 2
fi
# Mặc định từ 24/09: lấy truyện từ kho. Kho hết truyện phù hợp thì rơi về
# --topic auto ở đoạn chọn nguồn bên dưới.
if (( SOURCES == 0 )); then
  STORY_ARG="${AUDIOBOOK_STORY:-auto}"
fi

# --dry-run-pick: chỉ xem lịch, không dựng gì, không đụng output/daily.
if [[ "$DRY_RUN_PICK" -eq 1 ]]; then
  echo "Lịch truyện $DRY_RUN_PICK_DAYS ngày tới (không dựng gì):"
  $RUNNER scripts.story_bank --upcoming "$DRY_RUN_PICK_DAYS"
  exit $?
fi

log() { echo "[$(date +%H:%M:%S)] $*" | tee -a "$LOG_FILE"; }

human_duration() {
  printf '%dh%02dm' $(($1 / 3600)) $((($1 % 3600) / 60))
}

notify_failure() {
  local stage="$1" detail_file="$2"
  $RUNNER notify.cli failure \
    --stage "$stage" --log "$LOG_FILE" --detail-file "$detail_file" \
    >>"$LOG_FILE" 2>&1 || log "CẢNH BÁO: không gửi được thông báo Telegram."
}

# run_stage <tên stage> <file log riêng của stage> <lệnh...>
run_stage() {
  local stage="$1" out_file="$2"; shift 2
  log "▶ $stage"
  if ! "$@" >"$out_file" 2>&1; then
    cat "$out_file" >>"$LOG_FILE"
    log "✖ $stage THẤT BẠI"
    notify_failure "$stage" "$out_file"
    exit 1
  fi
  cat "$out_file" >>"$LOG_FILE"
}

# extract <ERE có đúng 1 nhóm bắt, khớp cả dòng> <file> -> in ra giá trị (có thể rỗng)
# Dùng [^[:space:]] chứ không dùng \S: sed trên macOS là BSD, không hiểu \S.
extract() {
  sed -n -E "s|^$1\$|\1|p" "$2" | tail -1
}

# require <giá trị> <tên stage> <file log> — thoát nếu rỗng.
# Phải gọi ở thân script chứ không lồng trong $( ): `exit` bên trong command
# substitution chỉ thoát subshell, script vẫn chạy tiếp với biến rỗng.
require() {
  if [[ -z "$1" ]]; then
    log "✖ Không đọc được đường dẫn kết quả từ $2"
    notify_failure "$2 (không parse được output)" "$3"
    exit 1
  fi
}

log "=== Bắt đầu lượt chạy $RUN_DATE (định dạng: $FORMAT) ==="

# --- Ngày đăng (19/11/2026) --------------------------------------------------
# Lượt tự động (--upload) chỉ chạy vào các thứ trong AUDIOBOOK_RELEASE_WEEKDAYS
# (0 = Thứ 2 ... 6 = Chủ nhật): 3-4 truyện/tuần, mỗi ngày đăng một truyện. Dựng
# tay (--story N, không --upload) vẫn chạy mọi ngày.
if [[ "$DO_UPLOAD" -eq 1 && -n "$AUDIOBOOK_RELEASE_WEEKDAYS" ]]; then
  DOW=$(( $(date +%u) - 1 ))
  if [[ ",$AUDIOBOOK_RELEASE_WEEKDAYS," != *",$DOW,"* ]]; then
    log "Hôm nay không phải ngày đăng (thứ $(date +%u); AUDIOBOOK_RELEASE_WEEKDAYS=$AUDIOBOOK_RELEASE_WEEKDAYS). Bỏ qua lượt chạy."
    exit 0
  fi
fi

# --- Kho video và lịch 7 ngày (05/11/2026) -----------------------------------
# Có --upload và định dạng full: trước khi dựng gì, bỏ hẹn video nào hẹn quá 7
# ngày (về kho riêng tư) rồi hẹn ĐÚNG MỘT video trong kho cho tối trống gần
# nhất. Hẹn được, hoặc lịch 7 ngày đã kín, thì thôi -- chỉ dựng truyện mới khi
# kho trống (mã thoát 3). Đánh giá kênh 05/11: tải lên hàng loạt + hẹn sẵn 30
# ngày là một trong các nguyên nhân phân phối về 0.
if [[ "$DO_UPLOAD" -eq 1 && "$FORMAT" == "full" ]]; then
  RELEASE_LOG="$LOG_DIR/00-release.log"
  log "▶ Kho & lịch 7 ngày"
  $RUNNER upload.release >"$RELEASE_LOG" 2>&1
  RELEASE_CODE=$?
  cat "$RELEASE_LOG" >>"$LOG_FILE"
  if (( RELEASE_CODE == 0 )); then
    log "✔ Kho còn video: không dựng truyện mới hôm nay."
    exit 0
  elif (( RELEASE_CODE != 3 )); then
    log "✖ Kho & lịch 7 ngày THẤT BẠI"
    notify_failure "Kho & lịch 7 ngày" "$RELEASE_LOG"
    exit 1
  fi
  log "Kho trống: dựng truyện mới."
fi

# --- Stage 0: chọn chủ đề -----------------------------------------------------
TOPIC_ID=""
STORY_ID=""
if [[ -n "$STORY_ARG" ]]; then
  # `auto` để scripts.story_bank chọn theo ngày lên sóng; mã thoát 3 nghĩa là
  # kho không còn truyện phù hợp (khác lỗi thật), khi đó rơi về --topic auto.
  if [[ "$STORY_ARG" == "auto" && "$USE_KEYWORDS" != "0" ]]; then
    # Stage 0 từ khóa: mã thoát 3 = không cụm nào đạt ngưỡng (rơi về kho, không
    # phải lỗi); lỗi khác cũng chỉ cảnh báo rồi rơi về kho -- lượt dựng không được
    # chết vì mạng gợi ý hay mô hình trục trặc.
    KW_LOG="$LOG_DIR/00-keywords.log"
    log "▶ Stage 0: Từ khóa xu hướng"
    if $RUNNER keywords.cli >"$KW_LOG" 2>&1; then
      STORY_ID="$(extract 'Truyện: ([0-9]+)' "$KW_LOG")"
      KW_PHRASE="$(extract 'Từ khóa: (.+)' "$KW_LOG")"
      KW_SOURCE="$(extract 'Nguồn: (.+)' "$KW_LOG")"
      if [[ -n "$STORY_ID" ]]; then
        log "Từ khóa hôm nay: $KW_PHRASE (truyện $KW_SOURCE #$STORY_ID)"
      else
        log "CẢNH BÁO: stage 0 không in id truyện, chọn trong kho như cũ."
        cat "$KW_LOG" >>"$LOG_FILE" 2>/dev/null || true
      fi
    else
      KW_CODE=$?
      if (( KW_CODE == 3 )); then
        log "Không có cụm từ khóa đạt ngưỡng, chọn trong kho như cũ."
      else
        log "CẢNH BÁO: stage 0 từ khóa lỗi (mã $KW_CODE), chọn trong kho như cũ."
        cat "$KW_LOG" >>"$LOG_FILE" 2>/dev/null || true
      fi
    fi
  fi
  if [[ "$STORY_ARG" == "auto" && -z "$STORY_ID" ]]; then
    PICK_LOG="$LOG_DIR/00-pick.log"
    if STORY_ID="$($RUNNER scripts.story_bank --pick 2>"$PICK_LOG")"; then
      STORY_ID="${STORY_ID//[[:space:]]/}"
    else
      PICK_CODE=$?
      STORY_ID=""
      if (( PICK_CODE == 3 )); then
        log "CẢNH BÁO: kho truyện không còn truyện phù hợp, quay về --topic auto."
        TOPIC_ARG="${AUDIOBOOK_TOPIC:-auto}"
        STORY_ARG=""
      else
        log "CẢNH BÁO: không đọc được kho truyện (mã $PICK_CODE), quay về --topic auto."
        cat "$PICK_LOG" >>"$LOG_FILE" 2>/dev/null || true
        TOPIC_ARG="${AUDIOBOOK_TOPIC:-auto}"
        STORY_ARG=""
      fi
    fi
  elif [[ "$STORY_ARG" != "auto" ]]; then
    STORY_ID="$STORY_ARG"
  fi
fi

if [[ -n "$STORY_ID" ]]; then
  STAGE1_ARGS=(--story "$STORY_ID")
  SLUG="story-$STORY_ID"
  log "Truyện từ kho: #$STORY_ID"
elif [[ -n "$TOPIC_ARG" ]]; then
  # Chủ đề trọng tâm: không cần bắt trend. `auto` được scripts.cli giải thành id
  # theo thứ trong tuần; id thật đọc lại từ log stage 1 ("Chủ đề: <id>").
  STAGE1_ARGS=(--topic "$TOPIC_ARG")
  SLUG="$TOPIC_ARG"
  log "Chủ đề: $TOPIC_ARG"
elif [[ "$USE_TREND" -eq 1 ]]; then
  TREND_LOG="$LOG_DIR/00-trend.log"
  run_stage "Stage 0: Bắt trend" "$TREND_LOG" $RUNNER trend.cli
  IDEA_FILE="$(extract 'Đã lưu ý tưởng: (.+\.txt)' "$TREND_LOG")"
  require "$IDEA_FILE" "Stage 0: Bắt trend" "$TREND_LOG"
  SLUG="$(extract 'Slug: (.+)' "$TREND_LOG")"
  require "$SLUG" "Stage 0: Bắt trend" "$TREND_LOG"
  STAGE1_ARGS=(--idea-file "$IDEA_FILE" --label "$SLUG")
  log "Chủ đề hôm nay: $SLUG"
else
  SLUG="$TROPE_ID"
  STAGE1_ARGS=("$TROPE_ID")
  log "Dùng trope chỉ định: $TROPE_ID"
fi

# --- Stage 1: kịch bản --------------------------------------------------------
SCRIPT_LOG="$LOG_DIR/01-script.log"
run_stage "Stage 1: Kịch bản" "$SCRIPT_LOG" $RUNNER scripts.cli "${STAGE1_ARGS[@]}" --format "$FORMAT"
SCRIPT_PATH="$(extract 'Đã lưu kịch bản: ([^[:space:]]+\.json).*' "$SCRIPT_LOG")"
require "$SCRIPT_PATH" "Stage 1: Kịch bản" "$SCRIPT_LOG"
# Chế độ kho cũng cần chủ đề thật (playlist theo chủ đề ở stage 8, --slug cho
# notify): truyện trong kho có sẵn trường topic, stage 1 in ra như chế độ --topic.
if [[ -n "$TOPIC_ARG" || -n "$STORY_ID" ]]; then
  TOPIC_ID="$(extract 'Chủ đề: ([a-z_]+)' "$SCRIPT_LOG")"
  require "$TOPIC_ID" "Stage 1: Kịch bản" "$SCRIPT_LOG"
  SLUG="$TOPIC_ID"
  log "Chủ đề hôm nay: $TOPIC_ID"
fi

# --- Stage 2: TTS -------------------------------------------------------------
TTS_LOG="$LOG_DIR/02-tts.log"
run_stage "Stage 2: TTS" "$TTS_LOG" $RUNNER tts.cli "$SCRIPT_PATH"
AUDIO_JSON="$(extract 'Metadata: ([^[:space:]]+\.json)' "$TTS_LOG")"
require "$AUDIO_JSON" "Stage 2: TTS" "$TTS_LOG"

# --- Stage 4s: người que (27/11/2026) -----------------------------------------
# AUDIOBOOK_RENDERER=stickman: kịch bản + giọng đọc của stage 1-2 giao cho bộ lệnh
# lemo/stickman/kit: import (thư mục truyện, bảng câu) rồi auto (mô hình viết
# phân cảnh, vẽ ~150 tranh, dựng, kiểm, soạn bộ tệp đăng). Không có stage 3, 5,
# 6, 7: `auto` in ra đúng các dòng mà stage 4/5/6 in (Danh sách:, Video full đã
# đổi tên:, Đã lưu thumbnail:, Đã render N video) để phần sau không phải đổi.
# Chế độ này bỏ bước xem từng tranh và gán miệng (cần mắt người).
EPISODES_MANIFEST=""
IMAGES_JSON=""
SHORT_COUNT=""
SHORTS_PREFIX=""
if [[ "$RENDERER" == "stickman" ]]; then
  if [[ ! -x "$STICK_KIT/stick" ]]; then
    log "✖ Không thấy bộ lệnh người que ở $STICK_KIT/stick (đặt STICK_KIT trong .env)"
    notify_failure "Stage 4s: Người que" "$LOG_FILE"
    exit 1
  fi
  STICK_SLUG="story-${STORY_ID:-$SLUG}-$(date +%Y%m%d-%H%M%S)"
  STICK_IMPORT_ARGS=(import "$STICK_SLUG" --script "$SCRIPT_PATH" --audio "$AUDIO_JSON")
  [[ -n "$STORY_ID" ]] && STICK_IMPORT_ARGS+=(--story-id "$STORY_ID")
  run_stage "Stage 4s: Người que (import)" "$LOG_DIR/04s-import.log" "$STICK_KIT/stick" "${STICK_IMPORT_ARGS[@]}"
  STICK_LOG="$LOG_DIR/04s-stickman.log"
  run_stage "Stage 4s: Người que (auto)" "$STICK_LOG" "$STICK_KIT/stick" auto "$STICK_SLUG"
  METADATA_INDEX="$(extract 'Danh sách: ([^[:space:]]+\.json)' "$STICK_LOG")"
  require "$METADATA_INDEX" "Stage 4s: Người que" "$STICK_LOG"
  FINAL_VIDEO="$(extract 'Video full đã đổi tên: ([^[:space:]]+\.mp4)' "$STICK_LOG")"
  require "$FINAL_VIDEO" "Stage 4s: Người que" "$STICK_LOG"
  THUMBNAIL_PATH="$(extract 'Đã lưu thumbnail: ([^[:space:]]+\.png)' "$STICK_LOG")"
  require "$THUMBNAIL_PATH" "Stage 4s: Người que" "$STICK_LOG"
  EPISODE_COUNT="$(extract 'Đã render ([0-9]+) video vào .+' "$STICK_LOG")"
  require "$EPISODE_COUNT" "Stage 4s: Người que" "$STICK_LOG"
  TITLE="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1], encoding="utf-8"))["story_title"])' "$METADATA_INDEX")"
  log "Người que xong: $FINAL_VIDEO (tranh lỗi chưa soát; xem bằng kit/stick sheet $STICK_SLUG)"
  # 07/12/2026: AUDIOBOOK_SHORTS=hook -- mỗi tập MỘT Short móc (cảnh tiêu đề 30 giây,
  # tiêu đề và mô tả riêng) do bộ người que dựng lúc package; tiền tố nằm trong chỉ
  # mục. Feed Shorts là nơi duy nhất YouTube còn phát kênh này (chẩn đoán 07/12).
  if [[ "$USE_SHORTS" == "hook" ]]; then
    SHORTS_PREFIX="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1], encoding="utf-8")).get("shorts_prefix") or "")' "$METADATA_INDEX")"
    if [[ -n "$SHORTS_PREFIX" ]]; then
      SHORT_COUNT=1
      log "Short móc: ${SHORTS_PREFIX}-part-01.mp4"
    else
      log "CẢNH BÁO: AUDIOBOOK_SHORTS=hook nhưng bộ người que không dựng Short nào (story.json thiếu \"shorts\")."
    fi
  fi
else
# --- Stage 3: ảnh nền ---------------------------------------------------------
# Có video trong assets/backgrounds/ thì BỎ HẲN stage 3: video dài và short đều
# dựng trên video nền (episodes/backgrounds.py), ảnh sinh ra không ai xem mà
# tốn ~30 phút mỗi truyện -- gần nửa thời gian cả lượt. Thư mục trống thì sinh
# ảnh như cũ, giữ đường lui.
#
# IMAGES_ARGS rỗng hay một phần tử; khai triển bằng ${arr[@]+"${arr[@]}"}
# chứ không phải "${arr[@]}": /bin/bash của macOS là 3.2, mảng rỗng dưới set -u
# ở đó là lỗi "unbound variable" làm chết cả lượt.
shopt -s nullglob nocaseglob
BG_VIDEOS=("$REPO_ROOT"/assets/backgrounds/*.mp4)
shopt -u nullglob nocaseglob
IMAGES_JSON=""
IMAGES_ARGS=()
if [[ ${#BG_VIDEOS[@]} -gt 0 ]]; then
  log "Bỏ Stage 3: dựng trên ${#BG_VIDEOS[@]} video nền trong assets/backgrounds/"
else
  IMAGES_LOG="$LOG_DIR/03-images.log"
  # Stage 3 cần mốc câu của stage 2 để chia mỗi chương thành cảnh ~50s.
  run_stage "Stage 3: Ảnh nền" "$IMAGES_LOG" $RUNNER images.cli "$SCRIPT_PATH" "$AUDIO_JSON"
  IMAGES_JSON="$(extract 'Metadata: ([^[:space:]]+\.json)' "$IMAGES_LOG")"
  require "$IMAGES_JSON" "Stage 3: Ảnh nền" "$IMAGES_LOG"
  IMAGES_ARGS=("$IMAGES_JSON")
fi

# --- Stage 4: render ----------------------------------------------------------
# full (mặc định từ 24/09): 1 video cả truyện = cold open 20-30s từ đoạn sảng
# nhất + mọi chương + card kết 8s (episodes/full.py). episodes (22/09): cắt 3
# tập theo episodes/plan.py. Cả hai ghi manifest mà stage 5/6/8 đọc (có trường
# "format" và "topic").
VIDEO_LOG="$LOG_DIR/04-episodes.log"
run_stage "Stage 4: Render video" "$VIDEO_LOG" \
  $RUNNER episodes.cli "$SCRIPT_PATH" "$AUDIO_JSON" ${IMAGES_ARGS[@]+"${IMAGES_ARGS[@]}"} --format "$FORMAT"
EPISODES_MANIFEST="$(extract 'Manifest: ([^[:space:]]+\.json)' "$VIDEO_LOG")"
require "$EPISODES_MANIFEST" "Stage 4: Render video" "$VIDEO_LOG"
EPISODE_COUNT="$(extract 'Đã render ([0-9]+) [^[:space:]]+ vào .+' "$VIDEO_LOG")"
require "$EPISODE_COUNT" "Stage 4: Render video" "$VIDEO_LOG"

# --- Stage 5: thumbnail -------------------------------------------------------
# Kịch bản chủ đề: layout "linh vật sticker + cả câu tiêu đề", bản A + bản B
# (-thumbnail-b.png cho Test & compare). Chế độ tập: thêm badge "TẬP N/3".
THUMB_LOG="$LOG_DIR/05-thumbnail.log"
run_stage "Stage 5: Thumbnail" "$THUMB_LOG" \
  $RUNNER thumbnail.cli "$SCRIPT_PATH" --episodes "$EPISODES_MANIFEST"
THUMBNAIL_PATH="$(extract 'Đã lưu thumbnail: ([^[:space:]]+\.png)' "$THUMB_LOG")"
require "$THUMBNAIL_PATH" "Stage 5: Thumbnail" "$THUMB_LOG"

# --- Stage 6: SEO metadata ----------------------------------------------------
# Một lần Gemini cho cả truyện, rồi tiêu đề/mô tả/bình luận ghim cho từng tập;
# đổi tên mp4 từng tập sang slug SEO. Danh sách tập nằm trong METADATA_INDEX.
META_LOG="$LOG_DIR/06-metadata.log"
run_stage "Stage 6: SEO Metadata" "$META_LOG" \
  $RUNNER metadata.cli "$SCRIPT_PATH" --episodes "$EPISODES_MANIFEST"
METADATA_INDEX="$(extract 'Danh sách: ([^[:space:]]+\.json)' "$META_LOG")"
require "$METADATA_INDEX" "Stage 6: SEO Metadata" "$META_LOG"
# Video chính của lượt chạy (bản full, hoặc tập 1) sau khi đổi tên: dùng cho thông báo.
if [[ "$FORMAT" == "full" ]]; then
  FINAL_VIDEO="$(extract 'Video full đã đổi tên: ([^[:space:]]+\.mp4)' "$META_LOG")"
else
  FINAL_VIDEO="$(extract 'Video tập 1 đã đổi tên: ([^[:space:]]+\.mp4)' "$META_LOG")"
fi
require "$FINAL_VIDEO" "Stage 6: SEO Metadata" "$META_LOG"

TITLE="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1], encoding="utf-8"))["story_title"])' "$METADATA_INDEX")"

# --- Stage 7: series short (không chặn lượt chạy nếu hỏng) --------------------
# Lúc này video dài, thumbnail và metadata SEO đã dựng xong hết. Stage này chỉ
# cắt file audio đã có sẵn theo mốc câu (không gọi Gemini, không TTS lại), nhưng
# vẫn có thể hỏng vì lý do khác (Remotion, props sai...) — một short hỏng không
# được làm một tập đã thành công báo thành lượt chạy thất bại. Vì vậy stage này
# KHÔNG dùng run_stage/require: lỗi chỉ ghi log cảnh báo, không gọi
# notify_failure, không exit.
SHORT_LOG="$LOG_DIR/07-short.log"
SHORT_COUNT=""
SHORTS_PREFIX=""
if [[ "$USE_SHORTS" == "1" ]]; then
log "▶ Stage 7: Short"
# --script: kịch bản chủ đề có 3 đoạn hài/sảng (short_beats) -> 3 Shorts mở bằng
# câu thoại đó; kịch bản cũ không có thì shorts.cli rải 3 trích đoạn như trước.
if $RUNNER shorts.cli "$AUDIO_JSON" ${IMAGES_ARGS[@]+"${IMAGES_ARGS[@]}"} --script "$SCRIPT_PATH" >"$SHORT_LOG" 2>&1; then
  cat "$SHORT_LOG" >>"$LOG_FILE"
  SHORT_COUNT="$(extract 'Đã render ([0-9]+) short vào .+' "$SHORT_LOG")"
  if [[ -z "$SHORT_COUNT" ]]; then
    log "CẢNH BÁO: Stage 7: Short chạy xong nhưng không đọc được số phần kết quả. Xem $SHORT_LOG"
  fi
else
  cat "$SHORT_LOG" >>"$LOG_FILE"
  log "CẢNH BÁO: Stage 7: Short THẤT BẠI, nhưng video dài vẫn ổn, không dừng lượt chạy. Xem $SHORT_LOG"
  log "  Dựng lại tay: $RUNNER shorts.cli \"$AUDIO_JSON\" $IMAGES_JSON --script \"$SCRIPT_PATH\""
fi

# --- Stage 7b: clip TikTok 3-5 phút (không chặn lượt chạy nếu hỏng) ----------
# Đoạn kịch tính nhất truyện, Claude chọn (shorts/tiktok.py). Ra
# output/tiktok/<trope>-<ts>.mp4 + .txt caption; đăng TikTok là việc tay. Cùng
# luật với stage 7: video dài đã xong, clip phụ hỏng không làm hỏng lượt chạy.
TIKTOK_LOG="$LOG_DIR/07b-tiktok.log"
log "▶ Stage 7b: TikTok"
if $RUNNER shorts.tiktok "$AUDIO_JSON" --script "$SCRIPT_PATH" >"$TIKTOK_LOG" 2>&1; then
  cat "$TIKTOK_LOG" >>"$LOG_FILE"
else
  cat "$TIKTOK_LOG" >>"$LOG_FILE"
  log "CẢNH BÁO: Stage 7b: TikTok THẤT BẠI, video dài và short vẫn ổn. Xem $TIKTOK_LOG"
  log "  Dựng lại tay: $RUNNER shorts.tiktok \"$AUDIO_JSON\" --script \"$SCRIPT_PATH\""
fi

# Ghi tiền tố short vào chỉ mục metadata. Stage 7 đặt tên short theo một dấu
# thời gian RIÊNG, lệch dấu thời gian của chỉ mục (stage 6) vài phút, nên về sau
# không thể dò ngược từ chỉ mục ra bộ short -- dò theo giờ là rủi ro đăng nhầm
# short của truyện khác lên kênh. Ghi NGAY ĐÂY chứ không ở stage 8, vì lượt dựng
# không kèm --upload (lịch 09:00 hằng ngày) thoát ngay bên dưới.
SHORTS_PREFIX="$(extract 'Đã render short: (.+)-part-01\.mp4' "$SHORT_LOG")"
if [[ -n "$SHORTS_PREFIX" && -n "$METADATA_INDEX" ]]; then
  $RUNNER scripts.post_shorts --record "$METADATA_INDEX" "$SHORTS_PREFIX" \
    >>"$LOG_FILE" 2>&1 || log "CẢNH BÁO: không ghi được shorts_prefix vào $METADATA_INDEX"
fi
else
  # Đánh giá kênh 19/11: ~500 Shorts "Trích đoạn" cùng khuôn là dấu hiệu sản xuất
  # hàng loạt -> AUDIOBOOK_SHORTS=0 bỏ hẳn stage 7, 7b; stage 8 không có --shorts-prefix.
  # hook (07/12): Short móc chỉ có ở cách dựng người que, khung tĩnh không dựng short nào.
  log "Bỏ Stage 7/7b: Shorts tắt (AUDIOBOOK_SHORTS=$USE_SHORTS)."
fi

fi

# Đánh dấu truyện đã dựng. Không làm thì kho vẫn coi truyện này chưa dùng, và
# lượt --story auto hôm sau chọn lại đúng nó, dựng lại từ đầu -- lượt 28/09 mất
# gần 2 tiếng như thế rồi đổ ở stage 6 vì tên file trùng. Lúc đăng, stage 8 nâng
# trạng thái lên "published" kèm video_id.
if [[ -n "$STORY_ID" ]]; then
  $RUNNER scripts.story_bank --mark-used "$STORY_ID" \
    >>"$LOG_FILE" 2>&1 || log "CẢNH BÁO: không đánh dấu được truyện #$STORY_ID là đã dựng"
fi

if [[ "$DO_UPLOAD" -eq 0 ]]; then
  DURATION="$(human_duration $(($(date +%s) - START_TS)))"
  log "✔ Đã dựng xong sau $DURATION. Video: $FINAL_VIDEO"
  if [[ "$FORMAT" == "full" ]]; then
    log "  Full: $EPISODE_COUNT video trong output/episodes (metadata: $METADATA_INDEX)"
  else
    log "  Tập: $EPISODE_COUNT tập trong output/episodes (metadata: $METADATA_INDEX)"
  fi
  [[ -n "$SHORT_COUNT" ]] && log "  Short: $SHORT_COUNT trích đoạn trong output/shorts"
  $RUNNER notify.cli success \
    --title "$TITLE" \
    --video "$FINAL_VIDEO" \
    --slug "$SLUG" \
    --duration "$DURATION" >>"$LOG_FILE" 2>&1 || \
    log "CẢNH BÁO: video đã dựng xong nhưng không gửi được thông báo."
  exit 0
fi

# --- Stage 8: upload YouTube (chỉ khi có --upload) ---------------------------
# full: 1 video private + publishAt 20h, thêm vào playlist CHỦ ĐỀ, bình luận câu
# hỏi chọn phe, 3 Shorts trỏ về video full; ghi video_id/publishAt vào
# output/metadata/index.jsonl. episodes: 3 tập hẹn giờ 20h mỗi ngày một tập như
# 22/09. Ghim bình luận vẫn làm tay trong Studio.
UPLOAD_LOG="$LOG_DIR/08-upload.log"
UPLOAD_ARGS=("$METADATA_INDEX")
[[ -n "$SHORTS_PREFIX" ]] && UPLOAD_ARGS+=(--shorts-prefix "$SHORTS_PREFIX")
# full: vào KHO (riêng tư, không hẹn giờ); Stage 9 mới hẹn giờ từ kho.
[[ "$FORMAT" == "full" ]] && UPLOAD_ARGS+=(--no-schedule)
run_stage "Stage 8: Upload YouTube" "$UPLOAD_LOG" \
  $RUNNER upload.episodes_cli "${UPLOAD_ARGS[@]}"
VIDEO_URL="$(extract 'Đã upload: ([^[:space:]]+)' "$UPLOAD_LOG")"
require "$VIDEO_URL" "Stage 8: Upload YouTube" "$UPLOAD_LOG"

# --- Stage 9: hẹn giờ từ kho (chỉ full) --------------------------------------
if [[ "$FORMAT" == "full" ]]; then
  run_stage "Stage 9: Hẹn giờ từ kho" "$LOG_DIR/09-release.log" $RUNNER upload.release
fi

DURATION="$(human_duration $(($(date +%s) - START_TS)))"
log "✔ Hoàn thành: $VIDEO_URL ($DURATION)"

$RUNNER notify.cli success \
  --title "$TITLE" \
  --video "$FINAL_VIDEO" \
  --url "$VIDEO_URL" \
  --slug "$SLUG" \
  --duration "$DURATION" >>"$LOG_FILE" 2>&1 || \
  log "CẢNH BÁO: video đã lên nhưng không gửi được thông báo."
