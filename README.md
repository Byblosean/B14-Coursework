# B14 — Петрі-об’єктна модель інформаційної системи

Курсова робота, варіант B14. Попов Владислав, ІП-35.

## Структура
- `src/B14.Simulation` — власне ядро Петрі-об’єктного моделювання та модель B14, .NET 8.
- `tests/B14.Tests` — 29 автоматичних перевірок (консольний проєкт).
- `models` — PNML для п’яти базових стратегій; `diagrams` — схеми та їхні джерела.
- `experiments` — скрипти верифікації, відтворення первинного плану та додаткових серій.
- `analysis/data`, `analysis/tables`, `analysis/figures` — первинні CSV, статистичні оцінки та рисунки.
- `analysis/verification`, `analysis/v2_existing`, `analysis/v2_results` — верифікація, розширений аналіз і додаткові серії.
- `results/v2_evidence.zip`, `results/verification_evidence.zip` — фактичні журнали й результати запусків.

## Швидкий запуск
Потрібні .NET SDK із підтримкою net8.0 і .NET 8 runtime. Фактичний SDK експериментів: 10.0.400.

```powershell
dotnet run --project tests/B14.Tests -c Release
dotnet run --project src/B14.Simulation -c Release -- --time 10000 --scale 0.5 --strategy S4 --seed 42
```

Для відтворення контрольних запусків (без 3640 нових прогонів):

```powershell
python experiments/run_v2.py --verify-only
```

Для повторного статистичного оброблення з кореня проєкту (не повторного моделювання):

```powershell
python -m pip install -r analysis/requirements.txt
python analysis/analyze.py
python analysis/verification/analyze_verification.py --data analysis/data
python analysis/v2_existing/analyze_existing.py
python analysis/v2_results/analyze_v2.py --evidence results/v2_evidence.zip --original analysis/data
python analysis/v2_results/final_report_checks.py
```

Первинні 7086 запусків можна відтворювати за `experiments/replay_experiments.py` після збірки; повний повтор цієї серії відновленим скриптом не проводився. Додатковий план `experiments/run_v2.py` виконав 3640 запусків; усі фактичні результати вже збережено. Повторювати довгі експерименти для здачі не потрібно. Додаткові контрольні перевірки, 29 тестів і 40 відтворень зафіксовано в журналах. 10726 експериментальних + 130 верифікаційних прогонів = 10856; короткі протоколи, тести та контрольні повтори не входять до підсумку.

Базова місткість M=2 — припущення моделі; A/B потребують по одиниці, C — усю пам’ять. Пріоритет діє серед дозволених переходів; обслуговування невитіснювальне. За перевантаження оцінки стосуються скінченного горизонту. Детальні обмеження та результати — у пояснювальній записці.
