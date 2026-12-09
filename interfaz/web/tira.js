// La tira bajo la lectura cambia con el instrumento y la fuente:
// clavijas (guitarra), teclado (piano), trazo de altura (voz) y forma de onda (archivo).

import { acercar, ajustarLienzo, colores, FUENTE } from "./lienzo.js";

const NOMBRES = ["Do", "Do♯", "Re", "Re♯", "Mi", "Fa", "Fa♯", "Sol", "Sol♯", "La", "La♯", "Si"];
const ES_NEGRA = [false, true, false, true, false, false, true, false, true, false, true, false];

export const nombreDeMidi = (midi) => `${NOMBRES[midi % 12]}${Math.floor(midi / 12) - 1}`;
export const hzDeMidi = (midi, la4 = 440) => la4 * 2 ** ((midi - 69) / 12);

/** 'Do#3' -> { nombre: 'Do', alteracion: '♯', octava: '3' } */
export function partirNota(nota) {
  const [, nombre, sostenido, octava] = /^([A-Za-z]+)(#?)(-?\d+)$/.exec(nota);
  return { nombre, alteracion: sostenido ? "♯" : "", octava };
}

// ---------------------------------------------------------------- clavijas

/** Seis clavijas, una por cuerda (Tabla I). Tocar una hace sonar su nota de referencia. */
export function crearClavijas(contenedor, cuerdas, alTocar) {
  const botones = new Map();
  for (const cuerda of cuerdas) {
    const { nombre, alteracion, octava } = partirNota(cuerda.nota);
    const boton = document.createElement("button");
    boton.className = "clavija";
    boton.setAttribute("aria-label", `Cuerda ${cuerda.cuerda}, ${cuerda.nota}. Tocar la nota de referencia`);
    boton.innerHTML = `<span>${nombre}${alteracion}<sub>${octava}</sub></span>` +
      `<svg class="icono clavija-listo"><use href="#i-listo"/></svg>`;
    boton.addEventListener("click", () => {
      alTocar(cuerda.hz);
      sonar(boton);
    });
    contenedor.append(boton);
    botones.set(cuerda.midi, boton);
  }
  return {
    /** Resalta la cuerda que suena (o ninguna). */
    marcar(midi) {
      for (const [m, boton] of botones) boton.classList.toggle("activa", m === midi);
    },
    afinar(midi, afinada) {
      botones.get(midi)?.classList.toggle("afinada", afinada);
    },
    tiene: (midi) => botones.has(midi),
  };
}

function sonar(boton) {
  boton.classList.remove("suena");
  void boton.offsetWidth;                 // reinicia la animación
  boton.classList.add("suena");
}

// ---------------------------------------------------------------- teclado

/** Teclado de `desde` a `hasta` (La2 a La5, el rango de piano de la propuesta). */
export function crearTeclado(contenedor, desde, hasta, alTocar) {
  const teclado = document.createElement("div");
  teclado.className = "teclado";
  const botones = new Map();

  const tecla = (midi, negra) => {
    const boton = document.createElement("button");
    boton.className = negra ? "tecla-tira negra" : "tecla-tira";
    boton.setAttribute("aria-label", `${nombreDeMidi(midi)}. Tocar la nota de referencia`);
    if (midi % 12 === 0) boton.innerHTML = `<span>${nombreDeMidi(midi)}</span>`;
    boton.addEventListener("click", () => {
      alTocar(hzDeMidi(midi));
      sonar(boton);
    });
    botones.set(midi, boton);
    return boton;
  };

  for (let midi = desde; midi <= hasta; midi++) {
    if (ES_NEGRA[midi % 12]) continue;
    const hueco = document.createElement("div");
    hueco.className = "blanca-tira";
    hueco.append(tecla(midi, false));
    if (midi + 1 <= hasta && ES_NEGRA[(midi + 1) % 12]) hueco.append(tecla(midi + 1, true));
    teclado.append(hueco);
  }
  contenedor.append(teclado);
  return {
    marcar(midi) {
      for (const [m, boton] of botones) boton.classList.toggle("activa", m === midi);
    },
  };
}

// ---------------------------------------------------------------- trazo de altura (voz)

const SEGUNDOS = 6;
const SEMITONOS = 5;          // alto de la ventana

export class Trazo {
  constructor(canvas) {
    const { g, medida } = ajustarLienzo(canvas);
    this.g = g;
    this.medida = medida;
    this.puntos = [];          // {t, midi} con midi fraccionario
    this.centro = 57;          // La3
  }

  agregar(midi, t = performance.now()) {
    this.puntos.push({ t, midi });
  }

  cuadro(ahora, dt) {
    const { g } = this;
    const { w, h } = this.medida;
    const c = colores();
    while (this.puntos.length && ahora - this.puntos[0].t > SEGUNDOS * 1000) this.puntos.shift();
    const ultimo = this.puntos[this.puntos.length - 1];
    if (ultimo) this.centro = acercar(this.centro, ultimo.midi, dt, 0.5);

    const carril = h / SEMITONOS;
    const y = (midi) => h / 2 - (midi - this.centro) * carril;
    const x = (t) => w - 14 - ((ahora - t) / (SEGUNDOS * 1000)) * (w - 60);

    g.clearRect(0, 0, w, h);
    g.textBaseline = "middle";
    g.textAlign = "left";
    g.font = `600 11.5px ${FUENTE}`;
    for (let m = Math.floor(this.centro - 3); m <= this.centro + 3; m++) {
      // Los carriles entran y salen por los bordes: se desvanecen en vez de cortarse.
      const alBorde = Math.min(y(m), h - y(m));
      g.globalAlpha = Math.max(0, Math.min(1, alBorde / 12));
      // franja de ±5 cents alrededor de cada nota
      g.fillStyle = c.afinadoSuave;
      g.fillRect(50, y(m + 0.05), w - 50, y(m - 0.05) - y(m + 0.05));
      g.fillStyle = c.tinta2;
      g.fillText(nombreDeMidi(m), 4, y(m));
    }
    g.globalAlpha = 1;

    g.lineWidth = 3.5;
    g.lineCap = g.lineJoin = "round";
    g.strokeStyle = c.acento;
    g.beginPath();
    let anterior = null;
    for (const p of this.puntos) {
      const seguido = anterior && p.t - anterior.t < 350 && Math.abs(p.midi - anterior.midi) < 2.5;
      if (seguido) g.lineTo(x(p.t), y(p.midi));
      else g.moveTo(x(p.t), y(p.midi));
      anterior = p;
    }
    g.stroke();
    if (ultimo && ahora - ultimo.t < 350) {
      g.fillStyle = c.tinta;
      g.beginPath();
      g.arc(x(ultimo.t), y(ultimo.midi), 5.5, 0, Math.PI * 2);
      g.fill();
    }
  }
}

// ---------------------------------------------------------------- forma de onda (archivo)

export class Onda {
  constructor(canvas) {
    const { g, medida } = ajustarLienzo(canvas, () => this.dibujar());
    this.g = g;
    this.medida = medida;
    this.lectura = null;
    this.avance = 0;
  }

  fijar(lectura) {
    this.lectura = lectura;
    this.avance = 0;
    this.dibujar();
  }

  /** Posición de reproducción, de 0 a 1. */
  progreso(avance) {
    if (Math.abs(avance - this.avance) < 0.001) return;
    this.avance = avance;
    this.dibujar();
  }

  dibujar() {
    const { g, lectura } = this;
    const { w, h } = this.medida;
    g.clearRect(0, 0, w, h);
    if (!lectura?.onda) return;
    const c = colores();
    const { min, max } = lectura.onda;
    const n = max.length;
    const medio = h / 2;
    const amplitud = h / 2 - 5;
    const x = (i) => (i + 0.5) * (w / n);
    const x0 = (lectura.tramo.inicio_s / lectura.duracion_s) * w;
    const x1 = (lectura.tramo.fin_s / lectura.duracion_s) * w;

    // tramo analizado
    g.fillStyle = c.acentoSuave;
    g.beginPath();
    g.roundRect(x0, 0, x1 - x0, h, 12);
    g.fill();

    // señal: una barra por columna, más oscura dentro del tramo
    g.lineCap = "round";
    g.lineWidth = Math.max(1, (w / n) * 0.62);
    for (const dentro of [false, true]) {
      g.strokeStyle = dentro ? c.acentoTexto : c.tinta2;
      g.globalAlpha = dentro ? 1 : 0.5;
      g.beginPath();
      for (let i = 0; i < n; i++) {
        if ((x(i) >= x0 && x(i) <= x1) !== dentro) continue;
        g.moveTo(x(i), medio - max[i] * amplitud);
        g.lineTo(x(i), medio - min[i] * amplitud + 0.01);
      }
      g.stroke();
    }
    g.globalAlpha = 1;

    // envolvente RMS
    g.lineWidth = 1.8;
    g.strokeStyle = c.tinta;
    g.beginPath();
    lectura.envolvente.forEach((valor, i) => {
      const y = medio - valor * amplitud;
      if (i) g.lineTo(x(i), y);
      else g.moveTo(x(i), y);
    });
    g.stroke();

    // cursor de reproducción
    if (this.avance > 0) {
      g.fillStyle = c.tinta;
      g.fillRect(this.avance * w - 1.25, 0, 2.5, h);
    }
  }
}
