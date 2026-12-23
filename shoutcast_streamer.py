"""
shoutcast_streamer.py  --  ShoutcastStreamer

بيبعت ملفات الصوت لراديو Shoutcast أو Icecast عن طريق ffmpeg.
الاتصال بيفضل مفتوح بين الأغاني (بيبعت صمت) عشان المستمعين مايتقطعوش.
"""

import base64
import os
import shutil
import socket
import subprocess
import threading
import time

FFMPEG = os.getenv("FFMPEG_PATH", "ffmpeg")
BITRATE = "128k"
SILENCE_SECONDS = 2


class ShoutcastStreamer:
    def __init__(self):
        self.host = os.getenv("RADIO_HOST", "").strip()
        self.port = int((os.getenv("RADIO_PORT", "0") or "0").strip())
        self.password = os.getenv("RADIO_PASSWORD", "").strip()
        self.protocol = os.getenv("RADIO_PROTOCOL", "shoutcast").strip().lower()
        self.mount = os.getenv("RADIO_MOUNT", "/stream").strip() or "/stream"
        self.sid = os.getenv("RADIO_SID", "").strip()
        self.name = os.getenv("RADIO_NAME", "Highrise Radio").strip()

        self._lock = threading.Lock()
        self._job = None            # (path, title) في انتظار التشغيل
        self._proc = None           # عملية ffmpeg الحالية
        self._playing = False
        self._job_evt = threading.Event()
        self._thread = None
        self._silence = b""

    # ------------------------------------------------------------------
    # الواجهة اللي البوت بينادي عليها
    # ------------------------------------------------------------------
    def start(self):
        if not (self.host and self.port and self.password):
            print("ERROR: بيانات الراديو ناقصة في .env (RADIO_HOST / RADIO_PORT / RADIO_PASSWORD)")
            return
        if shutil.which(FFMPEG) is None:
            print("ERROR: ffmpeg مش مثبت أو مش موجود في الـ PATH")
            return
        self._silence = self._make_silence()
        if not self._silence:
            print("ERROR: ffmpeg فشل في تجهيز الصمت")
            return
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        print(f"📻 الراديو: بيحاول يتصل بـ {self.host}:{self.port} ({self.protocol})")

    def play(self, path, title=""):
        with self._lock:
            self._job = (path, title)
            self._kill_proc()           # لو فيه أغنية شغالة، تتقطع
        self._job_evt.set()

    def stop(self):
        with self._lock:
            self._job = None
            self._kill_proc()

    def is_playing(self):
        return self._playing or self._job is not None

    # ------------------------------------------------------------------
    # داخلي
    # ------------------------------------------------------------------
    def _kill_proc(self):
        proc = self._proc
        if proc and proc.poll() is None:
            try:
                proc.kill()
            except Exception:
                pass

    def _make_silence(self):
        cmd = [
            FFMPEG, "-loglevel", "error",
            "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo",
            "-t", str(SILENCE_SECONDS),
            "-c:a", "libmp3lame", "-b:a", BITRATE, "-f", "mp3", "pipe:1",
        ]
        try:
            return subprocess.run(cmd, capture_output=True, timeout=30).stdout
        except Exception as e:
            print("silence error:", e)
            return b""

    def _connect(self):
        sock = socket.create_connection((self.host, self.port), timeout=10)
        sock.settimeout(30)

        if self.protocol == "icecast":
            auth = base64.b64encode(f"source:{self.password}".encode()).decode()
            req = (
                f"SOURCE {self.mount} HTTP/1.0\r\n"
                f"Authorization: Basic {auth}\r\n"
                "Content-Type: audio/mpeg\r\n"
                f"ice-name: {self.name}\r\n"
                "ice-public: 0\r\n"
                "User-Agent: DJBot\r\n\r\n"
            )
            sock.sendall(req.encode("utf-8"))
            resp = sock.recv(1024)
            if b"200" not in resp.split(b"\r\n")[0]:
                sock.close()
                raise RuntimeError(f"Icecast رفض الاتصال: {resp[:80]!r}")
        else:
            pw = self.password + (f":#{self.sid}" if self.sid else "")
            sock.sendall(f"{pw}\r\n".encode("utf-8"))
            resp = sock.recv(1024)
            if not resp.startswith(b"OK"):
                sock.close()
                raise RuntimeError(f"Shoutcast رفض الاتصال (كلمة السر أو المنفذ غلط): {resp[:80]!r}")
            headers = (
                f"icy-name:{self.name}\r\n"
                "icy-genre:Various\r\n"
                "icy-pub:0\r\n"
                f"icy-br:{BITRATE.rstrip('k')}\r\n"
                "content-type:audio/mpeg\r\n\r\n"
            )
            sock.sendall(headers.encode("utf-8"))

        return sock

    def _take_job(self):
        with self._lock:
            job, self._job = self._job, None
        return job

    def _stream_file(self, sock, job):
        path, title = job
        cmd = [
            FFMPEG, "-loglevel", "error", "-re", "-i", path,
            "-vn", "-ac", "2", "-ar", "44100",
            "-c:a", "libmp3lame", "-b:a", BITRATE, "-f", "mp3", "pipe:1",
        ]
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        with self._lock:
            self._proc = proc
        self._playing = True
        print(f"🎵 بيبث: {title}")
        try:
            while True:
                chunk = proc.stdout.read(4096)
                if not chunk:
                    break
                sock.sendall(chunk)
        finally:
            self._playing = False
            if proc.poll() is None:
                proc.kill()
            with self._lock:
                if self._proc is proc:
                    self._proc = None

    def _run(self):
        while True:
            sock = None
            try:
                sock = self._connect()
                print("📻 الراديو: اتصل بنجاح")
                while True:
                    job = self._take_job()
                    if job:
                        self._job_evt.clear()
                        self._stream_file(sock, job)
                    else:
                        sock.sendall(self._silence)
                        self._job_evt.wait(timeout=SILENCE_SECONDS - 0.1)
            except Exception as e:
                print("📻 الراديو: خطأ -", e, "— إعادة المحاولة بعد 5 ثواني")
                time.sleep(5)
            finally:
                if sock:
                    try:
                        sock.close()
                    except Exception:
                        pass