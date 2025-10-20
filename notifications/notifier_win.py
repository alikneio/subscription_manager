# subscription_manager/notifications/notifier_win.py
from __future__ import annotations

import hashlib
import logging
import queue
import sys
import threading
import time
from dataclasses import dataclass, field
from typing import Iterable, Optional

# -----------------------------------------------------------------------------
# إعداد اللوجينغ
# -----------------------------------------------------------------------------
log = logging.getLogger("notifier_win")
if not log.handlers:
    import sys as _sys
    h = logging.StreamHandler(_sys.stdout)
    h.setFormatter(logging.Formatter("[%(levelname)s] %(asctime)s - %(message)s"))
    log.addHandler(h)
log.setLevel(logging.INFO)

# -----------------------------------------------------------------------------
# Platform guard
# -----------------------------------------------------------------------------
IS_WINDOWS = sys.platform.startswith("win")

# محاولات تحميل باك إندات ويندوز
_HAS_WINRT = False
_HAS_FALLBACK = False
if IS_WINDOWS:
    try:
        from winrt.windows.ui.notifications import (
            ToastNotification,
            ToastNotificationManager,
        )
        from winrt.windows.data.xml.dom import XmlDocument
        _HAS_WINRT = True
    except Exception:
        _HAS_WINRT = False

    try:
        from win10toast import ToastNotifier as _ToastFallback
        _HAS_FALLBACK = True
    except Exception:
        _HAS_FALLBACK = False


# -----------------------------------------------------------------------------
# نموذج الرسالة
# -----------------------------------------------------------------------------
@dataclass
class Notification:
    title: str
    message: str
    duration: int = 5                 # للـfallback فقط
    icon_path: Optional[str] = None
    open_url: Optional[str] = None    # يفتح عند الضغط (WinRT فقط)
    tag: Optional[str] = None         # للدوبليكيشن
    sound: bool = True
    actions: Iterable[tuple[str, str]] | None = None
    timestamp: float = field(default_factory=time.time)

    def key(self) -> str:
        h = hashlib.sha1()
        h.update(self.title.encode("utf-8"))
        h.update(b"\0")
        h.update(self.message.encode("utf-8"))
        if self.tag:
            h.update(b"\0")
            h.update(self.tag.encode("utf-8"))
        return h.hexdigest()


# -----------------------------------------------------------------------------
# الـNotifier
# -----------------------------------------------------------------------------
class Notifier:
    """
    منبّه Toast على ويندوز بواجهة بسيطة:
        notify(title, message, open_url=None, icon_path=None, duration=5, sound=True, tag=None)

    - WinRT إذا متاح، وإلا fallback إلى win10toast.
    - Queue غير حاجز + dedup + rate-limit.
    """

    def __init__(
        self,
        app_id: str = "NEO Pro+ Subscription Manager",
        *,
        rate_limit_per_min: int = 30,
        dedup_seconds: int = 15,
        enable_fallback: bool = True,
    ) -> None:
        self.app_id = app_id
        self.rate_limit_per_min = max(1, rate_limit_per_min)
        self.dedup_seconds = max(0, dedup_seconds)
        self.enable_fallback = enable_fallback

        self._q: "queue.Queue[Notification]" = queue.Queue()
        self._seen: dict[str, float] = {}
        self._tokens = self.rate_limit_per_min
        self._last_refill = time.time()
        self._stop = threading.Event()
        self._worker = threading.Thread(target=self._run, name="ToastWorker", daemon=True)

        self._winrt_ok = IS_WINDOWS and _HAS_WINRT
        self._fallback = _ToastFallback() if (IS_WINDOWS and _HAS_FALLBACK) else None

        if not IS_WINDOWS:
            log.warning("Notifier on non-Windows platform; operating in NO-OP mode.")

        self._worker.start()

    # ------------- API -------------
    def notify(
        self,
        title: str,
        message: str,
        *,
        duration: int = 5,
        icon_path: Optional[str] = None,
        open_url: Optional[str] = None,
        tag: Optional[str] = None,
        sound: bool = True,
        actions: Iterable[tuple[str, str]] | None = None,
    ) -> None:
        self._q.put(
            Notification(
                title=title,
                message=message,
                duration=duration,
                icon_path=icon_path,
                open_url=open_url,
                tag=tag,
                sound=sound,
                actions=actions,
            )
        )

    def close(self) -> None:
        self._stop.set()
        self._q.put(Notification(title="__STOP__", message=""))
        self._worker.join(timeout=2)

    # ------------- Worker -------------
    def _run(self) -> None:  # pragma: no cover
        while not self._stop.is_set():
            try:
                n: Notification = self._q.get(timeout=0.25)
            except queue.Empty:
                self._refill_tokens()
                continue

            if n.title == "__STOP__":
                break

            # dedup
            now = time.time()
            k = n.key()
            last = self._seen.get(k, 0)
            if self.dedup_seconds and (now - last) < self.dedup_seconds:
                log.debug("Deduped: %s", n.title)
                continue
            self._seen[k] = now

            # rate limit
            self._refill_tokens()
            if self._tokens <= 0:
                log.warning("Rate limit reached; dropping: %s", n.title)
                continue
            self._tokens -= 1

            # dispatch
            try:
                if self._winrt_ok:
                    self._send_winrt(n)
                elif self._fallback and self.enable_fallback:
                    self._send_fallback(n)
                else:
                    log.info("(noop) %s: %s", n.title, n.message)
            except Exception:
                log.exception("Primary backend failed; trying fallback if available.")
                if self._fallback and self.enable_fallback:
                    try:
                        self._send_fallback(n)
                    except Exception:
                        log.exception("Fallback backend failed.")

    def _refill_tokens(self) -> None:
        now = time.time()
        per_sec = self.rate_limit_per_min / 60.0
        add = int((now - self._last_refill) * per_sec)
        if add > 0:
            self._tokens = min(self.rate_limit_per_min, self._tokens + add)
            self._last_refill = now

    # ------------- Backends -------------
    def _send_winrt(self, n: Notification) -> None:
        xml = f"""
        <toast launch="{(n.open_url or '').replace('"','&quot;')}">
          <visual>
            <binding template="ToastGeneric">
              <text>{_esc(n.title)}</text>
              <text>{_esc(n.message)}</text>
              {f'<image placement="appLogoOverride" src="{_esc(n.icon_path)}"/>' if n.icon_path else ''}
            </binding>
          </visual>
          {"<audio silent=\"true\"/>" if not n.sound else ""}
        </toast>
        """.strip()
        doc = XmlDocument()
        doc.load_xml(xml)
        toast = ToastNotification(doc)
        ToastNotificationManager.create_toast_notifier(self.app_id).show(toast)

    def _send_fallback(self, n: Notification) -> None:
        # win10toast ما بدعم click action
        self._fallback.show_toast(
            n.title,
            n.message,
            icon_path=n.icon_path,
            duration=max(1, int(n.duration)),
            threaded=True,
        )


# -----------------------------------------------------------------------------
# Utilities
# -----------------------------------------------------------------------------
_singleton: Optional[Notifier] = None

def get_notifier() -> Notifier:
    """Singleton مناسب للاستعمال من صفحات الـUI بدون إعادة إنشاء الثريد."""
    global _singleton
    if _singleton is None:
        _singleton = Notifier()
    return _singleton


def _esc(s: Optional[str]) -> str:
    if not s:
        return ""
    return (
        s.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
        .replace("'", "&apos;")
    )
