// Nota de referencia: fundamental y unos armónicos que se apagan, como una cuerda pulsada.

let ctx;

export function tocarNota(hz, duracion = 1.5) {
  ctx ??= new AudioContext();
  if (ctx.state === "suspended") ctx.resume();
  const t = ctx.currentTime;
  const salida = ctx.createGain();
  salida.gain.setValueAtTime(0.0001, t);
  salida.gain.exponentialRampToValueAtTime(0.26, t + 0.012);
  salida.gain.exponentialRampToValueAtTime(0.0001, t + duracion);
  salida.connect(ctx.destination);
  for (let k = 1; k <= 6 && k * hz < 8000; k++) {
    const oscilador = ctx.createOscillator();
    const ganancia = ctx.createGain();
    oscilador.frequency.value = k * hz;
    ganancia.gain.value = 1 / k ** 1.4;
    oscilador.connect(ganancia).connect(salida);
    oscilador.start(t);
    oscilador.stop(t + duracion + 0.05);
  }
}
