# Rastreo de evidencia academica

El rastreador consulta la API publica de Crossref y prepara candidatos para la
revision bibliografica del modelo de capsula con masa movil axial. No demuestra
la hipotesis, no descarga textos completos y no extrae ecuaciones automaticamente.
OpenAlex y arXiv quedan como ampliaciones futuras, no como fuentes ya integradas.

## Ejecucion y configuracion

Requiere Python 3.12; usa solo su biblioteca estandar, sin instalar dependencias.

```bash
python -m unittest discover -s scripts/tests -v
python scripts/fetch_papers.py --output academic-results
```

Las seis consultas de `academic_queries.json` cubren hidrostatica, dinamica del
liquido, medicion de propiedades, masa interna, identificabilidad y Laplace.
Se pueden modificar sus terminos y limites. Por defecto se recuperan hasta dos
paginas de 25 resultados por consulta, ordenados por relevancia de Crossref.
Esta seleccion acotada no es una revision sistematica exhaustiva ni una garantia
de pertinencia. La disponibilidad de resumen, DOI y otros metadatos varia.

Opcionalmente configura la variable de repositorio `CROSSREF_MAILTO` con un
contacto para el acceso educado a la API. No la guardes en el codigo. Las
peticiones tienen timeout y reintentos acotados para fallos temporales.

## GitHub Actions

El workflow se ejecuta los domingos a las 00:00 UTC y admite ejecucion manual.
En pull requests solo ejecuta las pruebas sin acceso a Crossref. La programacion
solo se activa cuando el workflow llega a la rama por defecto; GitHub puede
retrasar ejecuciones programadas.

No escribe commits ni modifica notas humanas. Publica durante 30 dias un
artefacto con:

- `catalog.json`: referencias deduplicadas por DOI, con consultas de procedencia,
  fecha de primera recuperacion y estado de revision. Sin DOI se usa el titulo
  normalizado como aproximacion; revisar posibles colisiones entre ediciones.
- `novedades.md`: candidatos recuperados por bloque y fallos explicitos.
- `evidence-drafts/`: fichas nuevas con resumen disponible y campos pendientes.

La cache restaura el catalogo de ejecuciones exitosas para buscar novedades.
La primera ejecucion no limita por fecha de publicacion, permitiendo recuperar
trabajos antiguos. Las siguientes usan fecha de indexacion con 14 dias de
solapamiento. Una consulta nueva o modificada vuelve a buscar sin filtro temporal.
Si falla alguna consulta, se publica el resultado parcial, se falla el job y no
se guarda nueva cache ni se avanza la fecha incremental.

La cache puede expirar: en ese caso se repite la busqueda inicial acotada.
Para mantener evidencia duradera, revisa el artefacto y actualiza manualmente
`references/papers/catalog.json` y las notas aceptadas en `references/notes/`.
Para una ejecucion local incremental:

```bash
python scripts/fetch_papers.py \
  --catalog academic-results/catalog.json --output academic-results
```

## Revision orientada a la hipotesis

Para cada candidato, verificar el texto completo accesible legalmente y registrar
ecuacion o resultado con pagina/seccion, supuestos, parametros con unidades,
geometria, rango de validez, incertidumbre y evidencia contraria. No considerar
el resumen como verificacion de una ecuacion. Las fichas son propuestas, no citas
validadas; no se ejecuta contenido obtenido de las referencias.

Conectar cada evidencia aceptada con M(rho), C(rho, mu), K(rho) o la excitacion
axial del modelo en `doctorado_sim/`, siguiendo `docs/TRACEABILITY_MAP.md`.
La identificabilidad requiere sensibilidades independientes de las senales
realmente medidas, considerando ruido y parametros auxiliares inciertos.
El rango local no prueba unicidad global. La hipotesis se contrasta finalmente
con ensayos independientes de fluidos de referencia a temperatura controlada.
