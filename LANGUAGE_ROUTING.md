# Текущий realtime RU/EN режим: small на GTX 1650

Эта версия заменяет предыдущий медленный каскад tiny + distil-small.en + small CPU.

## Запуск

Из D:\game-live-translator:
```powershell
.\.venv\Scripts\python.exe src\live_translator.py
```

Перед [AI] Models ready должны появиться:
- [STT] Loading small / CUDA / int8_float16 (offline)
- [STT] GPU warmed up ...

Модель прогревается настоящим decode до начала захвата. При ошибке CUDA приложение
останавливается с диагностикой, вместо скрытого перехода на медленный CPU.
Новых пакетов, драйверов и моделей в этой итерации не устанавливалось.

cuda_runtime.py находит уже установленные CUDA 12 и cuDNN 9. Каталоги добавляются
через os.add_dll_directory и PATH только текущего Python-процесса.
Глобальные настройки Windows не меняются. Сейчас использованы:
- C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v12.8\bin
- C:\Program Files\NVIDIA\CUDNN\v9.24\bin\12.9\x64

Основание для совместимости:
[официальный faster-whisper README](https://github.com/SYSTRAN/faster-whisper#gpu),
[установка cuDNN для Windows](https://docs.nvidia.com/deeplearning/cudnn/installation/latest/windows.html).
Окончательная проверка здесь — успешный локальный decode, а не только наличие DLL.

## Обработка

Одна small multilingual CUDA INT8/FP16 выполняет LID и максимум один decode.
Это два вызова encoder, но нет отдельной tiny, переключения моделей, ленивой
загрузки small посреди разговора или повторного медленного decode.

Это EN/RU gaming mode, а не автоматический перевод всех языков:
- top=ru, p>=0.85 и en<=0.10, длительность >=1.5 s: русский пропускается до decode.
- Такой же уверенный ru на коротком сегменте: decode на русском; кириллица
  подтверждает пропуск. Сам LID не уничтожает короткий GG.
- Остальное декодируется на английском, независимо от низкого en или метки pl/ko/th.
- Низкая уверенность сама по себе больше не вызывает DROP NON-EN.
- Принудительный decode language не является измерением LID; в итоговом результате
  возвращаются реальная метка и вероятность small LID.

Остаётся неизбежный компромисс: неуверенная русская речь может пройти английский
decode; уверенно ошибочный LID тоже возможен. Пороги не гарантируют безошибочности
на всех игровых микрофонах и при смешении языков внутри одной реплики.

Whisper no_speech skip отключён внутри decode: решения принимает наш видимый фильтр.
Для точного короткого callout из профиля допускается logprob до -1.6 и no_speech
до 0.80; общие ограничения сохраняются. Огромного hotwords prompt нет.

## Valorant

valorant_profile.py — общий источник VALORANT_AGENTS, VALORANT_TERMS,
SHORT_CALLOUTS и SHORT_TRANSLATIONS. Прямые конструкции агента используют тот же
список, что защита терминов. Существующие пользовательские написания сохранены.

В valorant_stt_corrector.py добавлено только контекстное:
целая реплика 1 H B / one H B длительностью <=2 s → 1 HP.
Произвольные длинные фразы не переписываются.
Jet-Night 710 не превращается выдуманным правилом в Jett 70.

audio_queue увеличена с 1 до 4 для кратких всплесков. Она остаётся ограниченной:
при перегрузке старый элемент вытесняется с явным DROP AUDIO. Неограниченная очередь
только спрятала бы проблему за растущей задержкой. Логируется QUEUE wait.
VAD, Sonar source, Qt в main thread, AI/audio threads и shutdown сохранены.

## Измерения 2026-09-06

Одна фраза, одинаковая модель small:
- CUDA float16: повторный проход 2.76 s.
- CUDA int8_float16: повторный проход 0.85 s.
Поэтому используется int8_float16.

Итоговый реальный GPU-STT + игровой перевод на 15 синтетических Windows SAPI WAV:
- 12/12 английских приняты, включая GG, 1 HP, Sage, Omen, Jett, Neon, One second.
- 3/3 русских отфильтрованы.
- Медиана принятого STT с LID: 740 ms, максимум 839 ms.
- Загрузка с прогревом: 2.02 s, до начала захвата.
- Максимум системной VRAM: 2207 MiB; это весь GPU, не память только приложения.
- Максимум суммарной GPU utilization: 92%; короткие пики при decode.
- Valorant в этот момент не запускался; FPS impact не измерен.

Отдельный тест реальных AI thread + Marian/Valorant + невидимого Qt:
12 готовых EN-сегментов поданы каждые 0.8 s.
12/12 опубликованы, 0 переполнений, максимум queue wait 59 ms,
максимум AI latency 872 ms, оба workers завершились по SIGINT.
В этом тесте синтетический producer заменял WASAPI/VAD; он не доказывает
качество сегментации живого чата или видимость overlay над игрой.

С учётом MIN_SILENCE_MS=250 ориентир после конца реплики без очереди около 1 s.
Это оценка, а не замер end-to-end в Valorant. Не включает длительность самой речи.

## Воспроизведение

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe src\benchmark_stt_gpu.py
```

Доказательства:
- samples/gpu_benchmark.json — окончательный прогон.
- samples/stream_smoke.json, samples/stream_smoke.log — тест очереди и shutdown.
- samples/language_smoke/*.wav — синтетические тестовые входы.
- Старые results.json, short_results.json и gpu_results.json в language_smoke —
  предыдущие прогоны, не финальные результаты текущего режима.

Следующая проверка в игре: одинаковая сцена и настройки FPS с приложением и без,
FPS/frame-time, доступная VRAM, STT/QUEUE wait, реальные EN/RU записи и эталон.
Без неё нельзя обещать отсутствие влияния на FPS или отсутствие потерь важных фраз.

