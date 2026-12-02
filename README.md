# app-autoscan

デスクトップの「自動スキャン」をダブルクリックするだけで、CanoScan 5600F でスキャンして画像を保存します。
スキャンには MP Navigator EX 2.0 と ScanGear（スキャナドライバ）を使い、いつもの手作業と同じ順にボタンを自動で押します。

## 自動で行うこと
1. MP Navigator EX を起動する
2. ワンクリック画面の「スキャン-1」→「スキャン」を押して ScanGear を開く
3. 「プレビュー」を押す
4. プレビュー画像から写真の部分（色がついているか濃い部分）を見つけ、その範囲に枠を描く
   （白い台紙や原稿台は除く。見つけた範囲は `logs\last_preview.png` で確認できる）
5. 出力サイズの％の▲▼を押して、データサイズを目標の MB に近づける
6. 「スキャン」を押す → MP Navigator が保存先に自動で保存する
7. 保存されたことを確かめ、MP Navigator を閉じて、完了をポップアップで知らせる

保存先は MP Navigator の設定どおりです（`D:\スキャンデータ\Mpnavigator\<日付>\IMG_xxxx.jpg`）。

## 準備（最初に1回だけ）
```powershell
python -m pip install -r requirements.txt
powershell -ExecutionPolicy Bypass -File install-shortcut.ps1
```
MP Navigator のワンクリック「スキャン」の設定で、次の2つをオンにしておきます。
- スキャナドライバを使う
- 画像読み込み後、自動でパソコンに保存する

## 設定の変え方（config.json）
| 項目 | 意味 |
|---|---|
| `target_mb` | 目標のデータサイズ（MB）。▲▼を押して、これに一番近い値にする |
| `save_dir` | 保存されたか確かめるフォルダ（MP Navigator の保存先と同じにする） |
| `timeouts_sec` | 各手順の待ち時間の上限（秒） |
| `close_mp_navigator` | 終わったら MP Navigator を閉じるか（true / false） |
| `detect.saturation` | 写真とみなす色の濃さ（0〜255）。白黒写真で範囲が小さすぎるときは下げる |
| `detect.darkness` | 写真とみなす暗さ（0〜255）。数字を上げると薄い部分も写真に含める |
| `ids` | 画面のボタンの番号（ふつうは変えない） |

## 使うときの注意
- 動いている間（約2分）は、マウスとキーボードに触らないでください（枠を描くときにマウスを使います）。
- 写真が傾いていると、角に台紙が少し入ります。

## うまく動かないとき
- 止まった手順がポップアップに出ます。詳しい記録は `logs\autoscan.log` にあります。
- 画面のボタンを調べ直すときは `python inspect_ui.py` を実行します（結果は `logs\` に保存されます）。
