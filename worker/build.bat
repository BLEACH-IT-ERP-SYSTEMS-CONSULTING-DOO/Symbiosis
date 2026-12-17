@echo off
setlocal EnableExtensions
cd /d "%~dp0"
echo ==================================================================
echo  Build the 3 SAP -> ARAS migration EXEs  (.NET Framework 4.8, x64)
echo  Uses MSBuild (Roslyn) - required because the code uses C# 6/8
echo  (string interpolation, switch expressions, using-declarations).
echo ==================================================================

if not exist "lib\aras\IOM.dll" ( echo [ERROR] lib\aras\IOM.dll missing - copy IOM.dll + Aras.Ark.Common.dll from Aras Server\bin. See lib\aras\PUT_ARAS_DLLS_HERE.txt & exit /b 3 )
if not exist "lib\aras\Aras.Ark.Common.dll" ( echo [ERROR] lib\aras\Aras.Ark.Common.dll missing. See lib\aras\PUT_ARAS_DLLS_HERE.txt & exit /b 3 )

REM --- locate MSBuild: Visual Studio (vswhere) first, then dotnet msbuild ---
set "MSB="
set "VSWHERE=%ProgramFiles(x86)%\Microsoft Visual Studio\Installer\vswhere.exe"
if exist "%VSWHERE%" for /f "usebackq tokens=*" %%i in (`"%VSWHERE%" -latest -requires Microsoft.Component.MSBuild -find MSBuild\**\Bin\MSBuild.exe`) do set "MSB=%%i"
if not defined MSB ( where dotnet >nul 2>&1 && set "MSB=dotnet msbuild" )
if not defined MSB ( echo [ERROR] MSBuild not found. Install Visual Studio / Build Tools, or the .NET SDK. & exit /b 2 )
echo Using MSBuild: %MSB%

for %%P in (Workplace Storage RawMaterials) do (
  echo.
  echo === Building %%P ===
  %MSB% "%%P\%%P.csproj" /p:Configuration=Release /p:Platform=x64 /t:Rebuild /v:m /nologo
  if errorlevel 1 ( echo [ERROR] %%P build failed. & exit /b 1 )
)

echo.
echo  DONE. Built EXEs:
echo    Workplace\bin\SAPWorkplaceMigration.exe
echo    Storage\bin\SAPStorageMigration.exe
echo    RawMaterials\bin\SAPRawMaterialsMigration.exe
echo  Edit each  bin\*.exe.config  with your ARAS url/db/user/password,
echo  then schedule/trigger them from the platform.
endlocal
