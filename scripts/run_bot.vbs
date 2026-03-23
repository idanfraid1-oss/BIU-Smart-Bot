Set WshShell = CreateObject("WScript.Shell")
WshShell.CurrentDirectory = "C:\Users\rayan\OneDrive\Desktop\Gmail_Bot\src"
WshShell.Run "pythonw.exe ""C:\Users\rayan\OneDrive\Desktop\Gmail_Bot\src\main.py""", 0, False
