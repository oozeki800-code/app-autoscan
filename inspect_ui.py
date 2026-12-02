"""調査用: MP Navigator EX の画面にあるボタンなどの一覧を書き出す。

使い方:
    python inspect_ui.py            # MP Navigator が起動していなければ起動してから調べる
    python inspect_ui.py --no-launch  # すでに開いている画面だけを調べる

結果は logs/ui_win32.txt, logs/ui_uia.txt と、画面のスクリーンショット logs/ui_*.png に保存する。
"""
import sys
import time
from pathlib import Path

from pywinauto import Application, Desktop

MPN_EXE = r"C:\Program Files (x86)\Canon\MP Navigator EX 2.0\mpnex20.exe"
LOG_DIR = Path(__file__).parent / "logs"


def find_or_start(no_launch: bool) -> int:
    """mpnex20.exe のプロセスIDを返す。なければ起動する。"""
    try:
        app = Application(backend="win32").connect(path=MPN_EXE, timeout=2)
        return app.process
    except Exception:
        if no_launch:
            sys.exit("MP Navigator が起動していません。")
    print("MP Navigator を起動します…")
    app = Application(backend="win32").start(f'"{MPN_EXE}"')
    time.sleep(15)  # 起動とスキャナーの初期化を待つ
    return app.process


def dump(backend: str, pid: int) -> None:
    out = LOG_DIR / f"ui_{backend}.txt"
    lines = []
    for i, win in enumerate(Desktop(backend=backend).windows(process=pid)):
        try:
            title = win.window_text()
            rect = win.rectangle()
        except Exception:
            continue
        lines.append(f"===== ウィンドウ {i}: '{title}' {rect} visible={win.is_visible()}")
        if not win.is_visible():
            continue
        for ctrl in win.descendants():
            try:
                info = ctrl.element_info
                lines.append(
                    f"  [{info.control_type or info.class_name}] "
                    f"class='{info.class_name}' text='{ctrl.window_text()}' "
                    f"id={getattr(info, 'control_id', '')} "
                    f"auto_id='{getattr(info, 'automation_id', '')}' "
                    f"rect={ctrl.rectangle()} visible={ctrl.is_visible()}"
                )
            except Exception as e:  # noqa: BLE001
                lines.append(f"  (読めない要素: {e})")
        if backend == "win32":
            try:
                win.capture_as_image().save(LOG_DIR / f"ui_{i}.png")
            except Exception:
                pass
    out.write_text("\n".join(lines), encoding="utf-8")
    print(f"{backend}: {len(lines)} 行 → {out}")


def main() -> None:
    LOG_DIR.mkdir(exist_ok=True)
    pid = find_or_start("--no-launch" in sys.argv)
    for backend in ("win32", "uia"):
        dump(backend, pid)


if __name__ == "__main__":
    main()
