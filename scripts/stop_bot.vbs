Dim objWMIService, colProcessList, objProcess
Dim botFound
botFound = False

Set objWMIService = GetObject("winmgmts:\\.\root\cimv2")
Set colProcessList = objWMIService.ExecQuery("Select * from Win32_Process Where Name = 'pythonw.exe' Or Name = 'python.exe'")

For Each objProcess in colProcessList
    If Not IsNull(objProcess.CommandLine) Then
        ' Check if the command line contains the path to the bot's main script
        If InStr(LCase(objProcess.CommandLine), "gmail_bot\src\main.py") > 0 Then
            objProcess.Terminate()
            botFound = True
        End If
    End If
Next

If botFound Then
    MsgBox "Gmail Bot stopped successfully.", 64, "Bot Status"
Else
    MsgBox "Gmail Bot is not running.", 48, "Bot Status"
End If
