@echo off
rem Builds "PWND Launcher.exe" in the main folder, with the C# compiler that is part of Windows.
"%WINDIR%\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /nologo /codepage:65001 /target:winexe /optimize+ /win32icon:"%~dp0launcher.ico" /out:"%~dp0..\PWND Launcher.exe" /r:System.Windows.Forms.dll /r:System.Drawing.dll /r:System.Web.Extensions.dll "%~dp0PWNDLauncher.cs" "%~dp0TrophyRoom.cs"
