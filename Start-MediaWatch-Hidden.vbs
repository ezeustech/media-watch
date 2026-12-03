Option Explicit
Dim shell, files, powershell, scriptPath, command, result
Set shell = CreateObject("WScript.Shell")
Set files = CreateObject("Scripting.FileSystemObject")
powershell = shell.ExpandEnvironmentStrings("%SystemRoot%") & "\System32\WindowsPowerShell\v1.0\powershell.exe"
scriptPath = files.BuildPath(files.GetParentFolderName(WScript.ScriptFullName), "Start-MediaWatch.ps1")
' Hide the process at creation, before PowerShell can process -WindowStyle.
command = """" & powershell & """ -NoProfile -NonInteractive -WindowStyle Hidden -ExecutionPolicy Bypass -File """ & scriptPath & """"
result = shell.Run(command, 0, True)
WScript.Quit result
