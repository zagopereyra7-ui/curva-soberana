# Semanal de Renta Fija: corre los viernes en esta PC (tarea de Windows "Semanal renta fija").
# 1) baja lo último del repo  2) arma los datos de la semana  3) Claude (suscripción) redacta el informe
# 4) se verifica cada número (si falla, Claude corrige una vez)  5) página + PDF  6) se sube a GitHub.
param([switch]$SinSubir)
$dir = "C:\Users\zpereyra\Proyectos\curva-soberana"
Set-Location $dir
New-Item -ItemType Directory -Force "datos\semanal\logs" | Out-Null
$log = "datos\semanal\logs\" + (Get-Date -Format "yyyy-MM-dd_HHmm") + ".log"
$env:PYTHONIOENCODING = "utf-8"
$OutputEncoding = New-Object Text.UTF8Encoding $false
Remove-Item Env:ANTHROPIC_API_KEY -ErrorAction SilentlyContinue   # usa la suscripción, no la API
$claude = "$env:APPDATA\npm\node_modules\@anthropic-ai\claude-code\bin\claude.exe"
function Anotar($t) { "$(Get-Date -Format HH:mm:ss) $t" | Out-File $log -Append -Encoding utf8 }

Anotar "Inicio"
git pull -q --ff-only --autostash 2>&1 | Out-File $log -Append -Encoding utf8
python semanal_test.py 2>&1 | Out-File $log -Append -Encoding utf8
if ($LASTEXITCODE -ne 0) { Anotar "NO publicado: fallan las pruebas del control"; exit 1 }
python semanal.py hechos 2>&1 | Out-File $log -Append -Encoding utf8
if ($LASTEXITCODE -ne 0) { Anotar "NO publicado: falló un control de datos"; exit 1 }
$hechos = (Get-ChildItem "datos\semanal\hechos_*.json" | Sort-Object Name | Select-Object -Last 1)
$fecha = $hechos.BaseName.Replace("hechos_", "")
$informe = "datos\semanal\informe_$fecha.md"
$fichas = Join-Path $dir "datos\semanal\fichas_$fecha.txt"
$prompt = (Get-Content "semanal_prompt.txt" -Raw -Encoding UTF8).Replace("{HECHOS}", $fichas).Replace("{INFORME}", (Join-Path $dir $informe))

for ($i = 1; $i -le 2; $i++) {
    Anotar "Redacción, intento $i"
    $prompt | & $claude -p --settings "semanal_permisos.json" 2>&1 | Out-File $log -Append -Encoding utf8
    python semanal.py verificar $fecha 2>&1 | Out-File $log -Append -Encoding utf8
    if ($LASTEXITCODE -eq 0) { break }
    $fallas = Get-Content "datos\semanal\verificacion_$fecha.json" -Raw -Encoding UTF8
    $prompt = "El informe $((Join-Path $dir $informe)) no pasó la verificación. La lista de datos es $fichas. " +
              "Corregí SOLO las oraciones con fallas: todo número va como referencia {…} de la lista y la oración tiene que nombrar el dato (ver el detalle de cada falla). " +
              "No toques nada más. Fallas:`n$fallas"
}
python semanal.py pagina $fecha 2>&1 | Out-File $log -Append -Encoding utf8
if ($LASTEXITCODE -ne 0) { Anotar "NO publicado (verificación)"; exit 1 }
if (-not $SinSubir) {
    git add datos/semanal docs/semanal.html docs/semanal 2>&1 | Out-File $log -Append -Encoding utf8
    git commit -q -m "Semanal de renta fija al $fecha" 2>&1 | Out-File $log -Append -Encoding utf8
    git push -q 2>&1 | Out-File $log -Append -Encoding utf8
}
Anotar "Fin"
