import argparse
import queue
import signal
import sys
import threading
import time
import traceback
from collections import deque

import numpy as np
import pyaudiowpatch as pyaudio
import torch

from scipy.signal import resample_poly

from silero_vad import (
    load_silero_vad,
    VADIterator,
)

from PySide6.QtCore import QTimer
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QApplication,
    QMenu,
    QStyle,
    QSystemTrayIcon,
)

from stt import SpeechRecognizer
from translator import RussianTranslator
from gaming_translator import GamingTranslator
from valorant_stt_corrector import ValorantSTTCorrector
from overlay import SubtitleOverlay
from audio_devices import (
    AudioSourceError, capture_format, choose_source, log_device,
    loopback_devices, resolve_name, source_arguments, validate_format,
)


# ============================================================
# CONFIG
# ============================================================

TARGET_RATE = 16000

# 1536 samples @ 48 kHz = 32 ms
# После ресемплинга 48 -> 16 kHz:
# 1536 / 3 = 512 samples
VAD_CHUNK = 512

# Было 0.5.
# Подняли, чтобы уменьшить срабатывания на игровые SFX.
VAD_THRESHOLD = 0.5

# Сколько тишины ждать перед завершением реплики.
MIN_SILENCE_MS = 250

# Сохраняем ~256 ms звука до VAD start,
# чтобы не обрезать начало слова.
PRE_ROLL_CHUNKS = 12

# Слишком короткие события часто являются SFX/щелчками.
MIN_SEGMENT_SECONDS = 0.20

# Длинную непрерывную речь режем на части.
MAX_SEGMENT_SECONDS = 4.5


# ============================================================
# SHARED STATE
# ============================================================

stop_event = threading.Event()
ai_ready_event = threading.Event()

audio_queue = queue.Queue(
    maxsize=4
)

subtitle_queue = queue.Queue(
    maxsize=20
)


# ============================================================
# QUEUE HELPERS
# ============================================================

def put_latest(q, item):
    """
    Помещает новый элемент в очередь.

    Если очередь заполнена:
    выбрасываем самый старый элемент,
    потому что для live subtitles свежая реплика важнее.
    """

    try:
        q.put_nowait(item)
        return

    except queue.Full:
        pass

    try:
        q.get_nowait()
        if q is audio_queue:
            print("[DROP AUDIO] queue full: oldest pending segment replaced")

    except queue.Empty:
        pass

    try:
        q.put_nowait(item)

    except queue.Full:
        pass


# ============================================================
# AI WORKER
# ============================================================

def ai_worker():
    try:
        print("[AI] Loading models...")

        stt = SpeechRecognizer()

        base_translator = RussianTranslator()

        translator = GamingTranslator(
            base_translator
        )

        stt_corrector = ValorantSTTCorrector()

        # Прогрев переводчика.
        base_translator.translate(
            "Hello."
        )

        print("[AI] Models ready.")

        ai_ready_event.set()

        while not stop_event.is_set():

            try:
                audio, queued_at = audio_queue.get(
                    timeout=0.15
                )

            except queue.Empty:
                continue

            if stop_event.is_set():
                break

            duration = (
                len(audio)
                / TARGET_RATE
            )

            processing_start = time.perf_counter()
            print(f"[QUEUE] wait={(processing_start-queued_at)*1000:.0f} ms; "
                  f"pending={audio_queue.qsize()}")

            # =================================================
            # SPEECH TO TEXT
            # =================================================

            stt_result = (
                stt.transcribe_samples(
                    audio
                )
            )

            english = (
                stt_result["text"]
                .strip()
            )

            # =================================================
            # DROP BAD / UNWANTED AUDIO
            # =================================================

            if not stt_result["accepted"]:

                print()
                print("-" * 60)

                print(
                    f"[DROP {duration:.2f}s]"
                )

                print(
                    f"Reason: "
                    f"{stt_result['drop_reason']}"
                )

                print(
                    f"Language: "
                    f"{stt_result['language']} "
                    f"("
                    f"{stt_result['language_probability']:.2f}"
                    f")"
                )

                print(
                    f"Text: "
                    f"{stt_result['text']}"
                )

                print(
                    f"LogProb: "
                    f"{stt_result['avg_logprob']:.2f}"
                )

                print(
                    f"NoSpeech: "
                    f"{stt_result['no_speech_prob']:.2f}"
                )

                print(
                    f"STT: "
                    f"{stt_result['time'] * 1000:.0f} ms"
                )

                print("-" * 60)

                continue

            if not english:
                continue

            # =================================================
            # VALORANT STT CORRECTION
            # =================================================
            #
            # Корректор должен работать ПОСЛЕ Whisper,
            # когда english уже получен, но ДО перевода.
            #
            # raw_english сохраняем для диагностики.
            # =================================================

            raw_english = english

            english = stt_corrector.correct(
                english,
                duration=duration,
            )

            if english != raw_english:
                print(
                    f"[STT CORRECTED] "
                    f"{raw_english} -> {english}"
                )

            # =================================================
            # TRANSLATION
            # =================================================

            translation_start = (
                time.perf_counter()
            )

            russian = translator.translate(
                english
            )

            translation_time = (
                time.perf_counter()
                - translation_start
            )

            processing_time = (
                time.perf_counter()
                - processing_start
            )

            ai_latency = (
                time.perf_counter()
                - queued_at
            )

            # =================================================
            # SEND TO OVERLAY
            # =================================================

            put_latest(
                subtitle_queue,
                {
                    "english": english,
                    "russian": russian,
                },
            )

            # =================================================
            # LOG
            # =================================================

            print()
            print("=" * 60)

            print(
                f"[VOICE {duration:.2f}s]"
            )

            print(
                f"Language: "
                f"{stt_result['language']} "
                f"("
                f"{stt_result['language_probability']:.2f}"
                f")"
            )

            print(
                f"Confidence: "
                f"logprob="
                f"{stt_result['avg_logprob']:.2f}, "
                f"no_speech="
                f"{stt_result['no_speech_prob']:.2f}"
            )

            print(
                f"EN: {english}"
            )

            print(
                f"RU: {russian}"
            )

            print(
                f"STT: "
                f"{stt_result['time'] * 1000:.0f} ms"
            )

            print(
                f"Translation: "
                f"{translation_time * 1000:.0f} ms"
            )

            print(
                f"Processing: "
                f"{processing_time * 1000:.0f} ms"
            )

            print(
                f"AI latency: "
                f"{ai_latency * 1000:.0f} ms"
            )

            print("=" * 60)

    except Exception:
        print()
        print("[AI ERROR]")

        traceback.print_exc()

        stop_event.set()

    finally:
        # Если AI не загрузился,
        # audio worker не должен зависнуть навечно.
        ai_ready_event.set()

        print("[AI] Stopped.")


# ============================================================
# AUDIO + VAD WORKER
# ============================================================

def audio_worker(source_name):
    try:
        print(
            "[VAD] Loading Silero..."
        )

        vad_model = load_silero_vad(
            onnx=True
        )

        vad = VADIterator(
            vad_model,
            threshold=VAD_THRESHOLD,
            sampling_rate=TARGET_RATE,
            min_silence_duration_ms=(
                MIN_SILENCE_MS
            ),
            speech_pad_ms=0,
        )

        print("[VAD] Ready.")

        print(
            "[AUDIO] Waiting for AI..."
        )

        # Ждём загрузку Whisper/Translator.
        while (
            not ai_ready_event.is_set()
            and not stop_event.is_set()
        ):
            time.sleep(0.05)

        if stop_event.is_set():
            return

        # =====================================================
        # AUDIO STATE
        # =====================================================

        pre_roll = deque(
            maxlen=PRE_ROLL_CHUNKS
        )

        vad_samples_seen = 0
        speech_start_sample = None
        
        speaking = False

        speech_chunks = []
        speech_sample_count = 0

        pending = np.empty(
            0,
            dtype=np.float32,
        )

        # =====================================================
        # OPEN WASAPI LOOPBACK
        # =====================================================

        with pyaudio.PyAudio() as p:

            device = resolve_name(loopback_devices(p), source_name)
            validate_format(p, device)
            log_device(device)
            input_rate, channels, input_chunk, up, down = capture_format(device)

            print()
            print(
                f"[AUDIO] "
                f"{device['name']}"
            )

            print(
                f"[AUDIO] Input block={input_chunk}; resample={up}/{down}; VAD=512 @ 16000 Hz"
            )

            stream = p.open(
                format=pyaudio.paInt16,
                channels=channels,
                rate=input_rate,
                input=True,
                input_device_index=(
                    int(device["index"])
                ),
                frames_per_buffer=(
                    input_chunk
                ),
            )

            try:
                print("[SYSTEM] Live capture started.")
                while not stop_event.is_set():

                    # =========================================
                    # READ AUDIO
                    # =========================================

                    raw = stream.read(
                        input_chunk,
                        exception_on_overflow=False,
                    )

                    # =========================================
                    # INT16 CHANNELS -> FLOAT32 MONO
                    # =========================================

                    stereo = np.frombuffer(
                        raw,
                        dtype=np.int16,
                    )

                    stereo = stereo.reshape(
                        -1,
                        channels,
                    )

                    mono = (
                        stereo
                        .astype(np.float32)
                        .mean(axis=1)
                    )

                    mono /= 32768.0

                    # =========================================
                    # ENDPOINT RATE -> 16 kHz
                    # =========================================

                    samples = resample_poly(
                        mono,
                        up=up,
                        down=down,
                    ).astype(
                        np.float32
                    )

                    pending = np.concatenate(
                        (
                            pending,
                            samples,
                        )
                    )

                    # =========================================
                    # SILERO STREAM
                    # =========================================

                    while (
                        len(pending)
                        >= VAD_CHUNK
                    ):

                        chunk = pending[
                            :VAD_CHUNK
                        ]

                        pending = pending[
                            VAD_CHUNK:
                        ]

                        vad_chunk = (
                            torch.from_numpy(
                                chunk.copy()
                            ).float()
                        )

                        vad_samples_seen += len(chunk)

                        event = vad(
                            vad_chunk
                        )

                        # =====================================
                        # CURRENTLY NOT SPEAKING
                        # =====================================

                        if not speaking:

                            if (
                                event is not None
                                and "start" in event
                            ):

                                speaking = True

                                speech_start_sample = event["start"]

                                # Добавляем pre-roll,
                                # чтобы не потерять начало слова.
                                speech_chunks = [
                                    x.copy()
                                    for x
                                    in pre_roll
                                ]

                                speech_chunks.append(
                                    chunk.copy()
                                )

                                speech_sample_count = (
                                    sum(
                                        len(x)
                                        for x
                                        in speech_chunks
                                    )
                                )

                                pre_roll.clear()

                                print(
                                    "[VOICE] "
                                    "speech started"
                                )

                            else:
                                pre_roll.append(
                                    chunk.copy()
                                )

                        # =====================================
                        # CURRENTLY SPEAKING
                        # =====================================

                        else:
                            speech_chunks.append(
                                chunk.copy()
                            )

                            speech_sample_count += (
                                len(chunk)
                            )

                            reached_end = (
                                event is not None
                                and "end" in event
                            )

                            reached_limit = (
                                speech_sample_count
                                >= (
                                    TARGET_RATE
                                    * MAX_SEGMENT_SECONDS
                                )
                            )

                            if (
                                reached_end
                                or reached_limit
                            ):

                                audio = np.concatenate(speech_chunks)
                                buffer_duration = len(audio) / TARGET_RATE

                                # VAD timestamps have no padding; keep the full buffer for Whisper.
                                speech_end_sample = (
                                    event["end"] if reached_end else vad_samples_seen
                                )
                                speech_duration = max(
                                    0, speech_end_sample - speech_start_sample
                                ) / TARGET_RATE

                                if speech_duration >= MIN_SEGMENT_SECONDS:
                                    put_latest(audio_queue, (audio, time.perf_counter()))
                                    print(
                                        f"[VOICE] queued: speech={speech_duration:.2f}s; "
                                        f"buffer={buffer_duration:.2f}s"
                                    )
                                else:
                                    print(
                                        f"[DROP AUDIO] Too short: speech={speech_duration:.2f}s; "
                                        f"buffer={buffer_duration:.2f}s"
                                    )

                                # =================================
                                # RESET SEGMENT
                                # =================================

                                speaking = False

                                speech_chunks = []
                                speech_sample_count = 0
                                speech_start_sample = None

                                pre_roll.clear()

                                # Если сегмент закончился только
                                # из-за MAX_SEGMENT_SECONDS,
                                # сбрасываем VAD state вручную.
                                if reached_limit:
                                    vad.reset_states()
                                    vad_samples_seen = 0

            finally:
                stream.stop_stream()
                stream.close()

    except Exception:
        print()
        print("[AUDIO ERROR]")

        traceback.print_exc()

        stop_event.set()

    finally:
        print("[AUDIO] Stopped.")


# ============================================================
# APPLICATION
# ============================================================

def main():
    parser = argparse.ArgumentParser(description="Game Live Translator")
    source_arguments(parser)
    args = parser.parse_args()
    try:
        with pyaudio.PyAudio() as p:
            source_name = choose_source(p, args)["name"]
    except (AudioSourceError, OSError) as exc:
        print(f"[AUDIO ERROR] {exc}")
        return 2
    except KeyboardInterrupt:
        return 130

    print("=" * 60)
    print("GAME LIVE TRANSLATOR")
    print("=" * 60)

    print(
        "[SYSTEM] Ctrl+C or tray -> Exit to stop."
    )

    # ========================================================
    # QT APPLICATION
    # ========================================================

    app = QApplication(
        sys.argv
    )

    # Overlay часто скрыт.
    # Qt не должен завершать приложение,
    # когда нет видимых окон.
    app.setQuitOnLastWindowClosed(
        False
    )

    # ========================================================
    # OVERLAY
    # ========================================================

    overlay = SubtitleOverlay(
        subtitle_queue
    )

    # Сохраняем ссылку,
    # чтобы объект не был собран GC.
    _ = overlay

    # ========================================================
    # SYSTEM TRAY
    # ========================================================

    tray_icon = (
        app.style().standardIcon(
            QStyle.StandardPixmap.SP_MediaPlay
        )
    )

    tray = QSystemTrayIcon(
        tray_icon
    )

    tray.setToolTip(
        "Game Live Translator"
    )

    tray_menu = QMenu()

    exit_action = QAction(
        "Выход"
    )

    tray_menu.addAction(
        exit_action
    )

    tray.setContextMenu(
        tray_menu
    )

    tray.show()

    # ========================================================
    # SHUTDOWN
    # ========================================================

    shutdown_started = False

    def request_shutdown(*_):
        nonlocal shutdown_started

        if shutdown_started:
            return

        shutdown_started = True

        print()
        print(
            "[SYSTEM] Shutdown requested..."
        )

        stop_event.set()

        app.quit()

    exit_action.triggered.connect(
        request_shutdown
    )

    # ========================================================
    # CTRL+C
    # ========================================================

    signal.signal(
        signal.SIGINT,
        request_shutdown,
    )

    # Qt event loop может задерживать
    # обработку Python SIGINT.
    #
    # Таймер периодически отдаёт управление
    # Python interpreter.
    signal_timer = QTimer()

    signal_timer.timeout.connect(
        lambda: None
    )

    signal_timer.start(
        100
    )

    # ========================================================
    # MONITOR WORKERS
    # ========================================================

    worker_timer = QTimer()

    def check_worker_state():
        if stop_event.is_set():
            request_shutdown()

    worker_timer.timeout.connect(
        check_worker_state
    )

    worker_timer.start(
        200
    )

    # ========================================================
    # START WORKERS
    # ========================================================

    ai_thread = threading.Thread(
        target=ai_worker,
        name="AIWorker",
        daemon=True,
    )

    audio_thread = threading.Thread(
        target=audio_worker,
        args=(source_name,),
        name="AudioWorker",
        daemon=True,
    )

    ai_thread.start()
    audio_thread.start()

    # ========================================================
    # QT EVENT LOOP
    # ========================================================

    exit_code = app.exec()

    # ========================================================
    # CLEAN SHUTDOWN
    # ========================================================

    stop_event.set()

    print(
        "[SYSTEM] Waiting for workers..."
    )

    audio_thread.join(
        timeout=3.0
    )

    ai_thread.join(
        timeout=3.0
    )

    tray.hide()

    print(
        "[SYSTEM] Stopped."
    )

    return exit_code


# ============================================================
# ENTRY POINT
# ============================================================

if __name__ == "__main__":
    sys.exit(
        main()
    )