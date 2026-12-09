// Utilidades compartidas por los dibujos en canvas.

/** Ajusta el canvas a su tamaño en pantalla (con la densidad del monitor) y avisa al cambiar. */
export function ajustarLienzo(canvas, alCambiar) {
  const g = canvas.getContext("2d");
  const medida = { w: 0, h: 0 };
  const ajustar = () => {
    const caja = canvas.getBoundingClientRect();
    const dpr = window.devicePixelRatio || 1;
    medida.w = caja.width;
    medida.h = caja.height;
    canvas.width = Math.max(1, Math.round(caja.width * dpr));
    canvas.height = Math.max(1, Math.round(caja.height * dpr));
    g.setTransform(dpr, 0, 0, dpr, 0, 0);
  };
  ajustar();
  // el observador avisa una primera vez al empezar y luego con cada cambio de tamaño
  new ResizeObserver(() => {
    ajustar();
    alCambiar?.();
  }).observe(canvas);
  return { g, medida };
}

/** Colores vigentes de la interfaz (cambian con el instrumento y se animan en CSS). */
export function colores() {
  const estilo = getComputedStyle(document.body);
  const leer = (nombre) => estilo.getPropertyValue(nombre).trim();
  return {
    tinta: leer("--tinta"), tinta2: leer("--tinta-2"), linea: leer("--linea"),
    acento: leer("--acento"), acentoTexto: leer("--acento-texto"),
    acentoSuave: leer("--acento-suave"), acentoMedio: leer("--acento-medio"),
    afinado: leer("--afinado"), afinadoSuave: leer("--afinado-suave"),
    fft: leer("--fft"), hps: leer("--hps"), yin: leer("--yin"),
  };
}

export const FUENTE = '"Bricolage Grotesque", "Segoe UI", system-ui, sans-serif';

/** Acerca `actual` a `meta` con una constante de tiempo `tau` (s), sin depender de los fps. */
export const acercar = (actual, meta, dt, tau) => actual + (meta - actual) * (1 - Math.exp(-dt / tau));
