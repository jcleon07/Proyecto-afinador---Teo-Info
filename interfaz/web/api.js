// Peticiones al servidor local (interfaz/servidor.py).

export class SinConexion extends Error {}

async function pedir(url, cuerpo) {
  let respuesta;
  try {
    respuesta = await fetch(url, cuerpo === undefined ? undefined : {
      method: "POST",
      body: cuerpo,
      headers: { "Content-Type": "application/octet-stream" },
    });
  } catch {
    throw new SinConexion("Se perdió la conexión con el afinador.");
  }
  const datos = await respuesta.json().catch(() => ({}));
  if (!respuesta.ok) throw new Error(datos.error || "Algo falló al leer la nota.");
  return datos;
}

export const estado = () => pedir("/api/estado");
export const tramo = (muestras, fs) => pedir(`/api/tramo?fs=${fs}`, muestras);
export const archivo = (blob) => pedir("/api/archivo", blob);
export const ejemplo = (id) => pedir(`/api/ejemplos/${id}`);
