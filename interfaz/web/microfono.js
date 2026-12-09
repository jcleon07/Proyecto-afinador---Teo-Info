// Micrófono: guarda los últimos segundos de audio y el nivel de entrada.
// Sin supresión de ruido ni control de ganancia, como pide el README para grabar.

const SEGUNDOS_GUARDADOS = 2;

export class Microfono {
  constructor() {
    this.nivel = 0;          // 0 (silencio) a 1 (fuerte), para los indicadores
    this.escritas = 0;
  }

  get fs() {
    return this.ctx.sampleRate;
  }

  async abrir() {
    if (!navigator.mediaDevices?.getUserMedia) {
      throw new DOMException("Sin acceso a dispositivos de audio", "NotSupportedError");
    }
    this.flujo = await navigator.mediaDevices.getUserMedia({
      audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: false, channelCount: 1 },
    });
    this.ctx = new AudioContext({ latencyHint: "interactive" });
    await this.ctx.audioWorklet.addModule("captura.js");
    this.anillo = new Float32Array(Math.ceil(this.ctx.sampleRate * SEGUNDOS_GUARDADOS));
    this.pos = 0;
    this.escritas = 0;
    this.fuente = this.ctx.createMediaStreamSource(this.flujo);
    this.nodo = new AudioWorkletNode(this.ctx, "captura", { numberOfInputs: 1, numberOfOutputs: 0 });
    this.nodo.port.onmessage = (e) => this.#recibir(e.data);
    this.fuente.connect(this.nodo);
    if (this.ctx.state === "suspended") await this.ctx.resume();
  }

  #recibir(bloque) {
    let suma = 0;
    for (let i = 0; i < bloque.length; i++) {
      this.anillo[this.pos] = bloque[i];
      this.pos = (this.pos + 1) % this.anillo.length;
      suma += bloque[i] * bloque[i];
    }
    this.escritas += bloque.length;
    const db = 10 * Math.log10(suma / bloque.length + 1e-12);
    this.nivel = Math.min(1, Math.max(0, (db + 62) / 44));   // -62 dBFS -> 0, -18 dBFS -> 1
  }

  /** Las últimas `segundos` de audio como Float32Array, o null si aún no hay suficientes. */
  ultimoTramo(segundos) {
    const n = Math.round(segundos * this.fs);
    if (this.escritas < n) return null;
    const tramo = new Float32Array(n);
    const inicio = (this.pos - n + this.anillo.length) % this.anillo.length;
    const hastaElFinal = Math.min(n, this.anillo.length - inicio);
    tramo.set(this.anillo.subarray(inicio, inicio + hastaElFinal));
    tramo.set(this.anillo.subarray(0, n - hastaElFinal), hastaElFinal);
    return tramo;
  }

  cerrar() {
    this.flujo?.getTracks().forEach((pista) => pista.stop());
    this.nodo?.disconnect();
    this.ctx?.close();
    this.nivel = 0;
  }
}
