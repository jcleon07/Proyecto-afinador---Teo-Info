// Espectro en vivo: la curva, los armónicos k·f0 numerados en el eje y una línea por método.
// El pico más alto sobresale del borde superior del módulo.

import { acercar, ajustarLienzo, colores, FUENTE } from "./lienzo.js";

const PISO_DB = -70;
const MARGEN = { izq: 30, der: 10, arriba: 8, abajo: 30 };
const METODOS = ["fft", "hps", "yin"];

export class Espectro {
  constructor(canvas) {
    const { g, medida } = ajustarLienzo(canvas, () => (this.quieto = false));
    this.g = g;
    this.medida = medida;
    this.hz = null;
    this.actual = new Float32Array(2);   // alturas 0..1 dibujadas (en reposo: una línea plana)
    this.meta = new Float32Array(2);     // alturas 0..1 de la última lectura
    this.armonicos = [];       // [{k, hz, x}] con x animada
    this.metodos = {};         // {fft: {hz, x}, ...}
    this.presencia = 0;        // 0..1: cuánto se ven armónicos y métodos
    this.activo = false;
    this.quieto = false;
  }

  /** Lectura con `espectro`, `armonicos` y `metodos`, o null para dejarlo en reposo. */
  fijar(lectura) {
    this.quieto = false;
    if (!lectura?.espectro) {
      this.activo = false;
      this.meta.fill(0);
      return;
    }
    const { hz, db } = lectura.espectro;
    if (this.actual.length !== db.length) {
      this.actual = new Float32Array(db.length);
      this.meta = new Float32Array(db.length);
    }
    this.hz = hz;
    for (let i = 0; i < db.length; i++) this.meta[i] = 1 - db[i] / PISO_DB;
    this.activo = true;

    const previos = new Map(this.armonicos.map((a) => [a.k, a.x]));
    this.armonicos = lectura.armonicos
      .filter((a) => a.hz >= hz[0] && a.hz <= hz[hz.length - 1])
      .map((a) => ({ k: a.k, hz: a.hz, x: previos.get(a.k) ?? this.#x(a.hz) }));
    for (const m of METODOS) {
      const f0 = lectura.metodos[m].f0;
      if (f0 === null) delete this.metodos[m];
      else this.metodos[m] = { hz: f0, x: this.metodos[m]?.x ?? this.#x(f0) };
    }
  }

  #x(hz) {
    const { w } = this.medida;
    const [f0, f1] = [this.hz[0], this.hz[this.hz.length - 1]];
    const t = Math.log(hz / f0) / Math.log(f1 / f0);
    return MARGEN.izq + Math.min(1, Math.max(0, t)) * (w - MARGEN.izq - MARGEN.der);
  }

  cuadro(dt) {
    if (this.quieto) return;
    let movimiento = 0;
    for (let i = 0; i < this.actual.length; i++) {
      const siguiente = acercar(this.actual[i], this.meta[i], dt, 0.07);
      movimiento += Math.abs(siguiente - this.actual[i]);
      this.actual[i] = siguiente;
    }
    const presencia = acercar(this.presencia, this.activo ? 1 : 0, dt, 0.12);
    movimiento += Math.abs(presencia - this.presencia);
    this.presencia = presencia;
    for (const marca of [...this.armonicos, ...Object.values(this.metodos)]) {
      const x = acercar(marca.x, this.#x(marca.hz), dt, 0.09);
      movimiento += Math.abs(x - marca.x) / 100;
      marca.x = x;
    }
    this.quieto = movimiento < 1e-4;
    this.#dibujar();
  }

  #dibujar() {
    const { g } = this;
    const { w, h } = this.medida;
    const c = colores();
    const base = h - MARGEN.abajo;
    const alto = base - MARGEN.arriba;
    const n = this.actual.length;
    const paso = (w - MARGEN.izq - MARGEN.der) / (n - 1);
    const px = (i) => MARGEN.izq + i * paso;
    const py = (i) => base - this.actual[i] * alto;

    g.clearRect(0, 0, w, h);

    // curva suavizada: primero el relleno, después la línea
    const trazarCurva = () => {
      g.beginPath();
      g.moveTo(px(0), py(0));
      for (let i = 1; i < n - 1; i++) {
        g.quadraticCurveTo(px(i), py(i), (px(i) + px(i + 1)) / 2, (py(i) + py(i + 1)) / 2);
      }
      g.lineTo(px(n - 1), py(n - 1));
    };

    trazarCurva();
    g.lineTo(px(n - 1), base);
    g.lineTo(px(0), base);
    g.closePath();
    const relleno = g.createLinearGradient(0, MARGEN.arriba, 0, base);
    relleno.addColorStop(0, c.acento);
    relleno.addColorStop(1, c.acentoSuave);
    g.globalAlpha = 0.5;
    g.fillStyle = relleno;
    g.fill();
    g.globalAlpha = 1;

    trazarCurva();
    g.lineWidth = 2;
    g.lineJoin = "round";
    g.strokeStyle = c.tinta;
    g.globalAlpha = 0.22 + 0.78 * this.presencia;     // en reposo queda una línea tenue
    g.stroke();
    g.globalAlpha = 1;

    if (this.presencia < 0.01) return;

    // armónicos: marca y número bajo el eje (el 1 es la fundamental)
    g.textAlign = "center";
    g.textBaseline = "top";
    for (const { k, x } of this.armonicos) {
      const fundamental = k === 1;
      g.globalAlpha = this.presencia * (fundamental ? 1 : 0.8);
      g.fillStyle = fundamental ? c.acentoTexto : c.tinta2;
      g.fillRect(x - (fundamental ? 1.5 : 0.75), base, fundamental ? 3 : 1.5, 6);
      g.font = `${fundamental ? 750 : 550} ${fundamental ? 13 : 12}px ${FUENTE}`;
      g.fillText(fundamental ? "f₀" : String(k), x, base + 10);
    }

    // métodos: una línea por método; si coinciden quedan juntas, si no se ve cuál se fue a un armónico
    METODOS.forEach((m, i) => {
      const marca = this.metodos[m];
      if (!marca) return;
      const x = Math.round(marca.x + (i - 1) * 4);
      g.globalAlpha = this.presencia * 0.9;
      g.fillStyle = c[m];
      g.fillRect(x - 1.25, MARGEN.arriba + 4, 2.5, alto - 4);
    });
    g.globalAlpha = 1;
  }
}
