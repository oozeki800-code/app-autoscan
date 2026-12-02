"""デスクトップから1クリックでスキャンして保存する。

MP Navigator EX 2.0 → ScanGear の画面を、手作業と同じ順に自動で操作する。
  1. MP Navigator を起動（すでに起動していればそれを使う）
  2. ワンクリックの「スキャン-1」→「スキャン」を押して ScanGear を開く
  3. 「プレビュー」を押す
  4. プレビュー画像から写真の部分を見つけ、その範囲に枠を描く
  5. 出力サイズの％の▲▼を押して、データサイズを目標の MB に近づける
  6. 「スキャン」を押す → MP Navigator が自動で保存する
  7. 保存されたファイルを確認して MP Navigator を閉じる

設定は同じフォルダの config.json で変える。
"""
import ctypes
import json
import logging
import re
import sys
import time
import traceback
from pathlib import Path

from pywinauto import Application, Desktop
from pywinauto.findwindows import ElementNotFoundError

BASE = Path(__file__).resolve().parent
CONFIG = json.loads((BASE / "config.json").read_text(encoding="utf-8"))
IDS = CONFIG["ids"]
TIMEOUT = CONFIG["timeouts_sec"]
IMAGE_EXTS = {".jpg", ".jpeg", ".tif", ".tiff", ".png", ".bmp", ".pdf"}
SCANGEAR_CLASS = "__Canon_ScanGear_Main__"
APP_TITLE = "自動スキャン"

(BASE / "logs").mkdir(exist_ok=True)
logging.basicConfig(
    filename=BASE / "logs" / "autoscan.log",
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
    encoding="utf-8",
)
log = logging.getLogger("autoscan")


class StepError(Exception):
    """どの手順で止まったかを利用者に伝えるための例外。"""


def popup(message: str, error: bool = False) -> None:
    flags = 0x10 if error else 0x40  # MB_ICONERROR / MB_ICONINFORMATION
    ctypes.windll.user32.MessageBoxW(None, message, APP_TITLE, flags | 0x40000)  # 最前面


def wait_until(check, timeout: float, step: str, interval: float = 0.5):
    """check() が真の値を返すまで待つ。時間切れなら StepError。"""
    end = time.time() + timeout
    while time.time() < end:
        try:
            result = check()
        except Exception:  # 画面が切り替わる途中は読めないことがある
            result = None
        if result:
            return result
        time.sleep(interval)
    raise StepError(f"「{step}」が {timeout} 秒たっても終わりませんでした。")


# ---------------------------------------------------------------- 保存ファイル
def list_images() -> dict:
    root = Path(CONFIG["save_dir"])
    if not root.exists():
        return {}
    return {p: p.stat().st_mtime for p in root.rglob("*") if p.suffix.lower() in IMAGE_EXTS}


def wait_new_files(before: dict) -> list:
    def check():
        new = [p for p, m in list_images().items() if p not in before or m != before[p]]
        if not new:
            return None
        sizes = {p: p.stat().st_size for p in new}
        time.sleep(2)  # 書き込み途中でないか、サイズが変わらないことを確かめる
        if all(p.stat().st_size == s and s > 0 for p, s in sizes.items()):
            return sorted(new)
        return None

    return wait_until(check, TIMEOUT["save"], "保存", interval=1)


# ---------------------------------------------------------------- MP Navigator
def start_mp_navigator() -> Application:
    exe = CONFIG["mpn_exe"]
    try:
        app = Application(backend="win32").connect(path=exe, timeout=1)
        log.info("起動済みの MP Navigator を使います (pid=%s)", app.process)
    except Exception:
        log.info("MP Navigator を起動します")
        app = Application(backend="win32").start(f'"{exe}"')
    return app


def find_scangear():
    wins = Desktop(backend="win32").windows(class_name=SCANGEAR_CLASS, visible_only=True)
    return wins[0] if wins else None


def find_oneclick_scan_button(app: Application):
    for win in Desktop(backend="win32").windows(process=app.process, visible_only=True):
        try:
            for c in win.children():
                if (c.control_id() == IDS["oneclick_scan_button"] and c.class_name() == "Button"
                        and c.is_visible() and c.is_enabled()):
                    return c
        except Exception:
            continue
    return None


def open_scangear(app: Application):
    sg = find_scangear()
    if sg:
        log.info("ScanGear はすでに開いています")
        return sg

    btn = find_oneclick_scan_button(app)
    if btn is None:
        # ワンクリック画面の「スキャン-1」を押して設定画面を開く
        def open_button():
            main = Desktop(backend="win32").window(class_name="MPNEX_MAINLAUNCHER_20", process=app.process)
            b = main.child_window(control_id=IDS["oneclick_open_button"])
            return b if b.exists(timeout=0) and b.is_visible() else None

        b = wait_until(open_button, TIMEOUT["start"], "MP Navigator の起動")
        time.sleep(1)
        log.info("ワンクリックの「スキャン-1」を押します")
        # 独自描画のボタンはメッセージでは反応しないので、実際にマウスでクリックする
        b.top_level_parent().set_focus()
        time.sleep(0.5)
        b.click_input()
        btn = wait_until(lambda: find_oneclick_scan_button(app), 30, "「スキャン-1」の画面を開く")
    # 画面が開いた直後や裏に回っているときは押しても反応しないので、前面に出して少し待つ
    btn.top_level_parent().set_focus()
    time.sleep(2)
    log.info("ワンクリックの「スキャン」を押します")
    btn.click()
    try:
        return wait_until(find_scangear, 15, "ScanGear を開く")
    except StepError:
        log.info("反応がないので、マウスで押し直します")
        btn.top_level_parent().set_focus()
        time.sleep(0.5)
        btn.click_input()
        return wait_until(find_scangear, TIMEOUT["scangear_open"], "ScanGear を開く")


# ---------------------------------------------------------------- ScanGear
def ctrl(sg, key):
    spec = Desktop(backend="win32").window(handle=sg.handle).child_window(control_id=IDS[key])
    return spec.wrapper_object()


def progress_shown(sg) -> bool:
    """プレビュー中・スキャン中は「スキャン中...」の小さな画面が出る。"""
    return any(
        w.handle != sg.handle and w.class_name() == "#32770" and w.window_text()
        for w in Desktop(backend="win32").windows(process=sg.process_id(), visible_only=True)
    )


def read_mb(sg) -> float:
    text = ctrl(sg, "data_size").window_text()
    m = re.search(r"([\d.]+)\s*([KMG]?B)", text.replace(",", ""))
    if not m:
        raise StepError(f"データサイズを読み取れませんでした（表示: '{text.strip()}'）。")
    value, unit = float(m.group(1)), m.group(2)
    return value * {"B": 1 / 1024 / 1024, "KB": 1 / 1024, "MB": 1, "GB": 1024}[unit]


def do_preview(sg) -> None:
    # 開いた直後は押しても無視されることがあるので、押せる状態になってから少し待つ
    wait_until(lambda: ctrl(sg, "preview").is_enabled(), 30, "ScanGear の準備")
    time.sleep(3)
    for attempt in range(3):
        log.info("プレビュー（%d 回目）", attempt + 1)
        ctrl(sg, "preview").click()
        try:
            wait_until(lambda: progress_shown(sg), 10, "プレビューの開始", interval=0.2)
            break
        except StepError:
            log.info("プレビューが始まらないので、もう一度押します")
    else:
        raise StepError("プレビューが始まりませんでした。")
    wait_until(lambda: not progress_shown(sg), TIMEOUT["preview"], "プレビュー")
    time.sleep(2)  # プレビュー画像が描かれるのを待つ


# ---------------------------------------------------------------- 写真の範囲
def find_photo_box(img):
    """プレビュー画像から写真の部分を探し、(左, 上, 右, 下) を返す。

    白い原稿台・台紙と、まわりの灰色の背景は除き、色がついているか濃い部分を写真とみなす。
    """
    from PIL import ImageChops, ImageFilter

    rgb = img.convert("RGB")
    hsv = rgb.convert("HSV")
    sat = hsv.getchannel("S")
    lum = rgb.convert("L")
    # 原稿台（明るい部分）の範囲。まわりの灰色の背景はここで除く
    bed = lum.point(lambda v: 255 if v >= 200 else 0).filter(ImageFilter.MinFilter(9)).getbbox()
    if not bed:
        raise StepError("プレビュー画像に原稿台が見つかりませんでした。")
    rgb, sat, lum = rgb.crop(bed), sat.crop(bed), lum.crop(bed)
    th_s, th_l = int(CONFIG["detect"]["saturation"]), int(CONFIG["detect"]["darkness"])
    mask = ImageChops.lighter(
        sat.point(lambda v: 255 if v >= th_s else 0),
        lum.point(lambda v: 255 if v <= th_l else 0),
    )
    # ごみや小さな点を消してから、残った部分を囲む
    mask = mask.filter(ImageFilter.MedianFilter(5)).filter(ImageFilter.MinFilter(5)).filter(ImageFilter.MaxFilter(5))
    box = mask.getbbox()
    if not box:
        raise StepError("プレビュー画像に写真が見つかりませんでした。")
    left, top, right, bottom = box
    if (right - left) < 20 or (bottom - top) < 20:
        raise StepError("見つかった写真の範囲が小さすぎます。")
    return (left + bed[0], top + bed[1], right + bed[0], bottom + bed[1])


def set_crop_to_photo(sg) -> None:
    from PIL import ImageDraw, ImageGrab
    from pywinauto import mouse

    sg.set_focus()
    time.sleep(0.5)
    area = ctrl(sg, "preview_area")
    r = area.rectangle()
    img = ImageGrab.grab(bbox=(r.left, r.top, r.right, r.bottom), all_screens=True)
    left, top, right, bottom = find_photo_box(img)
    log.info("写真の範囲（プレビュー上）: %s", (left, top, right, bottom))

    dbg = img.copy()
    ImageDraw.Draw(dbg).rectangle((left, top, right, bottom), outline="red", width=2)
    dbg.save(BASE / "logs" / "last_preview.png")

    # ScanGear が自動で付けた枠を消してから、範囲指定の道具で枠を描く
    for _ in range(5):
        delete = ctrl(sg, "delete_crop")
        if not delete.is_enabled():
            break
        delete.click()
        time.sleep(0.3)
    ctrl(sg, "rect_tool").click()
    time.sleep(0.3)
    start = (r.left + left, r.top + top)
    end = (r.left + right, r.top + bottom)
    mouse.press(coords=start)
    steps = 15
    for i in range(1, steps + 1):
        mouse.move(coords=(start[0] + (end[0] - start[0]) * i // steps,
                           start[1] + (end[1] - start[1]) * i // steps))
        time.sleep(0.02)
    mouse.release(coords=end)
    time.sleep(1)
    log.info("枠を付けました。データサイズ %.2f MB", read_mb(sg))


def adjust_data_size(sg) -> float:
    """％の▲▼を押して、データサイズを target_mb に一番近づける。"""
    target = float(CONFIG["target_mb"])
    spin = ctrl(sg, "scale_spin")
    rect = spin.rectangle()
    w, h = rect.width(), rect.height()
    up, down = (w // 2, h // 4), (w // 2, h * 3 // 4)

    def press(coords) -> float:
        spin.click(coords=coords)
        time.sleep(0.15)
        return read_mb(sg)

    current = read_mb(sg)
    log.info("データサイズ調整: 今 %.2f MB / 目標 %.2f MB / ％=%s",
             current, target, ctrl(sg, "scale_edit").window_text())
    if abs(current - target) < 0.005:
        return current

    going_up = current < target
    coords, back = (up, down) if going_up else (down, up)
    prev, unchanged = current, 0
    for _ in range(int(CONFIG["max_spin_clicks"])):
        now = press(coords)
        if abs(now - prev) < 1e-9:
            unchanged += 1
            if unchanged >= 5:  # ％がもう変えられない（上限・下限）
                log.warning("％の上限か下限に達しました")
                return now
            continue
        unchanged = 0
        passed = now >= target if going_up else now <= target
        if passed:
            # 目標をまたいだら、手前の値と比べて近い方にする
            if abs(prev - target) < abs(now - target):
                now = press(back)
            log.info("調整後: %.2f MB / ％=%s", now, ctrl(sg, "scale_edit").window_text())
            return now
        prev = now
    raise StepError("データサイズの調整で、▲▼を押す回数の上限に達しました。")


def do_scan(sg) -> None:
    log.info("スキャン")
    ctrl(sg, "scan").click()
    # スキャンが終わると ScanGear が閉じ、MP Navigator に画像が渡される
    wait_until(lambda: find_scangear() is None, TIMEOUT["scan"], "スキャン", interval=1)


# ---------------------------------------------------------------- 後片付け
def close_mp_navigator(app: Application) -> None:
    log.info("MP Navigator を閉じます")
    for win in Desktop(backend="win32").windows(process=app.process, visible_only=True):
        try:
            win.close()
        except Exception:
            pass
    try:
        app.wait_for_process_exit(timeout=10)
    except Exception:
        log.info("閉じなかったので終了させます")
        app.kill()


def main() -> None:
    log.info("===== 開始")
    before = list_images()
    app = start_mp_navigator()
    sg = open_scangear(app)
    do_preview(sg)
    set_crop_to_photo(sg)
    mb = adjust_data_size(sg)
    do_scan(sg)
    files = wait_new_files(before)
    log.info("保存: %s", ", ".join(map(str, files)))
    if CONFIG.get("close_mp_navigator", True):
        close_mp_navigator(app)
    names = "\n".join(str(p) for p in files)
    popup(f"保存しました（データサイズ 約 {mb:.2f} MB）\n\n{names}")


if __name__ == "__main__":
    try:
        main()
    except StepError as e:
        log.error("%s", e)
        popup(f"スキャンを中止しました。\n\n{e}", error=True)
        sys.exit(1)
    except ElementNotFoundError as e:
        log.error("画面の部品が見つかりません: %s", e)
        popup("スキャンを中止しました。\n\nMP Navigator / ScanGear の画面の部品が見つかりませんでした。"
              "\n詳しくは logs\\autoscan.log を見てください。", error=True)
        sys.exit(1)
    except Exception:
        log.error("予期しないエラー\n%s", traceback.format_exc())
        popup("スキャンを中止しました。\n\n予期しないエラーが起きました。"
              "\n詳しくは logs\\autoscan.log を見てください。", error=True)
        sys.exit(1)
