// Arco del afinador: ±50 cents. La aguja se mueve con un resorte y las marcas crecen a su paso.

const SVG = "http://www.w3.org/2000/svg";
const CX = 300, CY = 330, R = 270;      // centro de giro y radio, en unidades del viewBox
const GRADOS = 48;                      // ±50 cents ocupan ±48°
const RIGIDEZ = 190;

const angulo = (cents) => (cents / 50) * GRADOS;

function punto(cents, radio) {
  const a = (angulo(cents) * Math.PI) / 180;
  return [CX + radio * Math.sin(a), CY - radio * Math.cos(a)];
}

export class Dial {
  constructor(svg, { calmado = false } = {}) {
    this.aguja = svg.querySelector(".aguja");
    this.amortiguacion = calmado ? 28 : 20;     // con 28 no rebota
    this.x = 0;
    this.v = 0;
    this.objetivo = 0;
    this.visible = false;
    this.quieto = false;

    const grupo = svg.querySelector(".arco-marcas");
    this.marcas = [];
    for (let cents = -50; cents <= 50; cents += 5) {
      const linea = document.createElementNS(SVG, "line");
      grupo.append(linea);
      this.marcas.push({ cents, linea });
    }

    // zona de "afinado": ±5 cents, el mismo umbral de afinar.py
    const r = R - 13;
    const [x1, y1] = punto(-5, r), [x2, y2] = punto(5, r);
    svg.querySelector(".arco-zona").setAttribute("d", `M${x1} ${y1}A${r} ${r} 0 0 1 ${x2} ${y2}`);
    this.#dibujar();
  }

  /** cents entre -50 y 50, o null cuando no hay nota (la aguja vuelve al centro). */
  fijar(cents) {
    this.visible = cents !== null;
    this.objetivo = cents === null ? 0 : Math.max(-50, Math.min(50, cents));
    this.quieto = false;
  }

  cuadro(dt) {
    if (this.quieto) return;
    for (let resto = dt; resto > 0; resto -= 0.004) {
      const h = Math.min(resto, 0.004);
      this.v += (-RIGIDEZ * (this.x - this.objetivo) - this.amortiguacion * this.v) * h;
      this.x += this.v * h;
    }
    this.quieto = Math.abs(this.v) < 0.01 && Math.abs(this.x - this.objetivo) < 0.01;
    this.#dibujar();
  }

  #dibujar() {
    this.aguja.style.transform = `rotate(${angulo(this.x).toFixed(2)}deg)`;
    for (const { cents, linea } of this.marcas) {
      const cerca = this.visible ? Math.exp(-(((cents - this.x) / 9) ** 2)) : 0;
      const mayor = cents === 0 || Math.abs(cents) === 50;
      const media = cents % 10 === 0;
      const largo = (mayor ? 26 : media ? 17 : 11) + cerca * 12;
      const [x1, y1] = punto(cents, R + cerca * 4);
      const [x2, y2] = punto(cents, R - largo);
      linea.setAttribute("x1", x1.toFixed(1));
      linea.setAttribute("y1", y1.toFixed(1));
      linea.setAttribute("x2", x2.toFixed(1));
      linea.setAttribute("y2", y2.toFixed(1));
      linea.setAttribute("stroke-width", ((mayor ? 4 : 2.6) + cerca * 1.6).toFixed(2));
      linea.setAttribute("opacity", Math.min(1, (mayor ? 0.85 : media ? 0.5 : 0.3) + cerca * 0.6).toFixed(2));
    }
  }
}
