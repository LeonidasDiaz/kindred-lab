# Rutina después de cada partida: importar, anotar las partidas nuevas, ver el resumen, tus muertes y tus defensivos.
# Uso (desde cualquier carpeta):  .\rutina.ps1
Set-Location $PSScriptRoot
$env:PYTHONPATH = "src"
$registro = "registro/partidas.csv"

function Ids-Registro {
    if (-not (Test-Path $registro)) { return @() }
    return @(Import-Csv $registro -Encoding UTF8 | Where-Object { $_.match_id } | ForEach-Object { $_.match_id })
}

# 1. Importar
$antes = Ids-Registro
python -m kindred_lab partidas importar
if ($LASTEXITCODE -ne 0) {
    Write-Host "La importación falló (¿caducó la clave de Riot?). No se anota nada para no tocar la partida anterior."
    exit 1
}

# 2 y 3. Anotar cada partida que acaba de entrar, por su match_id (no 'ultima'), de la que empezó antes a la que
#        empezó después según la hora de inicio de su caché: los match_id de Riot no siempre van en orden.
$filas = @(Import-Csv $registro -Encoding UTF8 | Where-Object { $_.match_id -and $_.match_id -notin $antes })
if (-not $filas) {
    Write-Host "`nNo hay partidas nuevas: no se anota nada."
} else {
    $orden = @(python -c "import sys; from kindred_lab import partidas as p; [print(m) for m in sorted(sys.argv[1:], key=lambda m: p.hora_inicio(m) or 0)]" @($filas | ForEach-Object { $_.match_id }))
    if ($LASTEXITCODE -ne 0 -or $orden.Count -ne $filas.Count) { $orden = @($filas | ForEach-Object { $_.match_id }) }
    if ($filas.Count -gt 1) { Write-Host "`nEntraron $($filas.Count) partidas nuevas; se anotan una por una, de la primera que jugaste a la última." }
    $i = 0
    foreach ($id in $orden) {
        $i++
        $p = $filas | Where-Object { $_.match_id -eq $id } | Select-Object -First 1
        Write-Host ("`nPartida {0} de {1}: {2} ({3}, {4}, {5}) contra {6}" -f $i, $filas.Count, $p.match_id, $p.fecha,
                    $p.resultado, $p.kda, ($p.enemigos -replace "\|", ", "))
        do {
            $alcance = (Read-Host "En la selección, ¿decidiste que alguien te alcanzaba sin fallar en los primeros 5 minutos? (si/no)").Trim().ToLower() -replace "í", "i"
        } until ($alcance -in @("si", "no"))
        $nota = (Read-Host "Lección de la partida (una sola, Enter para omitir)").Trim()
        # --nota=... para que una nota que empieza con guion no se lea como opción; PowerShell 5.1 pierde las
        # comillas dobles al pasar argumentos, así que se cambian por simples.
        if ($nota) {
            python -m kindred_lab partidas anotar $id --alcance $alcance "--nota=$($nota -replace '"', "'")"
        } else {
            python -m kindred_lab partidas anotar $id --alcance $alcance
        }
        if ($LASTEXITCODE -ne 0) {
            Write-Host "`nNo se pudo anotar $id (arriba está el error). No se hace commit; anótala a mano:"
            Write-Host "python -m kindred_lab partidas anotar $id --alcance $alcance --nota=`"...`""
            exit 1
        }
    }
}

# 4. Resumen
Write-Host ""
python -m kindred_lab partidas resumen

# 5. Tus muertes de la última partida, una por una
Write-Host ""
python -m kindred_lab jungla --ultima

# 6. Auditoría de tus defensivos en esa partida
Write-Host ""
python -m kindred_lab objetos defensivo --ultima

# 7. Commit del registro (solo ese archivo). Si git falla, se avisa y ya.
try {
    $cambios = git status --porcelain -- $registro
    if ($LASTEXITCODE -ne 0) { throw "git status falló" }
    if ($cambios) {
        $enCommit = @(git show "HEAD:$registro" | ConvertFrom-Csv | ForEach-Object { $_.match_id })
        if ($LASTEXITCODE -ne 0) { throw "git show falló" }
        $partidas = Import-Csv $registro -Encoding UTF8 |
            Where-Object { $_.match_id -and $_.match_id -notin $enCommit } |
            Sort-Object { [long]($_.match_id -replace "\D", "") } -Descending
        if ($partidas) {
            $mensaje = ($partidas | ForEach-Object { "Partida $($_.match_id): $($_.resultado)" }) -join "; "
        } else {
            $mensaje = "Registro: anotaciones"
        }
        git commit --quiet -m $mensaje -- $registro
        if ($LASTEXITCODE -ne 0) { throw "git commit falló" }
        Write-Host "`nCommit: $mensaje"
    }
} catch {
    Write-Host "`nAviso: no se pudo hacer el commit del registro ($_). Hazlo a mano con git."
}

exit 0
