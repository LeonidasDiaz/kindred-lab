# Reglas rápidas de Kindred

Resumen de las reglas activas al 01/12/2026: qué hacer — estado (partidas) — fuente.
Si algo no coincide con `reglas/*.json` o [hallazgos.md](hallazgos.md), mandan esos archivos.
Estados: **Decisión**, se aplica siempre (tu criterio, adoptado aunque no haya datos) · **En prueba**, se aplica en su caso y se anota el resultado · **Hipótesis**, se puede seguir diciendo que es hipótesis ("de origen": la partida de la que nació) · **Asociación**, es un dato, no una instrucción · **Dudosa**, no se recomienda salvo en su caso exacto · **Descartada**, no se usa · **Sin diferencia**, se midió y no hay diferencia: si se sigue, se dice que los datos no la respaldan · **Sin conteo**, nunca se midió.

## Selección
- ¿Alguien te alcanza sin fallar en los primeros 5 min (habilidad que no se esquiva)? Sí → Valor; no → daño — Decisión (sin datos) — `runas: preguntas.alcance_temprano`
- El equipo enemigo decide runas y primer defensivo; los siguientes, quién te pega en el marcador — Decisión (sin datos) — `objetos: reglas_generales[1]`
- Enemigo con daño verdadero conocido desde la selección (p. ej. Sett): suma vida — Hipótesis (1: a favor, la partida de origen) — hallazgos §3

## Runas
Todas las secundarias de abajo son de filas distintas (comprobado con Data Dragon 16.23.1).
- Fijas: Precisión + Triunfo + Leyenda: Celeridad — Decisión (sin datos) — `runas: fijas`
- Te alcanzan: Valor, Coraza Ósea (AD) o Acondicionamiento (AP) [fila 2] + Inquebrantable [fila 3] — Decisión (sin datos) — `runas: preguntas.alcance_temprano.si`, `tipo_de_dano`
- Acondicionamiento no actúa hasta el minuto 12: si el peligro temprano es AD (p. ej. Lee Sin), Coraza Ósea — Decisión (sin datos) — `runas: notas[3]`
- No te alcanzan, durante la prueba (también contra poke; anota en la lección si había mucho poke): Brujería, Concentración Absoluta [fila 2] + Caminata Sobre Agua [fila 3] — En prueba (1 de 8 a 10) — `runas: preguntas.alcance_temprano.no.nota`
- No te alcanzan, después de la prueba (y contra mucho poke): Dominación, Impacto Súbito [fila 1] + Cazador de Tesoros [fila 3] — Decisión (sin datos) — `runas: preguntas.alcance_temprano.no`
- Fila 3 de Precisión según la secundaria: La Última Batalla con Valor, Corte con daño — Sin conteo — `runas: notas[0]`, `[1]`
- Estrategia Ofensiva por defecto; Cadencia Letal solo en peleas largas contra tanques — Decisión (sin datos) — `runas: preguntas.duracion_peleas`
- Valor contra daño verdadero (Maestro Yi, Vayne, Fiora, Camille): Coraza Ósea o Acondicionamiento [fila 2] + Crecimiento Excesivo [fila 3] — Hipótesis (2: neutral, 1 victoria y 1 derrota) — `runas: excepciones[1]`
- Valor contra asesinos con poco control: Crecimiento Excesivo [fila 3] en lugar de Inquebrantable — Sin conteo — hallazgos §2
- Equipo casi todo tanques sin burst: Corte aun con Valor — Sin conteo — `runas: excepciones[0]`
- Fragmento con Valor: vida plana (65) — Sin conteo — hallazgos §2
- Fragmento con Dominación: vida escalable (10 a 180) — Sin conteo — hallazgos §2
- Fragmento contra mucho control que no sea levantamiento ni supresión: tenacidad 15% — Sin conteo — hallazgos §2
- Tras la prueba: Golpe Bajo [fila 1] + Cazador de Tesoros [fila 3] si tu equipo tiene mucho control; Impacto Súbito [fila 1] + Cazador Definitivo [fila 3] — Sin conteo — hallazgos §8

## Objetos
- Fijos Filo del Infinito y Dominik; Recordatorio Mortal contra curación (Briar, Mundo, Maestro Yi, Sylas, Zac, Kayn Rhaast) — Decisión (sin datos) — `objetos: base_de_dano`
- Filo del Infinito: si vas adelante, en 3º o 4º; si vas parejo o atrás, defensivo en 3º — Decisión (sin datos) — hallazgos §3
- Contra AP, Al Filo de la Cordura en 3º (daño y defensa a la vez) — Sin conteo en su caso después del arreglo del 16.22 — hallazgos §3
- Objetos sin daño solo si ningún objeto con daño da ese efecto: Randuin (críticos y ralentización) y Rukerno (mago fedeado) — Decisión (sin datos) — hallazgos §3
- Críticos → Randuin — Sin conteo — `objetos: reglas_generales[0]`
- Luchadores que se pegan → Randuin; 2ª opción, Danza — Hipótesis (1: a favor de la activa, contra Briar) — `objetos: reglas_generales[0]`
- Equipo casi todo AD → Danza de la Muerte — Hipótesis (1: a favor por impresión, en una derrota) — `objetos: situaciones` (Danza)
- Asesinos AD de letalidad → Filo de la Noche, Hipótesis (1: a favor, la misma partida que Fauces); Sterak si te matan de un combo, Sin conteo — `objetos: reglas_generales[0]`
- Mago AP fedeado que te mata de un combo → Rukerno — Sin conteo — `objetos: situaciones` (Rukerno)
- Daño mágico repartido → Fauces — Hipótesis (1: a favor, la misma partida que Filo de la Noche) — `objetos: situaciones` (Fauces)
- Te controlan y te bajan poco a poco → Al Filo de la Cordura — Sin conteo en su caso después del arreglo del 16.22 (la única partida posterior, 25/11, fue contra un equipo AD; las 3 de antes no miden el objeto arreglado) — `objetos: situaciones` (Cordura)
- Daño mezclado o mucho control → Sterak — Hipótesis (1: a favor, en una derrota; origen sin comprobar) — `objetos: situaciones` (Sterak)
- Con Sterak: Rukerno o Cordura, no Fauces (los dos son Salvavidas) — Decisión (sin datos) — hallazgos §3
- Supresión o ceguera (Malzahar, Warwick, Skarner, Urgot, Teemo) → Cimitarra Mercurial — Decisión (2 a favor) — `objetos: situaciones` (Cimitarra)
- 2+ asesinos AD con poco control → Placa Hexperimental — Hipótesis (1: neutral) — `objetos: situaciones` (Placa)
- Peleas en grupo con reaparición útil → Ángel Guardián; no si te atrapan solo — Sin conteo — `objetos: situaciones` (Ángel)
- Varios enemigos con daño distinto → vida — Hipótesis (2: a favor, las partidas de origen) — `objetos: reglas_generales[7]`
- Botas, solo con Valor: Punteras contra golpes físicos con poco control; Mercurio contra mágico o control; Berserker si nadie te alcanza — Hipótesis (1: a favor, la partida de origen) — `objetos: reglas_generales[6]`
- 2ª muerte contra el mismo enemigo → componente contra él en la siguiente vuelta; Matakrakens, componente, Rey Arruinado y terminarlo — Sin conteo — `objetos: reglas_generales[3]`, `[4]`
- El componente, contra el tipo de daño que te mata; contra daño verdadero solo sirve la vida (Cristal de Rubí, Cinturón de Gigante) — Hipótesis (1: a favor, la partida de origen) — hallazgos §3
- Un mismo enemigo te mata 2-3 veces → siguiente objeto contra él y te colocas lejos — Decisión (sin datos) — `objetos: reglas_generales[2]`
- En cada vuelta a base, pregunta quién te mata — Decisión (sin datos) — `objetos: reglas_generales[5]`

## Hechizos
- Destello contra asesinos (Zed, Talon, Fizz, Katarina, Naafiri) — Hipótesis (1: a favor, la partida de origen) — hallazgos §3
- Fantasma contra peleadores cuerpo a cuerpo que te persiguen — En prueba (3 de 5) — hallazgos §3

## Juego
- Plan de los primeros 5 min: carril elegido para los ~3:15, primera vuelta cerca de él, peleas del minuto 2 al 4 cerca de tu camino, cangrejo solo con ayuda, invadir después del 5 — Decisión (sin datos) — hallazgos §4
- Elige antes del minuto 3 a qué carril vas a ayudar; si no te sigue dos veces, cambia — Decisión (sin datos) — hallazgos §7
- Después de cada campamento, minimapa: ¿dónde está su jungla? — Decisión (sin datos) — hallazgos §4
- Marcador de bajas: 2 o más antes del minuto 5 = partida de peleas; farmea hacia ellas — Decisión (sin datos) — hallazgos §4
- Emboscadas: ping antes de llegar; si un carril falla dos veces, cambia de carril — Decisión (sin datos) — hallazgos §4
- Si ganas el duelo de jungla, la ventaja va a objetivos (dragón, heraldo, torre), no a más farmeo — Decisión (sin datos) — hallazgos §4
- Invasión a nivel 1 (mid + jungla): no pelees el 2 contra 1; empieza por el otro lado o toma su jungla — Decisión (sin datos) — hallazgos §4
- Mismo lado de inicio: eres la contraemboscada; cangrejo solo con ventaja — Decisión (sin datos) — hallazgos §4
- Compañero que sabotea: silencia, juega con los carriles que siguen jugando, reporta y `--excluir` — Decisión (sin datos) — hallazgos §4
- Jungla rival que escala → róbale; de presión temprana → contraemboscala — Hipótesis (1: a favor, la partida de origen, cada una) — hallazgos §4
- Partidas de Dominación (nadie te alcanza): farmear tranquilo y escalar — Sin diferencia (57 partidas: 11 de 15 contra 24 de 42; casi todas de marzo) — hallazgos §4
- Una baja sin objetivo es media baja: después de cada baja, toma algo (placas, cangrejo, dragón, su jungla) — Decisión (sin datos) — hallazgos §7
- Si avisaste y el carril no escuchó, no vayas a morir con él: cambia la baja por un objetivo — Decisión (sin datos) — hallazgos §7
- Si mueres en los 90 s antes de un dragón o Barón, el enemigo se lo lleva el 68% de las veces (46% si sigues vivo); es un dato, no se sabe si es causa — Asociación (513 objetivos en 95 partidas) — hallazgos §5
- No mueras en los 90 s antes de un dragón o Barón: nada de arbustos sin visión, farmear solo del otro lado ni perseguir — Decisión (sin datos) — hallazgos §5, §7
- Con el 1er dragón del enemigo ganas el 50% (60 de 95 partidas) — Asociación (95 partidas) — hallazgos §5
- No arriesgues una pelea por el 1er dragón — Decisión (sin datos) — hallazgos §5, §7
- Avisa los objetivos con 1 min, pon 1-2 centinelas y llega primero; plan de Barón; tu R para peleas por objetivos — Decisión (sin datos) — hallazgos §5, §7
- Si vas atrás al minuto 10, no farmees solo en tu jungla — En prueba (0 de 10, desde la primera partida después del 01/12; antes, Sin diferencia (42 derrotas: 0.56 contra 0.60)) — hallazgos §5, §6, §8
- Del minuto 10 al 20, con el equipo — Sin diferencia (91 partidas: 49% contra 47% de participación) — hallazgos §7
