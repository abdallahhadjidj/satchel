# Puts Satchel for Windows together, and makes its installer. Run on 64-bit Windows, from anywhere:
#   powershell -ExecutionPolicy Bypass -File packaging\windows\build.ps1 [-AppOnly]
# -AppOnly stops before the installer, which needs Inno Setup 6. The results are in dist\windows and dist\satchel-setup.exe.
param([switch]$AppOnly)
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"        # it makes downloads many times slower

$here = (Resolve-Path "$PSScriptRoot\..\..").Path
$work = "$here\dist\windows-downloads"          # kept, so that the next build is quick
$app = "$here\dist\windows"
$version = [regex]::Match((Get-Content -Raw "$here\pyproject.toml"), '(?m)^version = "(.+)"').Groups[1].Value

# Every download has to be exactly this file.
$python = @{ name = "python.zip"; url = "https://www.python.org/ftp/python/3.14.7/python-3.14.7-embed-amd64.zip"
    hash = "d297e5ff019966817ad8502465176139f2d3d840fa4ed84b13bed399a6ab1f15" }
$webview = @{ name = "webview2.zip"; url = "https://api.nuget.org/v3-flatcontainer/microsoft.web.webview2/1.0.4443.33/microsoft.web.webview2.1.0.4443.33.nupkg"
    hash = "a570cb0767db31c525040c4f889aa32cedbd71ff92d5fc2e0e98b85f9530d44b" }
$pip = @{ name = "pip.zip"; url = "https://files.pythonhosted.org/packages/81/58/267b69da183283de67d6f1567dca30b7725f556a5a96451a096e426097e4/pip-26.3.1-py3-none-any.whl"
    hash = "5a08f47025d7d2502ca1434017098ba9ad26ab253cbfde8065aa4accc0d22afb" }

function Get-Checked($file) {
    $path = "$work\$($file.name)"
    if (-not (Test-Path $path) -or (Get-FileHash $path).Hash -ne $file.hash) {
        Invoke-WebRequest -UseBasicParsing $file.url -OutFile $path
        $got = (Get-FileHash $path).Hash
        if ($got -ne $file.hash) { Remove-Item $path; throw "$($file.url) is not the expected file, but $got" }
    }
    $folder = "$work\$([IO.Path]::GetFileNameWithoutExtension($file.name))"
    if (Test-Path $folder) { Remove-Item -Recurse -Force $folder }
    Expand-Archive $path $folder
    $folder
}

New-Item -Force -ItemType Directory $work | Out-Null
if (Test-Path $app) { Remove-Item -Recurse -Force $app }
New-Item -ItemType Directory $app, "$app\desktop\icons", "$app\src", "$app\webview2" | Out-Null

# Python, as its makers signed it. Its ._pth file keeps any other Python on the computer out.
Copy-Item -Recurse (Get-Checked $python) "$app\python"

# The exact versions in both lists, as finished packages only.
$pipFolder = Get-Checked $pip
$run = "import sys, runpy; sys.path.insert(0, sys.argv.pop(1)); runpy.run_module('pip', run_name='__main__')"
& "$app\python\python.exe" -c $run $pipFolder install --quiet --disable-pip-version-check --no-deps --no-compile `
    --only-binary :all: --target "$app\vendor" -r "$here\requirements.txt" -r "$here\requirements-windows.txt"
if ($LASTEXITCODE) { throw "pip failed" }
Remove-Item -Recurse -Force "$app\vendor\bin", "$app\vendor\share" -ErrorAction SilentlyContinue

$library = Get-Checked $webview
Copy-Item "$library\lib\net462\Microsoft.Web.WebView2.Core.dll", "$library\lib\net462\Microsoft.Web.WebView2.WinForms.dll",
    "$library\runtimes\win-x64\native\WebView2Loader.dll", "$library\LICENSE.txt", "$library\NOTICE.txt" "$app\webview2"

Copy-Item -Recurse "$here\src\satchel" "$app\src"
Copy-Item "$here\desktop\satchel_windows.py", "$here\desktop\requests_from_page.py", "$here\desktop\saver.py",
    "$here\desktop\bridge.js", "$here\desktop\windows.js", "$here\desktop\titlebar.html" "$app\desktop"
Copy-Item -Recurse "$here\desktop\fonts" "$app\desktop"
Copy-Item "$here\desktop\icons\satchel.ico" "$app\desktop\icons"
Copy-Item "$here\LICENSE" "$app\LICENSE.txt"
[IO.File]::WriteAllText("$app\version.txt", $version)

# Compiled now: a quicker first start, and no files appear in the program's folder later, which would be left behind.
Get-ChildItem -Recurse -Directory -Filter __pycache__ $app | Remove-Item -Recurse -Force
& "$app\python\python.exe" -m compileall -q -j 0 --invalidation-mode unchecked-hash "$app\src" "$app\desktop" "$app\vendor"
if ($LASTEXITCODE) { throw "some code doesn't compile" }
& icacls $app /reset /T /C /Q | Out-Null         # pip leaves its files to whoever ran it, and an administrator's only to them
$size = (Get-ChildItem -Recurse -File $app | Measure-Object Length -Sum).Sum / 1MB
"Satchel $version is in $app ({0:n0} MB)" -f $size
if ($AppOnly) { return }

# Microsoft's small program that installs WebView2, for a Windows without it. It has no fixed version, so its signature is checked.
$setup = "$work\MicrosoftEdgeWebview2Setup.exe"
Invoke-WebRequest -UseBasicParsing "https://go.microsoft.com/fwlink/p/?LinkId=2124703" -OutFile $setup
$signature = Get-AuthenticodeSignature $setup
if ($signature.Status -ne "Valid" -or $signature.SignerCertificate.Subject -notmatch "O=Microsoft Corporation,") { throw "WebView2's installer isn't signed by Microsoft" }

$inno = @("${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe", "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $inno) { throw "Inno Setup 6 is missing: https://jrsoftware.org/isdl.php" }
& $inno /Qp "/DVersion=$version" "$PSScriptRoot\satchel.iss"
if ($LASTEXITCODE) { throw "the installer couldn't be made" }
