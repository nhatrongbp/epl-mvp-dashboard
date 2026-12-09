"""MOTM Vote QA Lab — Streamlit UI.

Run with:
    streamlit run vote/app.py
"""

from __future__ import annotations

import copy
import csv
import io
import json
import sys
import time
from dataclasses import replace
from pathlib import Path

# Make imports work whether Streamlit is started from the repo root or from
# vote directly.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import streamlit as st  # noqa: E402

import config  # noqa: E402
import discovery  # noqa: E402
import edge  # noqa: E402
import monitor_presence  # noqa: E402
import monterosa  # noqa: E402
import profiles  # noqa: E402
import scan_animation  # noqa: E402
import transport  # noqa: E402
from attack import VoteJob  # noqa: E402
from state import ToolState  # noqa: E402
from utils import (  # noqa: E402
    fmt_countdown,
    fmt_local,
    fmt_utc,
    now_ts,
    percent,
    safe_json,
)

TOOL_VERSION = "0.6.0"

BASE_DIR = Path(__file__).resolve().parents[1]
ASSETS_DIR = BASE_DIR / "assets"
CURSED_LOGO_PATH = ASSETS_DIR / "logo_cursed.png"

STATUS_LABELS = {
    "open": "🟢 ĐANG MỞ",
    "extra": "🟠 EXTRA TIME",
    "closed": "🔴 ĐÃ ĐÓNG",
    "scheduled": "🟡 SẮP MỞ",
    "unknown": "⚪ CHƯA RÕ",
}
STATUS_ORDER = {"open": 0, "extra": 1, "scheduled": 2, "closed": 3, "unknown": 4}

st.set_page_config(
    page_title="MOTM Vote QA Lab",
    page_icon="⚽",
    layout="wide",
    initial_sidebar_state="expanded",
)


@st.cache_resource(show_spinner=False)
def get_store() -> ToolState:
    return ToolState()


store = get_store()

# The Vote Tool page is now active for this session; restart any monitors that
# were stopped when the user previously left the page.
monitor_presence.activate_current_page()
store.sync_monitors()


# ---------------------------------------------------------------------------
# Shared rendering helpers
# ---------------------------------------------------------------------------


def live_view(poll: dict) -> dict:
    poll = copy.deepcopy(poll)
    return discovery.finalise_poll(poll)


def render_vote_sidebar_logo() -> None:
    """Render the cursed MOTM logo at the top of the sidebar."""
    logo_cols = st.columns([1, 2, 1])
    with logo_cols[1]:
        st.image(str(CURSED_LOGO_PATH), width="stretch")


def current_status_text(poll: dict) -> str:
    status = poll.get("status", "unknown")
    label = STATUS_LABELS.get(status, status)
    now = now_ts()
    start = poll.get("start_at")
    end = poll.get("end_at")
    extra_until = poll.get("status_extra_until")
    if status == "open" and end:
        return f"{label} · còn {fmt_countdown(end - now)}"
    if status == "extra" and extra_until:
        return f"{label} · còn {fmt_countdown(extra_until - now)}"
    if status == "scheduled" and start:
        return f"{label} · mở sau {fmt_countdown(start - now)}"
    if status == "closed" and end:
        return f"{label} · đóng lúc {fmt_local(end, with_seconds=False)}"
    return label


def option_rows(poll: dict) -> list[dict]:
    counts = poll.get("counts") or {}
    votes = list(counts.get("votes") or [])
    pcts = list(counts.get("percentages") or [])
    options = list(poll.get("options") or [])
    if not options and votes:
        options = [
            {
                "index": index + 1,
                "name": f"Option {index + 1}",
                "team": "",
                "position": "",
            }
            for index in range(len(votes))
        ]
    total = max(len(options), len(votes), len(pcts))
    while len(votes) < total:
        votes.append(0)
    while len(pcts) < total:
        pcts.append(percent(votes[len(pcts)], sum(votes)))
    while len(options) < total:
        options.append(
            {
                "index": len(options) + 1,
                "name": f"Option {len(options) + 1}",
                "team": "",
                "position": "",
            }
        )
    leader = max(votes) if votes else 0
    rows = []
    for index, option in enumerate(options):
        vote = votes[index] if index < len(votes) else 0
        pct = pcts[index] if index < len(pcts) else percent(vote, sum(votes))
        name = option.get("name") or f"Option {option.get('index', index + 1)}"
        if leader and vote == leader:
            name = f"🏆 {name}"
        rows.append(
            {
                "#": option.get("index", index + 1),
                "Cầu thủ": name,
                "Đội": option.get("team") or "",
                "Vị trí": option.get("position") or "",
                "Votes": vote,
                "%": float(pct),
            }
        )
    return rows


def render_option_table(poll: dict) -> None:
    rows = option_rows(poll)
    if not rows:
        st.info("Chưa lấy được danh sách option cho poll này.")
        return
    st.dataframe(
        rows,
        hide_index=True,
        width="stretch",
        column_config={
            "#": st.column_config.NumberColumn("#", width="small"),
            "Votes": st.column_config.NumberColumn("Votes", width="small"),
            "%": st.column_config.ProgressColumn(
                "%",
                min_value=0,
                max_value=100,
                format="%.1f%%",
                width="medium",
            ),
        },
    )


def id_line(label: str, value) -> None:
    st.caption(label)
    st.code(str(value) if value is not None else "—", language=None)


def monitor_text(store: ToolState, event_id: str) -> str:
    if not store.monitors_are_enabled():
        return "monitor realtime đang tắt"
    status = store.monitor_status_snapshot().get(event_id) or {}
    state = status.get("state")
    if state == "connected":
        last = status.get("last_frame_at")
        if last:
            return f"live · dữ liệu cuối {fmt_local(last, with_seconds=False)}"
        return "live · đã kết nối"
    if state == "connecting":
        return "đang kết nối…"
    if state == "error":
        return f"lỗi monitor: {status.get('error')}"
    if state == "capped":
        return f"chưa theo dõi (tối đa {config.MAX_MONITORS} monitor)"
    if state == "stopped":
        return "đã dừng theo dõi"
    return "chưa theo dõi"


def select_poll(key: str) -> None:
    st.session_state.selected_poll_key = key
    st.rerun(scope="app")


def render_poll_card(poll: dict, store: ToolState, compact: bool = False) -> None:
    key = store.key(poll["event_id"], poll["poll_id"])
    question = poll.get("question") or poll.get("event_name") or "(không tên)"
    counts = poll.get("counts") or {}
    total = counts.get("total") or 0
    voters = counts.get("voters") or 0
    source = counts.get("source") or poll.get("source") or "unknown"
    status = poll.get("status", "unknown")

    selected = st.session_state.get("selected_poll_key") == key
    title = f"{current_status_text(poll)} — {question}"
    if selected:
        title = "✅ " + title
    st.markdown(f"#### {title}")
    if poll.get("team_a") or poll.get("team_b"):
        st.caption(f"{poll.get('team_a') or '?'} vs {poll.get('team_b') or '?'}")

    top = st.columns([2, 2, 1.1, 1.1])
    with top[0]:
        id_line("eventId", poll.get("event_id"))
    with top[1]:
        id_line("pollId", poll.get("poll_id"))
    with top[2]:
        id_line("element UUID", poll.get("element_uuid"))
    with top[3]:
        id_line("nguồn", "Live WS" if source == "live" else "History CDN")

    meta = st.columns([2, 2, 2, 2])
    with meta[0]:
        st.metric("Tổng votes", f"{total:,}")
    with meta[1]:
        st.metric("Voters", f"{voters:,}")
    with meta[2]:
        st.metric("Revision", counts.get("revision") or "—")
    with meta[3]:
        st.metric("Theo dõi", monitor_text(store, poll["event_id"]))

    st.caption(
        f"Mở: {fmt_local(poll.get('start_at'))} · "
        f"Đóng: {fmt_local(poll.get('end_at'))} · "
        f"Extra: {poll.get('extra_time', config.DEFAULT_EXTRA_TIME)}s · "
        f"Cập nhật: {fmt_local(counts.get('updated_at'))}"
    )
    render_option_table(poll)

    if not compact:
        buttons = st.columns([1.2, 1.2, 3])
        with buttons[0]:
            if st.button(
                "Chọn poll này",
                key=f"pick_{key}",
                type="primary" if not selected else "secondary",
                width="stretch",
            ):
                select_poll(key)
        with buttons[1]:
            if poll.get("status") in ("open", "extra"):
                if st.button(
                    "Theo dõi live",
                    key=f"watch_{key}",
                    width="stretch",
                ):
                    store.ensure_monitor(poll["event_id"])
                    st.toast("Đã bật monitor cho event này.")
            else:
                st.caption("Poll đã đóng — không cần monitor.")
        with buttons[2]:
            st.caption(
                "Dữ liệu live cập nhật từ frame /fb/; poll đã đóng dùng "
                "history.json."
            )


# ---------------------------------------------------------------------------
# Sidebar / bootstrap scan
# ---------------------------------------------------------------------------


def scan_now() -> dict:
    result = discovery.discover_polls()
    store.merge_discovered(result.get("polls") or [], result)
    store.sync_monitors()
    st.session_state.pop("initial_scan_error", None)
    st.session_state["last_scan_message"] = (
        f"{len(result.get('polls') or [])} poll · "
        f"{result.get('event_count', 0)} event ứng viên · "
        f"{result.get('elapsed', 0)}s"
    )
    return result


scan_overlay_slot = st.empty()


def show_scan_overlay(
    label: str = scan_animation.DEFAULT_LABEL,
    size_px: int = scan_animation.DEFAULT_SIZE_PX,
) -> None:
    scan_overlay_slot.markdown(
        scan_animation.scan_loader_html(size_px=size_px, label=label),
        unsafe_allow_html=True,
    )


if "initial_scan_done" not in st.session_state:
    show_scan_overlay(
        size_px=240,
        label="Đang quét danh sách MOTM live/recent",
    )
    try:
        scan_now()
    except Exception as exc:  # noqa: BLE001
        st.session_state["initial_scan_error"] = (
            f"{type(exc).__name__}: {exc}"
        )
    finally:
        scan_overlay_slot.empty()
    st.session_state["initial_scan_done"] = True

if not st.session_state.get("selected_poll_key") and store.snapshot_polls():
    open_polls = [
        poll
        for poll in store.snapshot_polls()
        if poll.get("status") in ("open", "extra")
    ]
    first = open_polls[0] if open_polls else store.snapshot_polls()[0]
    st.session_state.selected_poll_key = store.key(
        first["event_id"], first["poll_id"]
    )


with st.sidebar:
    render_vote_sidebar_logo()
    st.title("🗳️ MOTM QA Lab")
    st.caption(f"v{TOOL_VERSION} · công cụ kiểm thử nội bộ")
    st.warning(
        "Tool gửi **vote thật** lên Monterosa. Chỉ chạy khi đã được phép "
        "và ưu tiên poll test/staging."
    )
    if st.button("🔄 Quét lại danh sách", width="stretch"):
        show_scan_overlay()
        try:
            scan_now()
            scan_overlay_slot.empty()
            st.rerun()
        except Exception as exc:  # noqa: BLE001
            scan_overlay_slot.empty()
            st.error(f"Quét lỗi: {exc}")
    if st.session_state.get("last_scan_message"):
        st.caption(st.session_state["last_scan_message"])
    if st.session_state.get("initial_scan_error"):
        st.error(st.session_state["initial_scan_error"])

    st.divider()
    st.subheader("Làm mới dữ liệu")
    auto_refresh = st.toggle(
        f"Tự động làm mới ({config.LIVE_REFRESH_SECONDS:g} giây)",
        value=True,
        key="auto_refresh",
        help=(
            "Tắt để đóng băng UI khi đang đọc/so sánh số liệu. "
            "Monitor WebSocket vẫn chạy, nên bấm Làm mới sẽ thấy "
            "bản mới nhất ngay."
        ),
    )
    st.caption(
        "Tắt tự động không ngắt monitor. Monitor tự bật cho poll "
        f"sắp mở/đang mở (tối đa {config.MAX_MONITORS} event) và tự tắt "
        "khi event đóng."
    )
    monitors_on = store.monitors_are_enabled()
    st.caption(
        f"Monitor realtime: **{'đang bật' if monitors_on else 'đang tắt'}**."
    )
    if monitors_on:
        if st.button(
            "⏸ Dừng tất cả monitor",
            key="stop_all_monitors",
            width="stretch",
        ):
            store.set_monitors_enabled(False)
            st.rerun()
    else:
        st.caption(
            "Đang ở chế độ thủ công: không có monitor nền. Nút "
            "**Làm mới** trong tab Live sẽ probe WS một lần (không gửi vote)."
        )
        if st.button(
            "▶️ Bật monitor realtime",
            key="start_monitors",
            width="stretch",
            type="primary",
        ):
            store.set_monitors_enabled(True)
            st.rerun()

    st.divider()
    st.subheader("Test poll đang mở")
    st.caption("Event `e10d4851…`, poll `485511` (nếu backend chưa reset).")
    if st.button("Chọn poll test 485511", width="stretch"):
        matches = [
            poll
            for poll in store.snapshot_polls()
            if int(poll.get("poll_id") or 0) == 485511
        ]
        if matches:
            select_poll(
                store.key(matches[0]["event_id"], matches[0]["poll_id"])
            )
        else:
            with st.spinner("Đang dò event test…"):
                try:
                    result = discovery.discover_single_event(
                        "e10d4851-47e9-4ac3-bcb3-199b84cd28f2"
                    )
                    store.merge_discovered(result.get("polls") or [], {})
                    store.sync_monitors()
                    matches = [
                        poll
                        for poll in store.snapshot_polls()
                        if int(poll.get("poll_id") or 0) == 485511
                    ]
                    if matches:
                        select_poll(
                            store.key(
                                matches[0]["event_id"],
                                matches[0]["poll_id"],
                            )
                        )
                    elif result.get("error"):
                        st.error(result["error"])
                    else:
                        st.warning(
                            "Không tìm thấy poll 485511; có thể backend đã "
                            "reset event."
                        )
                except Exception as exc:  # noqa: BLE001
                    st.error(f"Không dò được event test: {exc}")

    st.divider()
    st.subheader("Giới hạn an toàn")
    st.caption(
        f"Tối đa **{config.MAX_VOTES_PER_JOB}** vote/job · "
        f"concurrency tối đa **{config.MAX_CONCURRENCY}** · "
        f"delay tối thiểu **{config.MIN_DELAY_MS}ms**."
    )
    st.caption(
        "Có thể override bằng biến môi trường `MOTM_MAX_VOTES`, "
        "`MOTM_MAX_CONCURRENCY`."
    )
    st.divider()
    st.caption(f"Giờ máy: {fmt_local(now_ts())}")
    st.caption(f"UTC: {fmt_utc(now_ts())}")


st.title("🗳️ MOTM Vote QA Lab")
st.caption(
    "Theo dõi poll Man of the Match, tái hiện lỗ hổng bơm vote và kiểm "
    "chứng nhanh sau khi backend fix."
)
st.warning(
    "⚠️ **Công cụ này gửi vote thật.** Không chạy trên poll production khi "
    "chưa được phép. Với poll không phải test, bạn phải nhập lại pollId để "
    "xác nhận."
)

tab_live, tab_test, tab_edge = st.tabs(
    ["📊 Live MOTM", "🧪 Tái hiện / Kiểm chứng", "🕵️ Edge & Logs"]
)


# ---------------------------------------------------------------------------
# Live tab
# ---------------------------------------------------------------------------


live_run_every = config.LIVE_REFRESH_SECONDS if auto_refresh else None


@st.fragment(run_every=live_run_every)
def render_live_panel(store: ToolState) -> None:
    polls = [live_view(poll) for poll in store.snapshot_polls()]
    mode = st.session_state.get("live_filter_mode", "Đang mở / extra")
    query = (st.session_state.get("live_filter_search") or "").strip().lower()

    open_count = sum(1 for poll in polls if poll.get("status") == "open")
    extra_count = sum(1 for poll in polls if poll.get("status") == "extra")
    live_count = sum(
        1
        for poll in polls
        if (poll.get("counts") or {}).get("source") == "live"
    )
    metrics = st.columns(4)
    metrics[0].metric("Poll đang mở", open_count)
    metrics[1].metric("Extra time", extra_count)
    metrics[2].metric("Có dữ liệu live", live_count)
    metrics[3].metric("Tổng poll đã thấy", len(polls))

    if mode == "Đang mở / extra":
        visible = [
            poll for poll in polls if poll.get("status") in ("open", "extra")
        ]
    elif mode == "Chưa đóng":
        visible = [
            poll
            for poll in polls
            if poll.get("status") in ("open", "extra", "scheduled")
        ]
    else:
        visible = polls
    if query:
        visible = [
            poll
            for poll in visible
            if query
            in " ".join(
                str(poll.get(field) or "")
                for field in ("event_name", "question", "event_id", "poll_id")
            ).lower()
        ]

    live_polls = [
        poll for poll in polls if poll.get("status") in ("open", "extra")
    ]
    latest_ts = max(
        (
            int((poll.get("counts") or {}).get("updated_at") or 0)
            for poll in polls
        ),
        default=0,
    )
    live_ts = max(
        (
            int((poll.get("counts") or {}).get("updated_at") or 0)
            for poll in live_polls
        ),
        default=0,
    )
    monitors_on = store.monitors_are_enabled()
    monitor_states = store.monitor_status_snapshot()
    connected_monitors = sum(
        1
        for poll in live_polls
        if (monitor_states.get(poll.get("event_id")) or {}).get("state")
        == "connected"
    )

    probe_errors = st.session_state.pop("live_probe_errors", None)
    if probe_errors:
        st.warning(
            "Probe lỗi: " + " · ".join(str(error) for error in probe_errors[:5])
        )

    header = st.columns([1.0, 5.0])
    with header[0]:
        clicked = st.button(
            "🔄 Làm mới" if monitors_on else "🔄 Probe & làm mới",
            key="live_refresh_now",
            width="stretch",
            help=(
                "Đọc lại snapshot mới nhất trong bộ nhớ. Monitor WS vẫn "
                "chạy, nên nút này hữu ích khi đã tắt tự động làm mới."
                if monitors_on
                else "Monitor realtime đang tắt: nút này mở WS probe "
                "một lần (không gửi vote) để lấy snapshot mới."
            ),
        )
    if clicked and not monitors_on:
        targets = [
            poll.get("event_id")
            for poll in visible
            if poll.get("status") in ("open", "extra")
            and poll.get("event_id")
        ]
        if targets:
            with st.spinner(
                "Đang probe WS một lần (không gửi vote)…"
            ):
                try:
                    errors = store.refresh_events_once(targets)
                except Exception as exc:  # noqa: BLE001 - show UI error
                    errors = [f"{type(exc).__name__}: {exc}"]
            st.session_state["live_probe_errors"] = errors
            st.rerun(scope="app")
        else:
            st.info("Không có poll open/extra trong bộ lọc để probe.")
    with header[1]:
        mode_text = (
            f"UI tự động {config.LIVE_REFRESH_SECONDS:g}s"
            if auto_refresh
            else "⏸ UI đang tạm dừng tự động"
        )
        age_text = (
            f" · {fmt_countdown(now_ts() - latest_ts)} trước"
            if latest_ts
            else ""
        )
        scanned_at = (store.last_scan or {}).get("scanned_at")
        monitor_summary = (
            f"poll có monitor live {connected_monitors}/{len(live_polls)}"
            if monitors_on
            else "monitor tắt · probe thủ công"
        )
        st.caption(
            f"{mode_text} · {len(visible)} hiển thị · "
            f"dữ liệu cập nhật {fmt_local(latest_ts) if latest_ts else '—'}"
            f"{age_text} · {monitor_summary}"
            f" · quét cuối {fmt_local(scanned_at)}"
        )

    if live_polls and live_ts and (
        now_ts() - live_ts > config.STALE_AFTER_SECONDS
    ):
        if monitors_on:
            stale_help = (
                "Kiểm tra monitor hoặc bấm **Quét lại danh sách**."
            )
        else:
            stale_help = (
                "Monitor đang tắt; bấm **Probe & làm mới** hoặc bật "
                "monitor realtime ở sidebar."
            )
        st.warning(
            "Chưa có dữ liệu live mới trong "
            f"**{fmt_countdown(now_ts() - live_ts)}**. {stale_help}"
        )
    if store.scan_errors:
        with st.expander(
            f"⚠️ Lỗi quét ({len(store.scan_errors)}) — không chặn dữ liệu khác"
        ):
            for error in store.scan_errors[:20]:
                st.code(error, language=None)

    if not visible:
        st.info(
            "Không có poll phù hợp. Thử bộ lọc 'Tất cả' hoặc thêm event thủ "
            "công bên dưới."
        )
        return

    for poll in visible:
        if poll.get("status") in ("open", "extra"):
            render_poll_card(poll, store)
            st.divider()
        else:
            label = f"{current_status_text(poll)} — {poll.get('question') or poll.get('event_name')}"
            with st.expander(label, expanded=False):
                render_poll_card(poll, store)


with tab_live:
    filter_cols = st.columns([1.3, 2, 1])
    with filter_cols[0]:
        st.radio(
            "Hiển thị",
            ["Đang mở / extra", "Chưa đóng", "Tất cả"],
            key="live_filter_mode",
            horizontal=False,
        )
    with filter_cols[1]:
        st.text_input(
            "Tìm event / poll / tên trận",
            key="live_filter_search",
            placeholder="vd: Chelsea, 485511, e10d4851…",
        )
    with filter_cols[2]:
        st.caption("Bấm **Chọn poll này** để đưa sang tab test.")
        st.caption("Monitor tự chạy cho poll đang mở.")

    render_live_panel(store)

    with st.expander("➕ Thêm event thủ công / event ngoài listings"):
        manual_event = st.text_input(
            "eventId (UUID)",
            key="manual_event_id",
            placeholder="vd: e10d4851-47e9-4ac3-bcb3-199b84cd28f2",
        )
        manual_poll = st.text_input(
            "pollId (tùy chọn, để trống để tự dò)",
            key="manual_poll_id",
        )
        if st.button("Thêm và theo dõi", key="manual_add"):
            event_id = manual_event.strip()
            if not event_id:
                st.error("Cần nhập eventId.")
            else:
                with st.spinner("Đang dò event…"):
                    try:
                        result = discovery.discover_single_event(event_id)
                        polls = result.get("polls") or []
                        if manual_poll.strip():
                            try:
                                wanted = int(manual_poll.strip())
                                polls = [
                                    poll
                                    for poll in polls
                                    if int(poll.get("poll_id") or 0) == wanted
                                ]
                            except ValueError:
                                st.error("pollId phải là số.")
                                polls = []
                        store.merge_discovered(polls, {})
                        store.sync_monitors()
                        if polls:
                            st.success(f"Đã thêm {len(polls)} poll.")
                            select_poll(
                                store.key(
                                    polls[0]["event_id"],
                                    polls[0]["poll_id"],
                                )
                            )
                        elif result.get("error"):
                            st.error(result["error"])
                        else:
                            st.warning(
                                "Không thấy poll. Kiểm tra eventId hoặc thử "
                                "khi event đang mở."
                            )
                    except Exception as exc:  # noqa: BLE001
                        st.error(f"Lỗi: {exc}")


# ---------------------------------------------------------------------------
# Test / verification tab
# ---------------------------------------------------------------------------


def find_poll_by_key(key: str | None) -> dict | None:
    if not key:
        return None
    poll = store.get_poll(key)
    if not poll:
        return None
    return live_view(poll)


def render_preflight_result() -> None:
    result = st.session_state.get("preflight_result")
    if not result:
        return
    if result.get("ok"):
        st.success(
            f"Preflight OK sau {result.get('elapsed')}s — đã auth, subscribe "
            f"và nhận /fb/ cho poll {result.get('poll_id')}."
        )
    else:
        st.error(
            f"Preflight thất bại sau {result.get('elapsed')}s: "
            f"{result.get('error') or 'không nhận được feedback'}"
        )
    with st.expander("Chi tiết preflight / frame"):
        st.json(
            {
                "ok": result.get("ok"),
                "elapsed": result.get("elapsed"),
                "creates": len(result.get("creates") or []),
                "polls": len(result.get("polls") or []),
                "feedback": result.get("feedback"),
                "frames": result.get("frames") or [],
            }
        )


def _compare_csv_bytes(snapshot: dict) -> bytes:
    fields = [
        "cell_index",
        "cell_key",
        "profile_id",
        "tier",
        "is_control",
        "control_phase",
        "requested",
        "sent",
        "auth_ok",
        "session_ids",
        "errors",
        "closed",
        "delta_target",
        "delta_total",
        "delta_other",
        "close_codes",
        "fresh_ok",
        "verdict",
        "verdict_detail",
    ]
    rows = []
    for cell in snapshot.get("cells") or []:
        delta = cell.get("delta") or {}
        rows.append(
            {
                "cell_index": cell.get("cell_index"),
                "cell_key": cell.get("cell_key"),
                "profile_id": cell.get("profile_id"),
                "tier": cell.get("tier"),
                "is_control": bool(cell.get("is_control")),
                "control_phase": cell.get("control_phase") or "",
                "requested": cell.get("requested"),
                "sent": cell.get("sent"),
                "auth_ok": cell.get("auth_ok"),
                "session_ids": json.dumps(
                    cell.get("session_ids") or [], ensure_ascii=False
                ),
                "errors": cell.get("errors"),
                "closed": cell.get("closed"),
                "delta_target": delta.get("target"),
                "delta_total": delta.get("total"),
                "delta_other": delta.get("other"),
                "close_codes": json.dumps(
                    cell.get("close_codes") or {}, ensure_ascii=False
                ),
                "fresh_ok": bool(cell.get("fresh_ok")),
                "verdict": cell.get("verdict"),
                "verdict_detail": cell.get("verdict_detail") or "",
            }
        )
    stream = io.StringIO()
    writer = csv.DictWriter(stream, fieldnames=fields)
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue().encode("utf-8-sig")


def _render_attempt_table(snapshot: dict) -> None:
    attempts = snapshot.get("attempts") or []
    if not attempts:
        return
    with st.expander(
        f"Nhật ký attempt (hiện {len(attempts)} gần nhất)", expanded=False
    ):
        rows = []
        for item in attempts:
            rows.append(
                {
                    "attempt": item.get("attempt"),
                    "profile": item.get("profile_id"),
                    "tier": item.get("tier"),
                    "proxy": item.get("proxy_label") or "direct",
                    "proxy_fallback": bool(item.get("proxy_fallback")),
                    "status": item.get("status"),
                    "auth": item.get("auth_ok"),
                    "fb_before": bool(item.get("feedback_before")),
                    "fb_after": bool(item.get("feedback_after")),
                    "sent": bool(item.get("vote_frame_sent")),
                    "close_code": item.get("close_code"),
                    "elapsed": item.get("elapsed"),
                    "error": item.get("error"),
                    "post_send_error": item.get("post_send_error"),
                }
            )
        st.dataframe(rows, hide_index=True, width="stretch")


def _render_job_downloads(snapshot: dict, job: VoteJob) -> None:
    log_path = snapshot.get("log_path")
    if log_path and Path(log_path).exists():
        st.download_button(
            "⬇️ Tải audit log JSONL",
            data=Path(log_path).read_bytes(),
            file_name=Path(log_path).name,
            mime="application/x-ndjson",
            key=f"download_job_{id(job)}",
        )
    if snapshot.get("client_mode") == "compare" and snapshot.get("cells"):
        st.download_button(
            "⬇️ Tải bảng compare CSV",
            data=_compare_csv_bytes(snapshot),
            file_name=(
                f"compare-{snapshot.get('run_id', 'run')[:8]}-"
                f"{snapshot.get('poll', {}).get('poll_id', 'poll')}.csv"
            ),
            mime="text/csv",
            key=f"download_compare_{id(job)}",
        )


def _render_compare_campaign(snapshot: dict) -> None:
    verdict = snapshot.get("verdict")
    detail = snapshot.get("verdict_detail") or ""
    cells = snapshot.get("cells") or []
    summary = snapshot.get("compare_summary") or {}

    if verdict == "DETECTED":
        st.error(f"🚨 DETECTED — {detail}")
    elif verdict == "PARTIAL":
        st.warning(f"🟠 PARTIAL — {detail}")
    elif verdict == "NOT_DETECTED":
        st.success(f"✅ NOT_DETECTED — {detail}")
    elif verdict:
        st.warning(f"⚪ {verdict} — {detail}")
    else:
        st.info(detail or "Chưa có kết luận.")

    control = summary.get("control_start") or {}
    control_end = summary.get("control_end") or {}
    st.caption(
        f"Compare **{snapshot.get('compare_votes')} vote/profile** · "
        f"control `{summary.get('control_profile') or '—'}` · "
        f"Δ đầu **{control.get('delta')}** / cuối "
        f"**{control_end.get('delta')}** · "
        f"cap {config.MAX_VOTES_PER_JOB} vote/job"
    )
    poll_meta = snapshot.get("poll") or {}
    st.caption(
        f"Event `{poll_meta.get('event_id')}` · poll "
        f"`{poll_meta.get('poll_id')}` · option "
        f"{snapshot.get('option_index')} · run "
        f"`{str(snapshot.get('run_id') or '')[:8]}`"
    )

    if not cells:
        st.info("Chưa có cell compare nào hoàn tất.")
        return

    rows = []
    for cell in cells:
        delta = cell.get("delta") or {}
        close_codes = cell.get("close_codes") or {}
        close_text = ", ".join(
            f"{code}×{count}"
            for code, count in sorted(close_codes.items())
        )
        rows.append(
            {
                "Profile": cell.get("profile_id"),
                "Tier": cell.get("tier"),
                "Cell": (
                    f"control {cell.get('control_phase')}"
                    if cell.get("is_control")
                    else "profile"
                ),
                "Sent": f"{cell.get('sent')}/{cell.get('requested')}",
                "Auth OK": cell.get("auth_ok"),
                "Delta": delta.get("target"),
                "Δ total": delta.get("total"),
                "Δ other": delta.get("other"),
                "Close codes": close_text or "—",
                "Fresh": bool(cell.get("fresh_ok")),
                "Verdict": cell.get("verdict"),
            }
        )
    st.dataframe(rows, hide_index=True, width="stretch")

    with st.expander("Chi tiết từng cell", expanded=False):
        for cell in cells:
            st.markdown(
                f"**{cell.get('profile_id')}** · "
                f"`{cell.get('cell_key')}` · "
                f"**{cell.get('verdict')}**"
            )
            st.caption(cell.get("verdict_detail") or "")
            before = cell.get("baseline") or {}
            after = cell.get("final") or {}
            st.write(
                {
                    "baseline_total": before.get("total"),
                    "final_total": after.get("total"),
                    "baseline_votes": before.get("votes"),
                    "final_votes": after.get("votes"),
                    "close_codes": cell.get("close_codes"),
                    "final_source": cell.get("final_source"),
                    "elapsed": cell.get("elapsed"),
                }
            )

    detected = summary.get("detected") or []
    partial = summary.get("partial") or []
    inconclusive = summary.get("inconclusive") or []
    if detected:
        st.warning(
            "Profile bị giảm delta so với control: **"
            + ", ".join(detected)
            + "**."
        )
    if partial:
        st.warning(
            "Profile chỉ được cộng một phần: **"
            + ", ".join(partial)
            + "**."
        )
    if inconclusive:
        st.info(
            "Cell chưa kết luận được: **"
            + ", ".join(inconclusive)
            + "**. Xem chi tiết từng cell và log JSONL."
        )


def render_job_result(job: VoteJob) -> None:
    snapshot = job.snapshot()
    if snapshot.get("client_mode") == "compare":
        _render_compare_campaign(snapshot)
        _render_attempt_table(snapshot)
        _render_job_downloads(snapshot, job)
        return
    verdict = snapshot.get("verdict")
    detail = snapshot.get("verdict_detail") or ""
    baseline = snapshot.get("vulnerable_baseline")
    closed = int(snapshot.get("post_send_closed") or 0)

    if verdict == "FIXED":
        if baseline:
            st.success(f"✅ FIXED — {detail}")
        else:
            st.warning(f"🟠 FIXED (chưa có baseline) — {detail}")
    elif verdict in ("VULNERABLE", "VULNERABLE (một phần)"):
        st.error(f"🚨 {verdict} — {detail}")
    elif verdict == "STILL VULNERABLE":
        st.error(f"🚨 STILL VULNERABLE — {detail}")
    elif verdict == "PARTIAL":
        st.warning(f"🟠 PARTIAL — {detail}")
    elif verdict == "BLOCKED":
        st.warning(f"🟠 BLOCKED — {detail}")
    elif verdict:
        st.warning(f"⚪ {verdict} — {detail}")
    else:
        st.info(detail or "Chưa có kết luận.")

    if closed:
        st.warning(
            f"⚠️ {closed} connection bị server đóng ngay sau frame vote. "
            "Đây là dấu hiệu frame bị reject hoặc anonymous path bị chặn, "
            "không phải bằng chứng vote đã được nhận."
        )

    steps = snapshot.get("steps") or []
    poll_meta = snapshot.get("poll") or {}
    st.caption(
        f"Job cho event `{poll_meta.get('event_id')}` · poll "
        f"`{poll_meta.get('poll_id')}` · option {snapshot.get('option_index')} "
        f"· element UUID `{poll_meta.get('element_uuid') or '—'}` "
        f"· frame `{snapshot.get('frame_format')}`"
    )
    client_ids = [
        item.get("id")
        for item in snapshot.get("client_profiles") or []
        if item.get("id")
    ]
    verify_profile = (snapshot.get("verify_profile") or {}).get("id")
    st.caption(
        f"Client mode: `{snapshot.get('client_mode') or 'single'}` · "
        f"profiles: {', '.join(client_ids) or '—'}"
        + (
            f" · A–B control: `{verify_profile}`"
            if snapshot.get("mode") == "verify" and verify_profile
            else ""
        )
        + (
            " · realistic timing"
            if snapshot.get("realistic_timing")
            else ""
        )
        + (
            f" · proxy: `{snapshot.get('proxy_mode') or 'direct'}` "
            f"({snapshot.get('proxy_count') or 0})"
        )
    )
    if baseline:
        st.caption(
            f"Baseline vulnerable: {fmt_local(baseline.get('at'))} · "
            f"option {baseline.get('option_index')} · "
            f"frame `{baseline.get('frame_format')}`"
        )
    else:
        st.caption(
            "Chưa có baseline vulnerable cùng poll/option/frame format. "
            "A–B sẽ trả INCONCLUSIVE thay vì FIXED cho đến khi 'Tái hiện' "
            "thành công trên poll này."
        )
    if verdict == "BLOCKED":
        st.caption(
            "BLOCKED chỉ có nghĩa 'hiện tại không bơm được'. Để kết luận "
            "FIXED, cần baseline vulnerable trước fix trên cùng poll."
        )

    if steps:
        rows = []
        for step in steps:
            delta = step.get("delta") or {}
            rows.append(
                {
                    "Bước": step.get("name"),
                    "Sent": step.get("sent"),
                    "Closed": step.get("closed"),
                    "Errors": step.get("errors"),
                    "Fresh": bool(step.get("fresh_ok")),
                    "Nguồn final": step.get("final_source") or "—",
                    "Δ option": delta.get("target"),
                    "Δ total": delta.get("total"),
                    "Δ option khác": delta.get("other"),
                }
            )
        st.dataframe(rows, hide_index=True, width="stretch")
        for step in steps:
            with st.expander(f"Chi tiết {step.get('name')}", expanded=False):
                before = step.get("baseline") or {}
                after = step.get("final") or {}
                st.write(
                    {
                        "baseline_total": before.get("total"),
                        "final_total": after.get("total"),
                        "baseline_votes": before.get("votes"),
                        "final_votes": after.get("votes"),
                    }
                )

    _render_attempt_table(snapshot)
    _render_job_downloads(snapshot, job)


job_run_every = (
    config.JOB_REFRESH_SECONDS
    if store.job is not None and store.job.is_running()
    else None
)


@st.fragment(run_every=job_run_every)
def render_job_panel(job: VoteJob | None) -> None:
    if job is not None and job.is_running():
        st.session_state["job_was_running"] = True
    elif st.session_state.pop("job_was_running", False):
        # The job finished between ticks.  Force one full rerun so this
        # fragment is recreated with run_every=None instead of polling forever.
        st.rerun(scope="app")
    if job is None:
        st.info(
            "Chưa có job. Chọn poll, option và bấm Chạy để bắt đầu."
        )
        return
    snapshot = job.snapshot()
    status = snapshot.get("status")
    phase = snapshot.get("phase") or ""
    target = snapshot.get("attempt_target") or 0
    sent = snapshot.get("sent") or 0
    errors = snapshot.get("error_count") or 0
    attempted = snapshot.get("attempted") or 0

    top = st.columns([2, 1.2, 1.2, 1.2, 1.2])
    top[0].metric("Trạng thái", status or "—")
    top[1].metric("Đã gửi", f"{sent}/{target or '—'}")
    top[2].metric("Attempted", attempted)
    top[3].metric("Lỗi", errors)
    top[4].metric(
        "Option",
        snapshot.get("option_index"),
    )
    if target:
        st.progress(
            min(1.0, sent / target),
            text=f"{phase} · {sent}/{target}",
        )
    else:
        st.caption(phase)

    if status == "running":
        if st.button("⏹ Dừng job", type="secondary", key="stop_job"):
            job.stop()
            st.session_state.pop("job_was_running", None)
            st.rerun(scope="app")
    else:
        render_job_result(job)
        if st.button("🧹 Xóa kết quả job này", key="clear_job"):
            store.job = None
            st.session_state.pop("job_was_running", None)
            st.rerun(scope="app")


with tab_test:
    all_polls = [live_view(poll) for poll in store.snapshot_polls()]
    keys = [store.key(poll["event_id"], poll["poll_id"]) for poll in all_polls]
    if not keys:
        st.warning(
            "Chưa có poll nào. Quay lại tab Live để quét hoặc thêm event."
        )
    else:
        if st.session_state.get("selected_poll_key") not in keys:
            open_polls = [
                poll
                for poll in all_polls
                if poll.get("status") in ("open", "extra")
            ]
            chosen = open_polls[0] if open_polls else all_polls[0]
            st.session_state.selected_poll_key = store.key(
                chosen["event_id"], chosen["poll_id"]
            )

        def poll_label(key: str) -> str:
            poll = next(
                (item for item in all_polls if store.key(item["event_id"], item["poll_id"]) == key),
                None,
            )
            if not poll:
                return key
            return (
                f"{STATUS_LABELS.get(poll.get('status'), poll.get('status'))} "
                f"· {poll.get('question') or poll.get('event_name')} "
                f"· poll {poll.get('poll_id')}"
            )

        selected_key = st.selectbox(
            "Chọn poll",
            options=keys,
            format_func=poll_label,
            key="selected_poll_key",
        )
        poll = find_poll_by_key(selected_key)
        if not poll:
            st.error("Poll không còn trong bộ nhớ; hãy quét lại.")
        else:
            is_test = config.is_test_poll(poll)
            status = poll.get("status")
            st.markdown(
                f"### {current_status_text(poll)} — "
                f"{poll.get('question') or poll.get('event_name')}"
            )
            id_cols = st.columns(5)
            with id_cols[0]:
                id_line("eventId", poll.get("event_id"))
            with id_cols[1]:
                id_line("pollId", poll.get("poll_id"))
            with id_cols[2]:
                id_line("element UUID", poll.get("element_uuid"))
            with id_cols[3]:
                id_line("revision", (poll.get("counts") or {}).get("revision") or "—")
            with id_cols[4]:
                id_line("loại", "TEST/staging" if is_test else "POLL THẬT")
            if not is_test:
                st.error(
                    "Đây không được nhận diện là poll test. Chỉ tiếp tục nếu "
                    "bạn có authorization rõ ràng cho poll này."
                )
            st.info(
                "Thứ tự option là thứ tự protocol trong /create/ hoặc "
                "history (thường grouped theo đội), có thể khác thứ tự grid "
                "trên widget. Nên chạy 1 vote để xác nhận đúng cầu thủ trước "
                "khi batch."
            )

            with st.expander("Bảng option hiện tại", expanded=False):
                render_option_table(poll)

            render_preflight_result()

            mode = st.radio(
                "Chế độ",
                ["Tái hiện (bơm N vote)", "Kiểm chứng nhanh A–B"],
                horizontal=True,
                key="job_mode",
            )

            options = poll.get("options") or []
            if not options:
                options = [
                    {
                        "index": index,
                        "name": f"Option {index}",
                        "team": "",
                        "position": "",
                    }
                    for index in range(1, 11)
                ]

            def option_label(option: dict) -> str:
                team = f" · {option.get('team')}" if option.get("team") else ""
                return (
                    f"{option.get('index')} — "
                    f"{option.get('name') or 'Option'}{team}"
                )

            option_by_index = {int(o.get("index", i + 1)): o for i, o in enumerate(options)}
            option_index = st.selectbox(
                "Option mục tiêu",
                options=list(option_by_index.keys()),
                format_func=lambda index: option_label(option_by_index[index]),
                key=f"target_option_{selected_key}",
            )

            baseline = store.get_vulnerable_baseline(
                poll["event_id"], poll["poll_id"]
            )
            baseline_ok = bool(
                baseline
                and baseline.get("frame_format") == config.VOTE_FRAME_FORMAT
                and int(baseline.get("option_index") or 0) == int(option_index)
            )
            compare_selected = str(
                st.session_state.get("client_mode_label") or ""
            ).startswith("So sánh")
            if baseline_ok:
                st.caption(
                    f"Baseline vulnerable: {fmt_local(baseline.get('at'))} "
                    f"· option {baseline.get('option_index')} · "
                    f"frame `{baseline.get('frame_format')}`"
                )
            elif not compare_selected:
                st.warning(
                    "Chưa có baseline vulnerable cùng poll/option/frame "
                    "format. Chạy **Tái hiện** thành công trước khi dùng A–B; "
                    "nếu không, kết quả 0 delta sẽ là INCONCLUSIVE, không "
                    "phải FIXED."
                )

            st.markdown("##### Client & network")
            try:
                all_profiles = profiles.load_profiles()
            except ValueError as exc:
                st.error(
                    "Không đọc được profiles.local.json; dùng profile mặc "
                    f"định. {exc}"
                )
                all_profiles = profiles.default_profiles()
            profile_by_id = {profile.id: profile for profile in all_profiles}
            availability = {
                profile.id: profiles.profile_availability(profile)
                for profile in all_profiles
            }
            selectable_ids = [
                profile.id
                for profile in all_profiles
                if profile.enabled
                and profile.tier in ("raw", "curl")
                and availability[profile.id][0]
            ]
            if not selectable_ids:
                fallback = profiles.baseline_profile()
                profile_by_id[fallback.id] = fallback
                availability[fallback.id] = profiles.profile_availability(
                    fallback
                )
                selectable_ids = [fallback.id]

            def client_profile_label(profile_id: str) -> str:
                profile = profile_by_id.get(profile_id)
                if profile is None:
                    return profile_id
                return f"{profile.label} · {profile.tier}"

            client_mode_label = st.radio(
                "Client mode",
                [
                    "Một profile",
                    "Trộn profile",
                    "So sánh từng profile",
                ],
                horizontal=True,
                key="client_mode_label",
            )
            compare_mode = client_mode_label.startswith("So sánh")
            default_single_id = (
                profiles.BASELINE_PROFILE_ID
                if profiles.BASELINE_PROFILE_ID in selectable_ids
                else selectable_ids[0]
            )
            if compare_mode:
                compare_default = [
                    profile_id
                    for profile_id in (
                        profiles.BASELINE_PROFILE_ID,
                        "t0-chrome-win",
                        "t1-chrome-win",
                    )
                    if profile_id in selectable_ids
                ]
                selected_profile_ids = st.multiselect(
                    "Profile cho compare",
                    options=selectable_ids,
                    default=compare_default
                    or selectable_ids[: min(3, len(selectable_ids))],
                    format_func=client_profile_label,
                    key="compare_profiles",
                    help=(
                        "Baseline control chạy đầu và cuối campaign. "
                        "Mỗi profile còn lại là một cell được đo delta riêng."
                    ),
                )
            elif client_mode_label == "Trộn profile":
                mix_default = [
                    profile_id
                    for profile_id in (
                        profiles.BASELINE_PROFILE_ID,
                        "t0-chrome-win",
                    )
                    if profile_id in selectable_ids
                ]
                selected_profile_ids = st.multiselect(
                    "Profiles (round-robin theo attempt)",
                    options=selectable_ids,
                    default=mix_default or selectable_ids[:1],
                    format_func=client_profile_label,
                    key="mix_profiles",
                    help=(
                        "Mỗi attempt dùng profile kế tiếp trong danh sách. "
                        "A–B luôn dùng baseline control."
                    ),
                )
            else:
                if st.session_state.get("single_profile") not in selectable_ids:
                    st.session_state["single_profile"] = default_single_id
                selected_profile_ids = [
                    st.selectbox(
                        "Profile",
                        options=selectable_ids,
                        format_func=client_profile_label,
                        key="single_profile",
                    )
                ]

            selected_profiles = [
                profile_by_id[profile_id]
                for profile_id in selected_profile_ids
                if profile_id in profile_by_id
            ]
            if not selected_profiles:
                selected_profiles = [profiles.baseline_profile()]

            custom_ua_enabled = False
            custom_ua = ""
            if any(
                profile.id == profiles.BASELINE_PROFILE_ID
                for profile in selected_profiles
            ):
                custom_ua_enabled = st.checkbox(
                    "Dùng UA tùy chỉnh cho t0-baseline",
                    value=False,
                    key="custom_baseline_ua",
                    help=(
                        "Chỉ đổi UA profile; handshake vẫn giữ mismatch cố ý "
                        "để làm control."
                    ),
                )
                if custom_ua_enabled:
                    custom_ua = st.text_input(
                        "User-Agent baseline",
                        value=config.DEFAULT_UA,
                        key="baseline_user_agent",
                    ).strip()
            if custom_ua_enabled:
                selected_profiles = [
                    replace(
                        profile,
                        ua=custom_ua or config.DEFAULT_UA,
                        label=f"{profile.label} · custom UA",
                    )
                    if profile.id == profiles.BASELINE_PROFILE_ID
                    else profile
                    for profile in selected_profiles
                ]

            user_agent = next(
                (
                    profile.ua
                    for profile in selected_profiles
                    if profile.ua
                ),
                config.DEFAULT_UA,
            )
            if compare_mode:
                client_mode = "compare"
            elif client_mode_label == "Trộn profile":
                client_mode = "mix"
            else:
                client_mode = "single"
            compare_targets = [
                profile
                for profile in selected_profiles
                if profile.id != profiles.BASELINE_PROFILE_ID
            ]
            compare_cell_count = (
                len(compare_targets) + 2 if compare_mode else 0
            )
            blocked_profiles = [
                f"{profile.id} ({availability[profile.id][1]})"
                for profile in all_profiles
                if profile.enabled
                and profile.tier in ("raw", "curl")
                and profile.id not in selectable_ids
            ]
            if blocked_profiles:
                st.caption(
                    "Không chọn được: " + "; ".join(blocked_profiles)
                )
            pending_t2 = [
                profile.id
                for profile in all_profiles
                if profile.enabled and profile.tier == "browser"
            ]
            if pending_t2:
                st.caption(
                    "T2 (Playwright) sẽ bật ở Phase 7: "
                    + ", ".join(pending_t2)
                )
            if client_mode == "mix" and len(selected_profiles) < 2:
                st.warning(
                    "Trộn profile cần ít nhất 2 profile; hiện chỉ có 1 nên "
                    "job sẽ chạy như single profile."
                )
            if compare_mode and not compare_targets:
                st.warning(
                    "Compare cần ít nhất một profile ngoài `t0-baseline` để "
                    "so sánh với control."
                )
            if compare_mode and compare_targets:
                st.info(
                    f"Compare: **{compare_cell_count} cell** "
                    f"({len(compare_targets)} profile + control đầu/cuối). "
                    "Mỗi cell đo delta riêng; control `t0-baseline` chạy "
                    "đầu và cuối campaign."
                )
            st.caption(
                f"Đã chọn **{len(selected_profiles)}** profile · mode "
                f"`{client_mode}` · cap **{config.MAX_VOTES_PER_JOB}** "
                "vote/job"
            )

            use_proxy = False
            proxy_pool = None
            proxy_file_ok = True
            with st.expander("Proxy & timing", expanded=False):
                use_proxy = st.checkbox(
                    "Dùng proxy pool",
                    value=False,
                    key="proxy_pool_enabled",
                    help=(
                        "Đa dạng IP theo profile/attempt. Mỗi proxy lỗi sẽ "
                        "làm attempt đó fail rõ ràng; không tự fallback "
                        "direct trừ khi bật MOTM_ALLOW_DIRECT_FALLBACK."
                    ),
                )
                proxy_path = st.text_input(
                    "File proxy",
                    value=str(config.PROXIES_FILE),
                    disabled=not use_proxy,
                    key="proxy_pool_path",
                    help=(
                        "Mỗi dòng một proxy: http(s)://, socks5://, "
                        "host:port hoặc user:pass@host:port. Dòng bắt đầu "
                        "bằng # hoặc ; là comment."
                    ),
                )
                proxy_mode = st.selectbox(
                    "Chế độ gán proxy",
                    list(transport.PROXY_MODES),
                    index=list(transport.PROXY_MODES).index("per_attempt"),
                    disabled=not use_proxy,
                    key="proxy_pool_mode",
                )
                if use_proxy:
                    try:
                        proxy_pool = transport.ProxyPool.from_file(
                            proxy_path,
                            mode=proxy_mode,
                            allow_direct_fallback=(
                                config.ALLOW_DIRECT_FALLBACK
                            ),
                        )
                    except (OSError, ValueError) as exc:
                        proxy_file_ok = False
                        st.error(f"Proxy pool: {exc}")
                    else:
                        if proxy_mode == "direct":
                            st.info(
                                "Chế độ `direct`: không dùng proxy; file "
                                "proxy bị bỏ qua (dùng làm control)."
                            )
                        elif not proxy_pool.entries:
                            proxy_file_ok = False
                            st.warning("File proxy không có proxy hợp lệ.")
                        else:
                            labels = proxy_pool.labels()
                            shown = ", ".join(labels[:10])
                            if len(labels) > 10:
                                shown += f" … (+{len(labels) - 10})"
                            st.success(
                                f"Đã nạp **{len(labels)}** proxy · mode "
                                f"`{proxy_mode}`"
                            )
                            st.caption(f"Proxy labels: {shown}")
                            st.caption(
                                "Health check TCP tự chạy khi job bắt đầu "
                                "nếu đặt `MOTM_PROXY_CHECK=1` (timeout "
                                f"{config.PROXY_CHECK_TIMEOUT:g}s). Chỉ kiểm "
                                "tra reachability, không log credential."
                            )
                            if proxy_pool.allow_direct_fallback:
                                st.warning(
                                    "MOTM_ALLOW_DIRECT_FALLBACK đang bật: "
                                    "proxy lỗi sẽ fallback direct và được "
                                    "ghi rõ trong log (`proxy_fallback`)."
                                )
                realistic_timing = st.checkbox(
                    "Timing thực tế (jitter + delay + giữ socket)",
                    value=False,
                    disabled=True,
                    key="realistic_timing",
                )
                st.caption("Timing thực tế sẽ bật ở Phase 6/8.")

            form_cols = st.columns(3)
            with form_cols[0]:
                concurrency = st.number_input(
                    "Concurrency",
                    min_value=1,
                    max_value=config.MAX_CONCURRENCY,
                    value=min(config.DEFAULT_CONCURRENCY, config.MAX_CONCURRENCY),
                    step=1,
                    key="concurrency",
                )
            with form_cols[1]:
                compare_votes = config.DEFAULT_COMPARE_VOTES
                if compare_mode:
                    votes = 1
                    verify_batch = 0
                    max_compare_votes = max(
                        1,
                        config.MAX_VOTES_PER_JOB
                        // max(1, compare_cell_count),
                    )
                    compare_votes = st.number_input(
                        "Số vote mỗi profile",
                        min_value=1,
                        max_value=max_compare_votes,
                        value=min(
                            config.DEFAULT_COMPARE_VOTES,
                            max_compare_votes,
                        ),
                        step=1,
                        key="compare_votes",
                        help=(
                            "Mỗi cell gửi đúng số vote này. Control chạy "
                            "đầu và cuối; tổng = số vote × số cell."
                        ),
                    )
                elif mode == "Tái hiện (bơm N vote)":
                    votes = st.number_input(
                        "Số vote cần thêm",
                        min_value=1,
                        max_value=config.MAX_VOTES_PER_JOB,
                        value=min(
                            config.DEFAULT_REPRODUCE_VOTES,
                            config.MAX_VOTES_PER_JOB,
                        ),
                        step=1,
                        key="reproduce_votes",
                    )
                else:
                    votes = 1
                    verify_batch = st.number_input(
                        "Batch B (số vote mới)",
                        min_value=1,
                        max_value=max(
                            1, config.MAX_VOTES_PER_JOB - 1
                        ),
                        value=min(
                            config.DEFAULT_VERIFY_BATCH,
                            max(1, config.MAX_VOTES_PER_JOB - 1),
                        ),
                        step=1,
                        key="verify_batch",
                    )
                delay_ms = st.number_input(
                    "Delay giữa attempt (ms)",
                    min_value=config.MIN_DELAY_MS,
                    max_value=5000,
                    value=config.DEFAULT_DELAY_MS,
                    step=50,
                    key="delay_ms",
                )
            with form_cols[2]:
                post_wait = st.number_input(
                    "Chờ ack trên socket vote (ms)",
                    min_value=200,
                    max_value=10000,
                    value=config.DEFAULT_POST_VOTE_WAIT_MS,
                    step=100,
                    help=(
                        "Chỉ chờ phản hồi trực tiếp trên socket vote. Tool "
                        "luôn chờ thêm /fb/ tổng hợp + fresh snapshot trước "
                        "khi kết luận."
                    ),
                    key="post_wait",
                )
                if mode == "Tái hiện (bơm N vote)":
                    verify_batch = 0
            st.caption(
                f"Tool tự chờ tối đa "
                f"**{int(config.VOTE_FEEDBACK_TIMEOUT)}s** cho /fb/ tổng hợp "
                "và lấy fresh snapshot trước khi kết luận."
            )
            if mode == "Kiểm chứng nhanh A–B" and not compare_mode:
                st.caption(
                    "A = 1 vote mới, B = batch ở trên. Trước fix kỳ vọng "
                    "A +1, B +N. Sau fix kỳ vọng cả hai đều 0. FIXED chỉ "
                    "được trả khi có baseline vulnerable cùng poll/option/"
                    "frame format."
                )
            if compare_mode:
                st.caption(
                    "Compare chạy campaign riêng: mỗi profile một cell, "
                    "control `t0-baseline` chạy đầu và cuối. Lựa chọn "
                    "Tái hiện/A–B không áp dụng."
                )

            with st.expander("Tùy chọn nâng cao", expanded=False):
                count_per_frame = st.number_input(
                    "count/frame",
                    min_value=1,
                    max_value=1000,
                    value=1,
                    step=1,
                    help=(
                        "Server hiện chỉ nhận count=1; đặt >1 để kiểm tra "
                        "validate. Số vote cần thêm vẫn là N session × 1."
                    ),
                    key="count_per_frame",
                )
                st.caption(
                    "Profile/UA được chọn ở khối **Client & network** phía "
                    "trên; T1 tự lấy UA thật từ preset curl_cffi."
                )
                operator_note = st.text_input(
                    "Ghi chú cho audit log",
                    key="operator_note",
                    placeholder="vd: verify sau deploy 2026-12-05",
                )
            if mode != "Tái hiện (bơm N vote)" or compare_mode:
                count_per_frame = 1

            if compare_mode:
                requested_total = int(compare_votes) * max(
                    1, compare_cell_count
                )
            elif mode == "Tái hiện (bơm N vote)":
                requested_total = int(votes)
            else:
                requested_total = 1 + int(verify_batch or 0)
            over_cap = requested_total > config.MAX_VOTES_PER_JOB
            if over_cap:
                st.error(
                    f"Job yêu cầu {requested_total} attempt, vượt cap "
                    f"{config.MAX_VOTES_PER_JOB}/job."
                )
            if client_mode == "mix" and mode == "Kiểm chứng nhanh A–B":
                st.caption(
                    "A–B luôn dùng baseline control; **mix chỉ áp dụng cho "
                    "Tái hiện**."
                )
            if custom_ua_enabled and not custom_ua:
                st.warning(
                    "UA tùy chỉnh đang để trống; job sẽ dùng UA mặc định."
                )

            confirm = st.checkbox(
                "Tôi xác nhận đây là kiểm thử được phép và hiểu tool sẽ gửi "
                "vote thật.",
                key="confirm_run",
            )
            typed_poll = ""
            if not is_test:
                typed_poll = st.text_input(
                    f"Nhập lại pollId ({poll.get('poll_id')}) để xác nhận poll thật",
                    key="confirm_real_poll",
                )
            real_ok = is_test or typed_poll.strip() == str(poll.get("poll_id"))
            can_run_status = status in ("open", "extra")
            compare_ok = (not compare_mode) or bool(compare_targets)
            run_disabled = not (
                confirm
                and real_ok
                and can_run_status
                and compare_ok
                and not over_cap
                and bool(selected_profiles)
                and proxy_file_ok
                and not (store.job and store.job.is_running())
            )
            if not can_run_status:
                st.warning(
                    "Poll không ở trạng thái đang mở/extra time; không thể "
                    "kiểm chứng vote. Poll đã đóng chỉ xem được kết quả."
                )

            action_cols = st.columns([1, 1, 1, 3])
            with action_cols[0]:
                if st.button("🔌 Preflight", key="preflight"):
                    with st.spinner("Đang auth + subscribe (không gửi vote)…"):
                        result = monterosa.preflight(
                            poll["event_id"],
                            poll.get("poll_id"),
                            timeout=12,
                            user_agent=user_agent,
                        )
                        st.session_state.preflight_result = result
                        if result.get("creates"):
                            for create in result["creates"]:
                                store.apply_create(
                                    poll["event_id"], create
                                )
                        for meta in result.get("polls") or []:
                            store.apply_poll_meta(poll["event_id"], meta)
                        if result.get("feedback"):
                            store.apply_feedback(
                                poll["event_id"], result["feedback"]
                            )
                    st.rerun(scope="app")
            with action_cols[1]:
                if st.button(
                    "🚀 Chạy",
                    type="primary",
                    disabled=run_disabled,
                    key="run_job",
                ):
                    if not confirm:
                        st.error("Cần tick xác nhận trước khi chạy.")
                    elif not real_ok:
                        st.error("pollId xác nhận không khớp.")
                    elif not can_run_status:
                        st.error("Poll không mở.")
                    elif store.job and store.job.is_running():
                        st.error("Đang có job chạy; dừng job cũ trước.")
                    else:
                        job = VoteJob(
                            store=store,
                            poll=poll,
                            mode="verify"
                            if (
                                mode == "Kiểm chứng nhanh A–B"
                                and not compare_mode
                            )
                            else "reproduce",
                            votes=int(votes),
                            verify_batch=int(verify_batch or 0),
                            option_index=int(option_index),
                            concurrency=int(concurrency),
                            delay_ms=int(delay_ms),
                            post_vote_wait_ms=int(post_wait),
                            count_per_frame=int(count_per_frame),
                            user_agent=user_agent,
                            client_profiles=selected_profiles,
                            client_mode=client_mode,
                            compare_votes=int(compare_votes),
                            realistic_timing=bool(realistic_timing),
                            proxy_pool=proxy_pool if use_proxy else None,
                            operator_note=operator_note,
                        )
                        store.job = job
                        job.start()
                        st.session_state.preflight_result = None
                        st.rerun(scope="app")
            with action_cols[2]:
                st.caption(
                    f"Yêu cầu: {requested_total} attempt · "
                    f"cap {config.MAX_VOTES_PER_JOB} vote/job · "
                    f"{config.MAX_CONCURRENCY} workers"
                )
                if client_mode == "mix":
                    st.caption(
                        f"Mix: {len(selected_profiles)} profile "
                        "round-robin"
                    )
                if client_mode == "compare":
                    st.caption(
                        f"Compare: {int(compare_votes)} vote × "
                        f"{compare_cell_count} cell "
                        "(control đầu + cuối)"
                    )

            st.divider()
            st.subheader("Tiến trình & kết quả")
            render_job_panel(store.job)


# ---------------------------------------------------------------------------
# Edge & logs tab
# ---------------------------------------------------------------------------


with tab_edge:
    st.subheader("Edge (tùy chọn)")
    st.caption(
        "Tool hoạt động đầy đủ mà không cần Edge đặc biệt: danh sách poll "
        "lấy từ API/WS. Phần này chỉ để đọc eventId từ iframe của một cửa sổ "
        "Edge đang mở, hoặc mở widget để quan sát."
    )
    st.code(
        "msedge.exe --remote-debugging-port=9222 "
        f"--user-data-dir=\"{config.EDGE_PROFILE_DIR}\"",
        language="powershell",
    )
    edge_cols = st.columns([1, 1, 1, 2])
    with edge_cols[0]:
        if st.button("Kiểm tra debug port", key="edge_check"):
            version = edge.debug_version()
            st.session_state.edge_check_result = version
            if version:
                st.success(
                    f"Edge debug OK: {version.get('Browser', 'Edge')}"
                )
            else:
                st.error("Chưa thấy debug port 9222.")
    with edge_cols[1]:
        if st.button("Mở Edge test", key="edge_launch"):
            widget_url = None
            if store.job and store.job.poll:
                widget_url = discovery.open_widget_url(
                    store.job.poll["event_id"]
                )
            else:
                open_polls = [
                    poll
                    for poll in store.snapshot_polls()
                    if poll.get("status") in ("open", "extra")
                ]
                if open_polls:
                    widget_url = discovery.open_widget_url(
                        open_polls[0]["event_id"]
                    )
            with st.spinner("Đang mở Edge debug…"):
                result = edge.launch_edge(open_url=widget_url)
            if result.get("ok"):
                st.success(
                    "Đã mở Edge debug"
                    + (" (tái sử dụng instance sẵn có)" if result.get("already_running") else ".")
                )
            else:
                st.error(result.get("error"))
    with edge_cols[2]:
        if st.button("Quét tab Edge", key="edge_scan"):
            with st.spinner("Đang đọc tab/iframe…"):
                result = edge.scan_tabs()
            st.session_state.edge_scan_result = result
            if not result.get("ok"):
                st.error(result.get("error"))
    with edge_cols[3]:
        if st.session_state.get("edge_check_result"):
            st.caption(
                f"Debug port: {config.EDGE_DEBUG_PORT} · "
                f"{st.session_state.edge_check_result.get('Browser', '')}"
            )
        else:
            st.caption("Tool không tự đóng Edge hoặc đụng profile Edge chính.")

    scan_result = st.session_state.get("edge_scan_result")
    if scan_result:
        if not scan_result.get("ok"):
            st.warning(scan_result.get("error"))
        else:
            tabs = scan_result.get("tabs") or []
            if not tabs:
                st.info("Không thấy tab MOTM/Monterosa nào trong Edge debug.")
            for tab in tabs:
                with st.expander(
                    f"{tab.get('title') or '(no title)'} — {tab.get('url')}",
                    expanded=False,
                ):
                    st.write(
                        {
                            "eventId": tab.get("event_id"),
                            "projectId": tab.get("project_id"),
                            "error": tab.get("error"),
                        }
                    )
                    if tab.get("iframes"):
                        st.code("\n".join(tab["iframes"]), language=None)
                    event_id = tab.get("event_id")
                    if event_id:
                        matches = store.get_by_event(event_id)
                        if matches:
                            st.caption(
                                "Poll khớp: "
                                + ", ".join(
                                    str(p.get("poll_id")) for p in matches
                                )
                            )
                            if st.button(
                                "Theo dõi event này",
                                key=f"edge_watch_{event_id}",
                            ):
                                store.ensure_monitor(event_id)
                                st.toast("Đã bật monitor.")
                        else:
                            st.caption("Event chưa có trong danh sách poll.")
                            if st.button(
                                "Thêm event này",
                                key=f"edge_add_{event_id}",
                            ):
                                with st.spinner("Đang dò event…"):
                                    result = discovery.discover_single_event(
                                        event_id
                                    )
                                store.merge_discovered(
                                    result.get("polls") or [], {}
                                )
                                store.sync_monitors()
                                if result.get("polls"):
                                    st.success(
                                        f"Đã thêm {len(result['polls'])} poll."
                                    )
                                else:
                                    st.warning(
                                        "Không tìm thấy poll; event có thể "
                                        "đã đóng."
                                    )

    st.divider()
    st.subheader("Audit logs")
    log_files = sorted(
        config.LOG_DIR.glob("*.jsonl"),
        key=lambda path: path.stat().st_mtime,
        reverse=True,
    )
    if not log_files:
        st.info("Chưa có log. Log được tạo khi chạy job.")
    else:
        selected_log = st.selectbox(
            "Chọn log",
            options=log_files,
            format_func=lambda path: path.name,
            key="selected_log",
        )
        try:
            content = selected_log.read_text(encoding="utf-8")
        except OSError as exc:
            st.error(f"Không đọc được log: {exc}")
            content = ""
        st.caption(
            f"{selected_log.name} · {selected_log.stat().st_size:,} bytes"
        )
        lines = content.splitlines()
        show = lines[-30:] if len(lines) > 30 else lines
        with st.expander("Xem 30 dòng cuối của log", expanded=False):
            st.code("\n".join(show), language="json")
        st.download_button(
            "⬇️ Tải log này",
            data=content.encode("utf-8"),
            file_name=selected_log.name,
            mime="application/x-ndjson",
        )
