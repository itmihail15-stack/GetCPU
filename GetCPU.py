import ctypes
import hashlib
import multiprocessing
import os
import platform
import tempfile
import time
import traceback

os.system("")

C_CYAN = "\033[96m"
C_GREEN = "\033[92m"
C_YELLOW = "\033[93m"
C_BOLD = "\033[1m"
C_RESET = "\033[0m"

BASELINE = {
    "cpu_single": 1.8,
    "cpu_multi": 0.45,
    "ram": 1.2,
    "disk_write": 500.0,
    "disk_read": 800.0,
}


def get_ram_gb() -> str:
    if platform.system() == "Windows":
        class MEMORYSTATUSEX(ctypes.Structure):
            _fields_ = [
                ("dwLength", ctypes.c_ulong),
                ("dwMemoryLoad", ctypes.c_ulong),
                ("ullTotalPhys", ctypes.c_ulonglong),
                ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong),
                ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong),
                ("ullAvailVirtual", ctypes.c_ulonglong),
                ("sullAvailExtendedVirtual", ctypes.c_ulonglong),
            ]
        stat = MEMORYSTATUSEX()
        stat.dwLength = ctypes.sizeof(stat)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):
            return f"{round(stat.ullTotalPhys / (1024 ** 3), 1)} ГБ"
    return "Н/Д"


def get_system_info() -> dict:
    return {
        "ОС": f"{platform.system()} {platform.release()}",
        "Архитектура": platform.machine(),
        "Процессор": platform.processor() or "Standard CPU",
        "Логические ядра": str(os.cpu_count() or 2),
        "Оперативная память": get_ram_gb(),
    }


def _cpu_worker(iterations: int) -> int:
    count = 0
    for i in range(iterations):
        h = hashlib.sha256(f"payload_{i}".encode()).hexdigest()
        if h.startswith("00"):
            count += 1
    return count


def bench_cpu_single(iterations: int = 800_000) -> float:
    start = time.perf_counter()
    _cpu_worker(iterations)
    return time.perf_counter() - start


def bench_cpu_multi(iterations: int = 800_000) -> float:
    cores = os.cpu_count() or 2
    chunk = iterations // cores
    start = time.perf_counter()
    with multiprocessing.Pool(processes=cores) as pool:
        pool.map(_cpu_worker, [chunk] * cores)
    return time.perf_counter() - start


def bench_ram(size: int = 12_000_000) -> float:
    start = time.perf_counter()
    data = [i ^ 0x5A5A5A for i in range(size)]
    copy_data = data.copy()
    copy_data.sort()
    del data, copy_data
    return time.perf_counter() - start


def bench_disk(file_size_mb: int = 256) -> tuple[float, float]:
    chunk = os.urandom(1024 * 1024)
    temp_path = os.path.join(tempfile.gettempdir(), "getcpu_temp.bin")

    try:
        start_w = time.perf_counter()
        with open(temp_path, "wb") as f:
            for _ in range(file_size_mb):
                f.write(chunk)
            f.flush()
            os.fsync(f.fileno())
        write_time = time.perf_counter() - start_w
        write_speed = file_size_mb / max(write_time, 0.001)

        start_r = time.perf_counter()
        with open(temp_path, "rb") as f:
            while f.read(1024 * 1024):
                pass
        read_time = time.perf_counter() - start_r
        read_speed = file_size_mb / max(read_time, 0.001)

    finally:
        if os.path.exists(temp_path):
            os.remove(temp_path)

    return write_speed, read_speed


def calculate_score(metric: str, value: float, higher_is_better: bool = False) -> int:
    base = BASELINE[metric]
    if higher_is_better:
        return int((value / base) * 1000)
    return int((base / max(value, 0.001)) * 1000)


def run_step(label: str, func, *args):
    print(f"  [*] {label:<32}", end="", flush=True)
    res = func(*args)
    print(f"{C_GREEN}Готово{C_RESET}")
    return res


def main():
    line = "=" * 56
    print(f"{C_CYAN}{line}{C_RESET}")
    print(f"{C_BOLD}   GetCPU — Тест производительности устройства{C_RESET}")
    print(f"{C_CYAN}{line}{C_RESET}\n")

    print(f"{C_BOLD}Характеристики системы:{C_RESET}")
    for k, v in get_system_info().items():
        print(f"  {k:<20}: {C_CYAN}{v}{C_RESET}")
    print()

    print(f"{C_BOLD}Запуск тестов:{C_RESET}")
    results = {}
    results["cpu_single"] = run_step("CPU (Single-Core)...", bench_cpu_single)
    results["cpu_multi"] = run_step("CPU (Multi-Core)...", bench_cpu_multi)
    results["ram"] = run_step("Memory (RAM)...", bench_ram)
    results["disk_write"], results["disk_read"] = run_step("Disk (Read/Write)...", bench_disk)
    print()

    scores = {
        "cpu_single": calculate_score("cpu_single", results["cpu_single"]),
        "cpu_multi": calculate_score("cpu_multi", results["cpu_multi"]),
        "ram": calculate_score("ram", results["ram"]),
        "disk_write": calculate_score("disk_write", results["disk_write"], higher_is_better=True),
        "disk_read": calculate_score("disk_read", results["disk_read"], higher_is_better=True),
    }
    total_score = sum(scores.values()) // len(scores)

    rows = [
        ("CPU Single-Core", f"{results['cpu_single']:.2f} с", scores["cpu_single"]),
        ("CPU Multi-Core", f"{results['cpu_multi']:.2f} с", scores["cpu_multi"]),
        ("Memory (RAM)", f"{results['ram']:.2f} с", scores["ram"]),
        ("Disk Write", f"{results['disk_write']:.0f} МБ/с", scores["disk_write"]),
        ("Disk Read", f"{results['disk_read']:.0f} МБ/с", scores["disk_read"]),
    ]

    sep = "+----------------------+----------------+------------+"
    print(sep)
    print(f"| {'Тест':<20} | {'Показатель':>14} | {'Score':>10} |")
    print(sep)
    for name, val, sc in rows:
        print(f"| {name:<20} | {val:>14} | {C_GREEN}{sc:>10}{C_RESET} |")
    print(sep)

    print(f"\n{C_CYAN}{line}{C_RESET}")
    print(f"   {C_BOLD}Итоговый индекс GetCPU:{C_RESET} {C_YELLOW}{C_BOLD}{total_score} баллов{C_RESET}")
    print(f"{C_CYAN}{line}{C_RESET}")


if __name__ == "__main__":
    multiprocessing.freeze_support()
    try:
        main()
    except Exception:
        print("\nПроизошла ошибка при выполнении:")
        traceback.print_exc()
    input("\nНажмите Enter, чтобы закрыть окно...")

