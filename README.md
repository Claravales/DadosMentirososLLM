# 🃏 Mentiroso: reglas del juego

El **Mentiroso** es un juego de cartas de farol. Gana quien consigue deshacerse de todas sus cartas, y para lograrlo hay que mentir con astucia… sin que te pillen.

## Índice

1. [Objetivo](#objetivo)
2. [Material y jugadores](#material-y-jugadores)
3. [Preparación](#preparación)
4. [Cómo se juega](#cómo-se-juega)
5. [Descartar cuatro cartas iguales](#descartar-cuatro-cartas-iguales)
6. [Cuando alguien desconfía](#cuando-alguien-desconfía)
7. [Final de la partida](#final-de-la-partida)
8. [Resumen de las reglas](#resumen-de-las-reglas)
9. [Ejemplo de una ronda](#ejemplo-de-una-ronda)
10. [Decisiones de implementación](#decisiones-de-implementación)
11. [Cómo arrancar la interfaz web](#cómo-arrancar-la-interfaz-web)

---

## Objetivo

**Ser el primer jugador que se queda sin cartas.**

## Material y jugadores

- Una **baraja española tradicional de 40 cartas**: 4 palos (oros, copas, espadas y bastos) y 10 valores: 1 (as), 2, 3, 4, 5, 6, 7, 10 (sota), 11 (caballo) y 12 (rey). **Los palos no importan**: solo cuenta el valor.
- **Los 1 (ases) son comodines**: valen como cualquier otro valor.
- De 2 a 6 jugadores. Se juega en el **sentido de las agujas del reloj**.

## Preparación

1. Se reparten **todas** las cartas entre los jugadores, a partes iguales. Cada jugador mira sus cartas y **no las enseña** a nadie.
2. Si las cartas no se pueden repartir por igual (por ejemplo, 40 entre 3 jugadores), se retiran al azar y boca abajo las que sobren, sin que nadie las vea.
3. Empieza el jugador que tiene el 3 de oros.

## Cómo se juega

El juego se desarrolla en **rondas**. Una ronda empieza cuando un jugador abre el montón central y termina cuando alguien desconfía de otro jugador.

### Abrir la ronda

El primer jugador de la ronda:

1. Elige **las cartas que quiera** de su mano (al menos una) y las coloca **boca abajo** en el centro de la mesa.
2. **Declara en voz alta** cuántas cartas ha jugado y de qué valor. Por ejemplo: *«Dos reyes»*.

Puede decir la verdad o mentir: las cartas que ha colocado pueden no ser realmente reyes.

> El valor declarado es el **valor de la ronda** y no cambia hasta que la ronda termine. Como los ases son comodines, no se puede declarar «ases» como valor de la ronda.

### Los turnos siguientes

Después de cada jugada, **cualquier otro jugador puede desconfiar** de la persona que acaba de tirar las cartas (ver [Cuando alguien desconfía](#cuando-alguien-desconfía)).

Si **nadie** desconfía, la jugada se da por buena y el jugador siguiente coloca las cartas que quiera (al menos una) boca abajo, declarando cuántas son **del valor de la ronda**. Por ejemplo: *«Echo un rey»*. También puede mentir.

No se puede pasar de turno, ni jugar declarando un valor distinto al de la ronda. Solo se puede desconfiar de la **última** jugada.

## Descartar cuatro cartas iguales

Al **comienzo de tu turno**, antes de jugar, si en tu mano tienes **las cuatro cartas de un mismo valor**, puedes descartarlas. Es **opcional**.

- Las cartas descartadas se enseñan boca arriba y salen de la partida: **son información pública**.
- Los ases (comodines) no completan el grupo de otro valor: hacen falta las cuatro cartas reales de ese valor. Los cuatro ases sí forman un grupo y se pueden descartar.
- Si al descartar te quedas **sin cartas, ganas** al instante.

## Cuando alguien desconfía

Se **levantan las cartas de la última jugada** (solo esas, no el resto del montón) y se comprueba si eran todas del valor declarado. **Los ases cuentan como el valor declarado**: una jugada es verdadera si cada carta es del valor declarado o es un as.

| Resultado | Quién se lleva el montón central entero |
|---|---|
| **Mintió:** alguna carta no era del valor declarado ni un as | El jugador que **jugó** las cartas |
| **Decía la verdad:** todas eran del valor declarado o ases | El jugador que **desconfió** |

Las cartas del montón se suman a la mano de quien las recoge. Después empieza una **nueva ronda**, con el montón central vacío: la abre el **jugador que sigue, en el sentido del reloj, al que ha recogido el montón**, y elige un valor nuevo.

## Final de la partida

**Gana el primer jugador que se queda sin cartas.** La partida termina en ese momento. Hay dos formas de quedarse sin cartas:

- **Descartando** cuatro cartas iguales al comienzo de tu turno (ganas al instante).
- **Jugando** tus últimas cartas. En este caso, los demás todavía pueden desconfiar de esa jugada:
  - Si alguien **desconfía y habías mentido**, recoges el montón y la partida continúa.
  - Si **nadie desconfía**, o alguien desconfía y **decías la verdad**, ganas.

## Resumen de las reglas

- Baraja española de 40 cartas, repartida por igual. Los ases (1) son comodines.
- Gana quien se queda sin cartas.
- Cada jugada: las cartas que quieras (al menos una), boca abajo, declarando «N cartas del valor X».
- El valor lo fija quien abre la ronda y se mantiene hasta que alguien desconfíe.
- Tras cada jugada, cualquier otro jugador puede desconfiar de ella.
- Al desconfiar, se destapan solo las últimas cartas jugadas: si había mentira, se lleva el montón quien jugó; si no, se lo lleva quien desconfió.
- Quien sigue, en el sentido del reloj, al que recoge el montón abre la siguiente ronda.
- Si tienes las cuatro cartas de un mismo valor, puedes descartarlas al empezar tu turno.

## Ejemplo de una ronda

Tres jugadores, sentados en este orden: J1, J2 y J3.

1. **J1** abre la ronda. Coloca dos cartas boca abajo (un rey y un 5) y dice: *«Dos reyes»*. Es mentira, pero nadie lo sabe todavía. El valor de la ronda es **rey**.
2. Pueden desconfiar J2 y J3. Los dos creen a J1.
3. **J2** juega: coloca un rey y un as y dice: *«Dos reyes»*. Dice la verdad, porque el as es comodín.
4. Pueden desconfiar J3 y J1. **J3 desconfía.** Se levanta **solo la última jugada**, la de J2: rey y as, es decir, verdadera. **J3 recoge el montón entero** (4 cartas).
5. La nueva ronda la abre el jugador que sigue a J3 en el sentido del reloj: **J1**.

La mentira de J1 (el 5) nunca se descubre, porque al desconfiar solo se levanta la última jugada.

## Decisiones de implementación

Estos puntos no están fijados en las reglas básicas del juego, y los hemos decidido así para la versión con modelos de lenguaje:

| Decisión | Valor |
|---|---|
| Baraja | Española de 40 cartas (sin 8 ni 9), palos sin importancia |
| Reparto desigual | Las cartas que sobran se retiran al azar, boca abajo |
| Qué se destapa al desconfiar | Solo la última jugada |
| Valor declarado | Cualquiera menos el as (que es comodín) |
| Quién abre la ronda siguiente | El jugador que sigue, en el sentido del reloj, al que recoge el montón |
| Descartar cuatro cartas iguales | Opcional, al empezar el turno propio, boca arriba |
| Fin de la partida | Cuando alguien se queda sin cartas |
| Límite de seguridad | 500 turnos. Solo evita bucles infinitos; en una partida normal no se alcanza. Si ocurre, la partida se anota como no terminada |

**Información de cada jugador.** Cada jugador conoce solo sus cartas. Es información pública cuántas cartas tiene cada jugador, el tamaño del montón, las jugadas declaradas, las cartas destapadas tras una desconfianza y los grupos descartados.

## Cómo arrancar la interfaz web

La interfaz web permite ver partidas entre bots y modelos de lenguaje con las cartas de la baraja española, directamente en el navegador. Todo funciona en local.

### Requisitos

- **Python 3.8 o superior.** La interfaz solo usa la librería estándar: no hay que instalar dependencias.
- **[Ollama](https://ollama.com)** (opcional), si quieres que jueguen modelos de lenguaje. Descarga antes los modelos que vayas a usar, por ejemplo:

  ```bash
  ollama pull llama3.2
  ```

  Sin Ollama se puede jugar igualmente con el bot `aleatorio`.

### Arrancar

Desde la carpeta raíz del proyecto:

```bash
python web_app.py
```

El servidor se abre en `http://127.0.0.1:8765` (si el puerto está ocupado, prueba los siguientes) y abre una pestaña del navegador automáticamente. Si ya estaba en marcha, solo vuelve a abrir la pestaña.

Al cerrar la pestaña, el servidor se cierra solo a los pocos segundos. También se puede parar con `Ctrl+C` en la terminal.

### Opciones

| Opción | Qué hace |
|---|---|
| `--port 8765` | Puerto en el que escucha el servidor (por defecto, 8765) |
| `--no-browser` | No abre el navegador automáticamente; entra tú en la dirección que aparece en la terminal |
| `--logs carpeta` | Carpeta donde se guardan las partidas (por defecto, `logs/`) |
| `--sin-log` | No guarda las partidas |

### Uso

1. Añade de **2 a 6 jugadores** con el botón **+ Añadir**: el bot `aleatorio`, los modelos instalados en Ollama (con el estilo que elijas: `basic`, `cot`, `agresivo`, `conservador` o `probabilista`) o uno personalizado con el formato `ollama:<modelo>@<estilo>`.
2. Elige el número de partidas y la semilla, y si quieres **rotar los asientos** entre partidas (compensa la ventaja de salir primero). Con **Semilla aleatoria** cada partida tiene un reparto nuevo; la semilla usada aparece en el registro de la partida y en el log, por si quieres repetirla.
3. Pulsa **Jugar**. Puedes cambiar la velocidad, pausar o ocultar las cartas de los jugadores mientras se juega.

Si Ollama no está abierto, la aplicación intenta arrancarlo; si un modelo no está instalado, te indica el comando `ollama pull` para instalarlo.

Cada partida se guarda en `logs/` como narración (`.txt`) y detalle (`.jsonl`). El botón **Abrir carpeta de registros** abre esa carpeta.

> El jugador `humano` no está disponible en la interfaz web. Para jugar tú contra los bots, usa la consola:
>
> ```bash
> python jugar.py humano aleatorio ollama:llama3.2@cot
> ```
