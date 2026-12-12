Add-Type -AssemblyName System.Windows.Forms
$dialog = New-Object System.Windows.Forms.OpenFileDialog
$dialog.Title = 'Choose gameplay video(s) to clip'
$dialog.Filter = 'Video files|*.mp4;*.mkv;*.mov;*.avi;*.webm;*.m4v|All files|*.*'
$dialog.Multiselect = $true
$dialog.CheckFileExists = $true
$dialog.RestoreDirectory = $true
if ($dialog.ShowDialog() -ne [System.Windows.Forms.DialogResult]::OK) {
    Write-Host 'No videos selected.'
    exit 0
}
Write-Host ("Processing {0} selected video(s) with the offline default game preset..." -f $dialog.FileNames.Count)
& python (Join-Path $PSScriptRoot 'clip.py') --game auto @($dialog.FileNames)
exit $LASTEXITCODE
