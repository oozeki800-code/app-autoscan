# デスクトップに「自動スキャン」のショートカットを作る
$here    = Split-Path -Parent $MyInvocation.MyCommand.Path
$python  = (Get-Command python -ErrorAction Stop).Source
$pythonw = Join-Path (Split-Path -Parent $python) "pythonw.exe"   # 黒い画面を出さない Python
if (-not (Test-Path $pythonw)) { throw "pythonw.exe が見つかりません: $pythonw" }

$desktop = [Environment]::GetFolderPath("Desktop")
$lnkPath = Join-Path $desktop "自動スキャン.lnk"

$shell = New-Object -ComObject WScript.Shell
$lnk = $shell.CreateShortcut($lnkPath)
$lnk.TargetPath       = $pythonw
$lnk.Arguments        = "`"$here\autoscan.pyw`""
$lnk.WorkingDirectory = $here
$lnk.IconLocation     = "C:\Program Files (x86)\Canon\MP Navigator EX 2.0\mpnex20.exe,0"
$lnk.Description      = "MP Navigator EX で自動スキャンして保存します"
$lnk.Save()

Write-Host "作成しました: $lnkPath"
