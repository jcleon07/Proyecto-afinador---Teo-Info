// Afinador: une el micrófono o el archivo con la lectura del servidor y la dibuja.

import * as api from "./api.js";
import { Dial } from "./dial.js";
import { Espectro } from "./espectro.js";
import { acercar } from "./lienzo.js";
import { Microfono } from "./microfono.js";
import { crearClavijas, crearTeclado, Onda, partirNota, Trazo } from "./tira.js";
import { tocarNota } from "./tono.js";

const VENTANA_S = 0.35;            // tramo que se analiza en vivo
const CADA_MS = 90;                // tiempo mínimo entre lecturas
const ESPERA_SIN_NOTA_MS = 650;    // cuánto se sostiene la última nota al quedar en silencio
const AFINADO_CENTS = 5;           // mismo umbral de afinar.py
const SOSTENER_MS = 500;           // tiempo afinada para marcar la cuerda
const DESAFINADA_CENTS = 12;       // la marca se quita si la cuerda vuelve a sonar así de lejos
const PIANO = { desde: 45, hasta: 81 };   // La2 a La5

const $ = (selector) => document.querySelector(selector);
const cuerpo = document.body;
const calmado = matchMedia("(prefers-reduced-motion: reduce)").matches;

const dial = new Dial($(".arco"), { calmado });
const espectro = new Espectro($("#espectro"));
const trazo = new Trazo($("#trazo"));
const onda = new Onda($("#onda"));
const audio = $("#audio");

const estado = {
  micro: null,
  cuerdas: [],
  clavijas: null,
  teclado: null,
  midi: null,              // nota en pantalla
  candidata: null,         // nota nueva que espera una segunda lectura
  ultimaNota: 0,
  afinadoDesde: null,
  silencioHasta: 0,        // mientras suena la nota de referencia no se marcan cuerdas
  archivo: null,           // { nombre, url, lectura, propio }
  nivel: 0,
};

// ---------------------------------------------------------------- formato

const numero = (valor, decimales) =>
  valor.toLocaleString("es-CO", { minimumFractionDigits: decimales, maximumFractionDigits: decimales });

function centsConSigno(cents) {
  const entero = Math.round(cents);
  return (entero > 0 ? "+" : entero < 0 ? "−" : "") + Math.abs(entero);
}

function animar(elemento) {
  elemento.classList.remove("cambia");
  void elemento.offsetWidth;
  elemento.classList.add("cambia");
}

// ---------------------------------------------------------------- lectura en pantalla

const INDICACIONES = {
  afinado: { icono: "#i-listo", texto: "Afinado" },
  subir: { icono: "#i-subir", texto: "Subir" },      // nota baja: hay que subirla
  bajar: { icono: "#i-bajar", texto: "Bajar" },
};

function mostrar(lectura) {
  const cambioDeNota = lectura.midi !== estado.midi;
  estado.midi = lectura.midi;
  cuerpo.dataset.lectura = "nota";

  if (cambioDeNota) {
    const { nombre, alteracion, octava } = partirNota(lectura.nota);
    $(".nota-nombre").textContent = nombre;
    $(".nota-alteracion").textContent = alteracion;
    $(".nota-octava").textContent = octava;
    $("#nota-en").textContent = lectura.nota_en.replace("#", "♯");
    animar($(".nota"));
    estado.afinadoDesde = null;
  }
  $("#cents").textContent = centsConSigno(lectura.cents);
  $("#hz").textContent = numero(lectura.f0, 1);
  dial.fijar(lectura.cents);

  const afinacion = Math.abs(lectura.cents) <= AFINADO_CENTS ? "afinado" : lectura.cents < 0 ? "subir" : "bajar";
  if (cuerpo.dataset.afinacion !== afinacion) {
    cuerpo.dataset.afinacion = afinacion;
    $(".indicacion use").setAttribute("href", INDICACIONES[afinacion].icono);
    $(".indicacion span").textContent = INDICACIONES[afinacion].texto;
    animar($(".indicacion"));
  }

  mostrarMetodos(lectura.metodos);
  espectro.fijar(lectura);
  marcarInstrumentos(lectura.midi);
}

function limpiar() {
  estado.midi = null;
  estado.candidata = null;
  estado.afinadoDesde = null;
  cuerpo.dataset.lectura = "vacia";
  cuerpo.dataset.afinacion = "";
  dial.fijar(null);
  espectro.fijar(null);
  mostrarMetodos(null);
  marcarInstrumentos(null);
}

function mostrarMetodos(metodos) {
  for (const fila of document.querySelectorAll("#metodos li")) {
    const metodo = metodos?.[fila.dataset.metodo];
    const hz = fila.querySelector(".metodo-hz");
    const marca = fila.querySelector(".metodo-marca");
    hz.textContent = metodo?.f0 ? `${numero(metodo.f0, 2)} Hz` : "";

    let clase = "", contenido = "";
    if (metodo?.f0) {
      const { factor } = metodo;
      if (factor === 1) [clase, contenido] = ["coincide", '<svg class="icono"><use href="#i-listo"/></svg>'];
      else if (factor > 1) [clase, contenido] = ["falla", `×${factor}`];
      else if (factor) [clase, contenido] = ["falla", `÷${Math.round(1 / factor)}`];
      else [clase, contenido] = ["falla", "≠"];
    }
    const firma = clase + contenido;
    if (marca.dataset.firma !== firma) {
      marca.dataset.firma = firma;
      marca.className = `metodo-marca ${clase}`;
      marca.innerHTML = contenido;
      if (contenido) animar(marca);
    }
  }
}

/** Resalta la nota en las clavijas, el teclado y las figuras. */
function marcarInstrumentos(midi) {
  estado.clavijas?.marcar(midi);
  estado.teclado?.marcar(midi);
  const cuerda = estado.cuerdas.findIndex((c) => c.midi === midi);
  document.querySelectorAll(".cuerda").forEach((g, i) => g.classList.toggle("activa", i === cuerda));
  const clase = midi === null ? null : String(midi % 12);
  document.querySelectorAll(".figura-piano .tecla")
    .forEach((g) => g.classList.toggle("activa", g.dataset.clase === clase));
}

// ---------------------------------------------------------------- en vivo

function recibirEnVivo(lectura) {
  const ahora = performance.now();
  if (!lectura.activo) {
    if (estado.midi !== null && ahora - estado.ultimaNota > ESPERA_SIN_NOTA_MS) limpiar();
    return;
  }
  estado.ultimaNota = ahora;

  // un cambio de nota se acepta con dos lecturas seguidas iguales (evita saltos en el ataque)
  if (estado.midi !== null && lectura.midi !== estado.midi && estado.candidata !== lectura.midi) {
    estado.candidata = lectura.midi;
    return;
  }
  estado.candidata = null;
  mostrar(lectura);
  trazo.agregar(lectura.midi + lectura.cents / 100, ahora);
  seguirAfinacion(lectura, ahora);
}

/** Marca la cuerda cuando se sostiene afinada y le quita la marca si vuelve a sonar lejos. */
function seguirAfinacion(lectura, ahora) {
  if (!estado.clavijas?.tiene(lectura.midi) || ahora < estado.silencioHasta) return;
  const desvio = Math.abs(lectura.cents);
  if (desvio <= AFINADO_CENTS) {
    estado.afinadoDesde ??= ahora;
    if (ahora - estado.afinadoDesde >= SOSTENER_MS) estado.clavijas.afinar(lectura.midi, true);
  } else {
    estado.afinadoDesde = null;
    if (desvio > DESAFINADA_CENTS) estado.clavijas.afinar(lectura.midi, false);
  }
}

const AVISOS = {
  NotAllowedError: ["Sin acceso al micrófono", "Dale permiso a esta página en el navegador y vuelve a intentar."],
  NotFoundError: ["No hay un micrófono conectado", "Conecta uno y vuelve a intentar, o usa una grabación."],
};

async function empezar() {
  if (cuerpo.dataset.vivo === "pidiendo" || cuerpo.dataset.vivo === "escuchando") return;
  cuerpo.dataset.vivo = "pidiendo";
  const micro = new Microfono();
  try {
    await micro.abrir();
  } catch (error) {
    micro.cerrar();
    const clave = error.name === "SecurityError" ? "NotAllowedError"
      : error.name === "OverconstrainedError" ? "NotFoundError" : error.name;
    const [titulo, ayuda] = AVISOS[clave] ?? ["No se pudo abrir el micrófono", "Vuelve a intentar o usa una grabación."];
    $(".aviso-titulo").textContent = titulo;
    $(".aviso-ayuda").textContent = ayuda;
    cuerpo.dataset.vivo = "bloqueado";
    return;
  }
  if (cuerpo.dataset.fuente !== "vivo") {      // cambió de fuente mientras pedía permiso
    micro.cerrar();
    cuerpo.dataset.vivo = "inicio";
    return;
  }
  estado.micro = micro;
  cuerpo.dataset.vivo = "escuchando";
  $("#escucha").setAttribute("aria-label", "Pausar");
  escuchar(micro);
}

function pausar() {
  estado.micro?.cerrar();
  estado.micro = null;
  if (cuerpo.dataset.vivo !== "bloqueado") cuerpo.dataset.vivo = "inicio";
  $("#escucha").setAttribute("aria-label", "Empezar a escuchar");
  limpiar();
}

async function escuchar(micro) {
  let sinConexion = false;
  while (estado.micro === micro) {
    const inicio = performance.now();
    const tramo = micro.ultimoTramo(VENTANA_S);
    if (tramo) {
      try {
        const lectura = await api.tramo(tramo, micro.fs);
        if (estado.micro !== micro) return;
        if (sinConexion) ocultarMensaje();
        sinConexion = false;
        recibirEnVivo(lectura);
      } catch (error) {
        if (error instanceof api.SinConexion) {
          if (!sinConexion) mensaje("Se perdió la conexión. Vuelve a abrir el afinador con python -m interfaz.", true);
          sinConexion = true;
          limpiar();
          await esperar(900);
        }
      }
    }
    await esperar(Math.max(0, CADA_MS - (performance.now() - inicio)));
  }
}

const esperar = (ms) => new Promise((listo) => setTimeout(listo, ms));

// ---------------------------------------------------------------- archivo

async function abrirGrabacion(pedirLectura, datos) {
  elegirFuente("archivo");
  cerrarArchivo();
  cuerpo.dataset.archivo = "cargando";
  let lectura;
  try {
    lectura = await pedirLectura();
  } catch (error) {
    if (datos.propio) URL.revokeObjectURL(datos.url);
    cuerpo.dataset.archivo = "no";
    mensaje(error.message);
    return;
  }
  if (cuerpo.dataset.fuente !== "archivo") return;
  estado.archivo = { ...datos, lectura };
  cuerpo.dataset.archivo = "si";
  $("#archivo-nombre").textContent = datos.nombre;
  $("#archivo-nombre").title = datos.nombre;
  audio.src = datos.url;
  onda.fijar(lectura);
  if (lectura.activo) mostrar(lectura);
  else mensaje("No se encontró una nota en esta grabación.");
}

const abrirArchivo = (archivo) =>
  abrirGrabacion(() => api.archivo(archivo), { nombre: archivo.name, url: URL.createObjectURL(archivo), propio: true });

function abrirEjemplo(ejemplo) {
  if (ejemplo.instrumento) elegirInstrumento(ejemplo.instrumento);
  return abrirGrabacion(() => api.ejemplo(ejemplo.id), { nombre: `${ejemplo.nombre}.wav`, url: `/audio/${ejemplo.id}` });
}

function cerrarArchivo() {
  audio.pause();
  audio.removeAttribute("src");
  if (estado.archivo?.propio) URL.revokeObjectURL(estado.archivo.url);
  estado.archivo = null;
  cuerpo.dataset.archivo = "no";
  onda.fijar(null);
  limpiar();
}

function pintarBanco(ejemplos) {
  const banco = $("#banco");
  banco.replaceChildren();
  if (!ejemplos.length) {
    const vacio = document.createElement("p");
    vacio.className = "banco-vacio";
    vacio.textContent = "Aún no hay grabaciones en grabaciones/ ni en datos/sinteticos/";
    banco.append(vacio);
    return;
  }
  const GRUPOS = { guitarra: "Guitarra", piano: "Piano", voz: "Voz" };
  let grupo;
  for (const ejemplo of ejemplos) {
    if (ejemplo.instrumento !== grupo) {
      grupo = ejemplo.instrumento;
      const titulo = document.createElement("span");
      titulo.className = "banco-grupo";
      titulo.textContent = GRUPOS[grupo] ?? "Otros";
      banco.append(titulo);
    }
    const ficha = document.createElement("button");
    ficha.className = "ficha";
    ficha.title = `${ejemplo.nombre}.wav`;
    ficha.append(ejemplo.nota?.replace("#", "♯") ?? ejemplo.nombre);
    if (ejemplo.nota && ejemplo.detalle) {
      const detalle = document.createElement("small");
      detalle.textContent = ejemplo.detalle;
      ficha.append(detalle);
    }
    ficha.addEventListener("click", () => abrirEjemplo(ejemplo));
    banco.append(ficha);
  }
}

// ---------------------------------------------------------------- fuente e instrumento

function elegirFuente(fuente) {
  if (cuerpo.dataset.fuente === fuente) return;
  cuerpo.dataset.fuente = fuente;
  document.querySelector(`input[name="fuente"][value="${fuente}"]`).checked = true;
  if (fuente === "archivo") {
    pausar();
    if (cuerpo.dataset.vivo === "bloqueado") cuerpo.dataset.vivo = "inicio";
  } else {
    cerrarArchivo();
  }
}

function elegirInstrumento(instrumento) {
  cuerpo.dataset.instrumento = instrumento;
  document.querySelector(`input[name="instrumento"][value="${instrumento}"]`).checked = true;
}

function tocarReferencia(hz) {
  tocarNota(hz);
  estado.silencioHasta = performance.now() + 2000;
}

// ---------------------------------------------------------------- mensajes

let relojMensaje;

function mensaje(texto, fijo = false) {
  const caja = $("#mensaje");
  caja.textContent = texto;
  caja.hidden = false;
  clearTimeout(relojMensaje);
  if (!fijo) relojMensaje = setTimeout(ocultarMensaje, 4500);
}

function ocultarMensaje() {
  $("#mensaje").hidden = true;
}

// ---------------------------------------------------------------- eventos

$("#fuente").addEventListener("change", (e) => elegirFuente(e.target.value));
$("#instrumento").addEventListener("change", (e) => elegirInstrumento(e.target.value));
$("#escucha").addEventListener("click", () => (cuerpo.dataset.vivo === "escuchando" ? pausar() : empezar()));
$("#reintentar").addEventListener("click", () => {
  cuerpo.dataset.vivo = "inicio";
  empezar();
});
$("#usar-archivo").addEventListener("click", () => elegirFuente("archivo"));

$("#elegir").addEventListener("click", () => $("#entrada-archivo").click());
$("#entrada-archivo").addEventListener("change", (e) => {
  if (e.target.files[0]) abrirArchivo(e.target.files[0]);
  e.target.value = "";
});
$("#cerrar-archivo").addEventListener("click", cerrarArchivo);

$("#reproducir").addEventListener("click", () => (audio.paused ? audio.play() : audio.pause()));
for (const evento of ["play", "pause", "ended"]) {
  audio.addEventListener(evento, () => {
    const sonando = !audio.paused && !audio.ended;
    $("#reproducir").classList.toggle("sonando", sonando);
    $("#reproducir").setAttribute("aria-label", sonando ? "Pausar" : "Reproducir");
  });
}
$("#onda").addEventListener("click", (e) => {
  if (!audio.duration) return;
  const caja = e.currentTarget.getBoundingClientRect();
  audio.currentTime = ((e.clientX - caja.left) / caja.width) * audio.duration;
});

$("#banco").addEventListener("wheel", (e) => {
  if (!e.deltaY || e.currentTarget.scrollWidth <= e.currentTarget.clientWidth) return;
  e.currentTarget.scrollLeft += e.deltaY;
  e.preventDefault();
}, { passive: false });

// soltar un archivo en cualquier parte de la ventana
let arrastres = 0;
const traeArchivos = (e) => e.dataTransfer?.types.includes("Files");
addEventListener("dragenter", (e) => {
  if (!traeArchivos(e)) return;
  arrastres++;
  cuerpo.classList.add("arrastrando");
});
addEventListener("dragleave", (e) => {
  if (!traeArchivos(e)) return;
  if (--arrastres <= 0) cuerpo.classList.remove("arrastrando");
});
addEventListener("dragover", (e) => traeArchivos(e) && e.preventDefault());
addEventListener("drop", (e) => {
  if (!traeArchivos(e)) return;
  e.preventDefault();
  arrastres = 0;
  cuerpo.classList.remove("arrastrando");
  if (e.dataTransfer.files[0]) abrirArchivo(e.dataTransfer.files[0]);
});

// el módulo se inclina un poco hacia el puntero y la figura se desplaza más: da profundidad
const puntero = { x: 0, y: 0, sx: 0, sy: 0 };
if (!calmado && matchMedia("(hover: hover)").matches) {
  addEventListener("pointermove", (e) => {
    puntero.x = (e.clientX / innerWidth - 0.5) * 2;
    puntero.y = (e.clientY / innerHeight - 0.5) * 2;
  });
}

// ---------------------------------------------------------------- cuadro a cuadro

let antes = performance.now();

function cuadro(ahora) {
  const dt = Math.min(0.05, (ahora - antes) / 1000);
  antes = ahora;

  dial.cuadro(dt);
  espectro.cuadro(dt);
  if (cuerpo.dataset.fuente === "vivo" && cuerpo.dataset.instrumento === "voz") trazo.cuadro(ahora, dt);
  if (!audio.paused && audio.duration) onda.progreso(audio.currentTime / audio.duration);

  const nivel = acercar(estado.nivel, estado.micro?.nivel ?? 0, dt, 0.06);
  if (Math.abs(nivel - estado.nivel) > 0.002) cuerpo.style.setProperty("--nivel", nivel.toFixed(3));
  estado.nivel = nivel;

  const sx = acercar(puntero.sx, puntero.x, dt, 0.18);
  const sy = acercar(puntero.sy, puntero.y, dt, 0.18);
  if (Math.abs(sx - puntero.sx) + Math.abs(sy - puntero.sy) > 0.0005) {
    const estilo = $(".dial").style;
    estilo.setProperty("--ry", `${(sx * 2.2).toFixed(2)}deg`);
    estilo.setProperty("--rx", `${(-sy * 1.6).toFixed(2)}deg`);
    estilo.setProperty("--px", `${(-sx * 12).toFixed(1)}px`);
    estilo.setProperty("--py", `${(-sy * 7).toFixed(1)}px`);
  }
  puntero.sx = sx;
  puntero.sy = sy;

  requestAnimationFrame(cuadro);
}

// ---------------------------------------------------------------- inicio

async function iniciar() {
  estado.teclado = crearTeclado($("#teclado"), PIANO.desde, PIANO.hasta, tocarReferencia);
  requestAnimationFrame(cuadro);
  try {
    const datos = await api.estado();
    estado.cuerdas = datos.guitarra;
    estado.clavijas = crearClavijas($("#clavijas"), datos.guitarra, tocarReferencia);
    $(".referencia").textContent = `La4 = ${numero(datos.la4, 0)} Hz`;
    pintarBanco(datos.ejemplos);
  } catch (error) {
    mensaje(error.message, true);
  }
}

iniciar();
