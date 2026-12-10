# Documentos de referencia del doctorado

Este directorio está pensado para referencias externas, bibliografía y materiales auxiliares que no forman parte del desarrollo activo del simulador.

## Uso

- artículos relevantes
- informes de laboratorio
- notas de investigación
- documentación técnica de terceros
- bibliografía útil para el estado del arte

## Rastreo automatizado

`scripts/fetch_papers.py` recupera candidatos de Crossref por bloques del modelo.
El catalogo inicial es `catalog.json`; los informes y fichas pendientes se
publican como artefactos de GitHub Actions, sin commits automaticos.
La configuracion, los limites y el procedimiento de revision estan en
`scripts/README.md`. Solo las referencias revisadas deben fundamentar decisiones
en `references/notes/` y `docs/TRACEABILITY_MAP.md`.

## Referencias cargadas

- `docs/metodos-de-simulacion-y-modelado-ed-digital-9788436271324-8436271327_compress.pdf`
  - Rol: texto base de métodos de simulación y modelado para soporte teórico y metodológico del doctorado.
  - Estado: referencia documental (no código operativo).
