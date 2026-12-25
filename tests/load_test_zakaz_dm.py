"""
Нагрузочное тестирование АРМ ИС «Заказ-ДМ» (ЛР9):
Авторизация (mgr_msk001) + 100 параллельных HTTP-запросов в 10 потоков
на маршруты '/', '/api/orders' и '/api/pickup' (всего 300 запросов).
Критерии приёмки: максимальное время отклика <= 1500 мс и 0% отказов.
"""
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import os
import sys
import time
import urllib.request

BASE = os.getenv("ZAKAZ_DM_BASE_URL", "http://127.0.0.1:8765").rstrip("/")
REQUESTS = int(os.getenv("ZAKAZ_DM_LOAD_REQUESTS", "100"))
AT_ONCE = int(os.getenv("ZAKAZ_DM_LOAD_THREADS", "10"))
MAX_LATENCY_MS = float(os.getenv("ZAKAZ_DM_MAX_MS", "1500"))


def login() -> str:
    body = json.dumps(
        {
            "action": "login",
            "login": "mgr_msk001",
            "password": "dm_password_2026",
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        BASE + "/api/auth/login",
        data=body,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        cookie = resp.headers.get("Set-Cookie", "").split(";")[0]
        if not cookie:
            raise SystemExit("Сервер не открыл сеанс (Set-Cookie отсутствует). Проверьте запуск АРМ.")
        return cookie


def one(path: str, cookie: str) -> tuple[bool, float]:
    started = time.perf_counter()
    req = urllib.request.Request(BASE + path, headers={"Cookie": cookie})
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            resp.read()
            ok = resp.status == 200
    except Exception:
        ok = False
    return ok, (time.perf_counter() - started) * 1000.0


def burst(title: str, path: str, cookie: str) -> tuple[bool, int, float, float]:
    started = time.perf_counter()
    times: list[float] = []
    ok = 0
    with ThreadPoolExecutor(max_workers=AT_ONCE) as pool:
        jobs = [pool.submit(one, path, cookie) for _ in range(REQUESTS)]
        for job in as_completed(jobs):
            good, ms = job.result()
            times.append(ms)
            ok += 1 if good else 0
    total = time.perf_counter() - started
    times.sort()
    avg_ms = sum(times) / len(times)
    max_ms = times[-1]
    print(
        f"{title} ({path}): {ok} из {REQUESTS} успешны, {total:.2f} с, "
        f"среднее {avg_ms:.0f} мс, самый долгий {max_ms:.0f} мс, "
        f"{REQUESTS / total:.0f} запросов/с"
    )
    passed = (ok == REQUESTS) and (max_ms <= MAX_LATENCY_MS)
    return passed, ok, avg_ms, max_ms


def main() -> None:
    cookie = login()
    print(f"Сеанс открыт (mgr_msk001) на {BASE}. Запросов на маршрут: {REQUESTS}, потоков: {AT_ONCE}.")
    routes = [
        ("Главная страница АРМ", "/"),
        ("Очередь заказов", "/api/orders"),
        ("Реестр выдачи и хранения", "/api/pickup"),
    ]
    all_passed = True
    total_ok = 0
    for title, path in routes:
        passed, ok_count, _, _ = burst(title, path, cookie)
        total_ok += ok_count
        if not passed:
            all_passed = False

    total_reqs = REQUESTS * len(routes)
    fail_rate = (total_reqs - total_ok) / total_reqs * 100.0
    print(f"\nИтого: {total_ok}/{total_reqs} успешны, отказов: {fail_rate:.2f}%, порог: <= {MAX_LATENCY_MS:.0f} мс.")
    if not all_passed:
        print("НАГРУЗОЧНЫЙ ТЕСТ НЕ ПРОЙДЕН!", file=sys.stderr)
        sys.exit(1)
    print("НАГРУЗОЧНЫЙ ТЕСТ УСПЕШНО ПРОЙДЕН!")


if __name__ == "__main__":
    main()
