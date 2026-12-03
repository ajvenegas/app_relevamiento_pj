// ====================================================================
// GESTIÓN DE RECORRIDO POR CALLES (Solo para usuario Básica)
// ====================================================================

let callesSeleccionadas = []; // Elementos: { id: number, nombre: string, desde: number | null, hasta: number | null, paridad: 'ambas' | 'pares' | 'impares' }
let proximoTramoId = 1;
let recorridoOrdenAsc = true;
let afiliadosRecorridoActuales = []; // Caché de los afiliados actualmente mostrados para exportación Excel

/**
 * Muestra un aviso o mensaje de validación en la sección de recorrido.
 */
function mostrarMensajeRecorrido(mensaje) {
    const msgEl = document.getElementById('recorridoErrorMsg');
    if (!msgEl) return;
    msgEl.textContent = mensaje;
    msgEl.style.display = 'block';
}

/**
 * Oculta el aviso de validación en la sección de recorrido.
 */
function ocultarMensajeRecorrido() {
    const msgEl = document.getElementById('recorridoErrorMsg');
    if (msgEl) {
        msgEl.textContent = '';
        msgEl.style.display = 'none';
    }
}

/**
 * Inicializa la pestaña de recorrido al entrar.
 */
function initRecorrido() {
    const input = document.getElementById('recorridoInput');
    if (input) input.value = '';
    const dropdown = document.getElementById('recorridoDropdown');
    if (dropdown) dropdown.style.display = 'none';
    ocultarMensajeRecorrido();

    renderRecorrido();
}

/**
 * Cierra el dropdown si el usuario hace clic fuera de él.
 */
document.addEventListener('click', (e) => {
    const input = document.getElementById('recorridoInput');
    const dropdown = document.getElementById('recorridoDropdown');
    if (input && dropdown) {
        if (!input.contains(e.target) && !dropdown.contains(e.target)) {
            dropdown.style.display = 'none';
        }
    }
});

/**
 * Parsea el domicilio separando la calle y el número de puerta (altura).
 * Ejemplos:
 * "DEFENSA 1561" -> { calle: "DEFENSA", numero: 1561 }
 * "SAN JUAN AV 434" -> { calle: "SAN JUAN AV", numero: 434 }
 * "BARRIO GUEMES S/N" -> { calle: "BARRIO GUEMES", numero: 0 }
 */
function parsearDomicilio(domicilio) {
    if (!domicilio) return { calle: '', numero: 0 };
    const d = String(domicilio).trim().toUpperCase();

    // Busca primero la calle y el número de altura al final (soporta calles con números como "25 DE MAYO 460" o "11 DE MAYO DE 1974 542")
    const matchFinal = d.match(/^(.*)\s+(\d+)$/);
    if (matchFinal) {
        return {
            calle: matchFinal[1].trim(),
            numero: parseInt(matchFinal[2], 10)
        };
    }

    // Fallback por si hubiera texto adicional tras la altura
    const match = d.match(/^(.*?)\s+(\d+)(?:\s+.*)?$/);
    if (match) {
        return {
            calle: match[1].trim(),
            numero: parseInt(match[2], 10)
        };
    }

    return {
        calle: d.replace(/\s+S\/N.*$/i, '').trim(),
        numero: 0
    };
}

/**
 * Obtiene la lista única de calles presentes en el padrón del usuario actual.
 */
function obtenerCallesDisponibles() {
    if (typeof PADRON === 'undefined' || !Array.isArray(PADRON) || !PADRON.length) {
        return [];
    }
    const callesSet = new Set();
    PADRON.forEach(a => {
        const { calle } = parsearDomicilio(a.domicilio);
        if (calle && calle.length > 1) {
            callesSet.add(calle);
        }
    });
    return Array.from(callesSet).sort((a, b) => a.localeCompare(b, 'es'));
}

/**
 * Busca coincidencias de calles a medida que el usuario escribe.
 */
function buscarCalleRecorrido() {
    ocultarMensajeRecorrido();
    const input = document.getElementById('recorridoInput');
    const dropdown = document.getElementById('recorridoDropdown');
    if (!input || !dropdown) return;

    const q = input.value.trim().toUpperCase();
    if (q.length < 2) {
        dropdown.style.display = 'none';
        return;
    }

    const todasCalles = obtenerCallesDisponibles();
    const matches = todasCalles.filter(c => c.includes(q));

    if (!matches.length) {
        dropdown.innerHTML = '<div style="padding:10px 14px; color:var(--gray-400); font-size:0.85rem;">No se encontraron calles con ese nombre</div>';
        dropdown.style.display = 'block';
        return;
    }

    // Limitamos a 30 resultados para mantener fluidez
    dropdown.innerHTML = matches.slice(0, 30).map(c => `
        <div onclick="seleccionarCalleSugerida('${c.replace(/'/g, "\\'")}')"
             style="padding:10px 14px; cursor:pointer; font-size:0.9rem; border-bottom:1px solid var(--gray-100); transition:background 0.15s;"
             onmouseover="this.style.background='var(--celeste-xpale)'"
             onmouseout="this.style.background='white'">
            <strong>${c}</strong>
        </div>
    `).join('');
    dropdown.style.display = 'block';
}

/**
 * Selecciona una calle del menú desplegable de sugerencias y permite completar el rango antes de agregarla.
 */
function seleccionarCalleSugerida(calle) {
    ocultarMensajeRecorrido();
    const input = document.getElementById('recorridoInput');
    if (input) input.value = calle;
    const dropdown = document.getElementById('recorridoDropdown');
    if (dropdown) dropdown.style.display = 'none';

    const desdeInput = document.getElementById('recorridoDesdeInput');
    if (desdeInput) {
        desdeInput.focus();
    }
}

/**
 * Permite agregar la calle al presionar la tecla Enter o cerrar sugerencias con Escape.
 */
function handleRecorridoKey(e) {
    if (e.key === 'Enter') {
        e.preventDefault();
        agregarCalleDesdeInput();
    } else if (e.key === 'Escape') {
        const dropdown = document.getElementById('recorridoDropdown');
        if (dropdown) dropdown.style.display = 'none';
    }
}

/**
 * Lee y valida los inputs de altura Desde y Hasta.
 */
function leerRangoInputs() {
    const desdeEl = document.getElementById('recorridoDesdeInput');
    const hastaEl = document.getElementById('recorridoHastaInput');

    const rawDesde = desdeEl ? desdeEl.value.trim() : '';
    const rawHasta = hastaEl ? hastaEl.value.trim() : '';

    if (rawDesde !== '' && !/^\d+$/.test(rawDesde)) {
        return { desde: null, hasta: null, error: '⚠️ Ingresá una altura inicial válida (número entero mayor o igual a 0).' };
    }
    if (rawHasta !== '' && !/^\d+$/.test(rawHasta)) {
        return { desde: null, hasta: null, error: '⚠️ Ingresá una altura final válida (número entero mayor o igual a 0).' };
    }

    let desde = rawDesde !== '' ? parseInt(rawDesde, 10) : null;
    let hasta = rawHasta !== '' ? parseInt(rawHasta, 10) : null;

    // Si el usuario ingresó Desde mayor que Hasta (ej: 1200 y 800), invertimos automáticamente
    if (desde !== null && hasta !== null && desde > hasta) {
        const temp = desde;
        desde = hasta;
        hasta = temp;
    }

    return { desde, hasta, error: null };
}

/**
 * Formatea un rango de alturas de forma legible para mostrar en chips y avisos.
 */
function formatearTextoRango(desde, hasta) {
    if (desde !== null && hasta !== null) {
        return desde === hasta ? `Altura ${desde}` : `${desde} – ${hasta}`;
    }
    if (desde !== null) return `Desde ${desde}`;
    if (hasta !== null) return `Hasta ${hasta}`;
    return 'Toda la calle';
}

/**
 * Agrega la calle escrita en el input de búsqueda.
 */
function agregarCalleDesdeInput() {
    const input = document.getElementById('recorridoInput');
    const dropdown = document.getElementById('recorridoDropdown');
    if (!input) return;

    const q = input.value.trim().toUpperCase();
    if (!q) {
        mostrarMensajeRecorrido('⚠️ Escribí el nombre de una calle antes de agregarla al recorrido.');
        input.focus();
        return;
    }

    if (dropdown) dropdown.style.display = 'none';

    const todasCalles = obtenerCallesDisponibles();
    // Búsqueda exacta primero, luego parcial, o el texto ingresado
    const coincidenciaExacta = todasCalles.find(c => c === q);
    const calleAAgregar = coincidenciaExacta || todasCalles.find(c => c.includes(q)) || q;

    agregarCalle(calleAAgregar);
}

/**
 * Agrega una calle o tramo al conjunto de calles seleccionadas.
 * Permite repetir la misma calle siempre y cuando el rango de alturas buscado sea distinto.
 */
function agregarCalle(nombreCalle) {
    const { desde, hasta, error } = leerRangoInputs();
    if (error) {
        mostrarMensajeRecorrido(error);
        return;
    }

    const paridadSelect = document.getElementById('recorridoParidadInput');
    const paridad = paridadSelect ? paridadSelect.value : 'ambas';

    // Verificamos si ya existe exactamente la misma calle con el mismo rango
    const mismoTramoExistente = callesSeleccionadas.find(
        c => c.nombre === nombreCalle && c.desde === desde && c.hasta === hasta
    );

    if (mismoTramoExistente) {
        const descRango = (desde === null && hasta === null)
            ? 'todas las alturas'
            : `el rango ${formatearTextoRango(desde, hasta)}`;
        mostrarMensajeRecorrido(
            `⚠️ Ya agregaste ${nombreCalle} con ${descRango}. Para volver a agregar la misma calle, indicá un rango de alturas distinto.`
        );
        const desdeEl = document.getElementById('recorridoDesdeInput');
        if (desdeEl) desdeEl.focus();
        return;
    }

    ocultarMensajeRecorrido();

    callesSeleccionadas.push({
        id: proximoTramoId++,
        nombre: nombreCalle,
        desde: desde,
        hasta: hasta,
        paridad: paridad
    });

    // Limpiamos el buscador y el rango para que pueda seguir buscando más calles o tramos
    const input = document.getElementById('recorridoInput');
    const desdeEl = document.getElementById('recorridoDesdeInput');
    const hastaEl = document.getElementById('recorridoHastaInput');
    if (desdeEl) desdeEl.value = '';
    if (hastaEl) hastaEl.value = '';
    if (input) {
        input.value = '';
        input.focus();
    }

    renderRecorrido();
}

/**
 * Quita una calle o tramo de la lista de seleccionadas según su ID.
 */
function eliminarCalle(tramoId) {
    ocultarMensajeRecorrido();
    callesSeleccionadas = callesSeleccionadas.filter(c => c.id !== tramoId);
    renderRecorrido();
}

/**
 * Cambia la paridad (ambas/pares/impares) de un tramo ya seleccionado.
 */
function cambiarParidadCalle(tramoId, nuevaParidad) {
    const item = callesSeleccionadas.find(c => c.id === tramoId);
    if (item) {
        item.paridad = nuevaParidad;
        renderRecorrido();
    }
}

/**
 * Vacía la lista de calles seleccionadas.
 */
function limpiarTodasLasCalles() {
    ocultarMensajeRecorrido();
    callesSeleccionadas = [];
    renderRecorrido();
}

/**
 * Alterna el orden de numeración (ascendente / descendente).
 */
function toggleOrdenRecorrido() {
    recorridoOrdenAsc = !recorridoOrdenAsc;
    const icon = document.getElementById('recorridoOrdenIcon');
    if (icon) icon.textContent = recorridoOrdenAsc ? '↑' : '↓';
    renderRecorrido();
}

/**
 * Evalúa si una altura de domicilio cumple con el rango y la paridad de un tramo.
 */
function cumpleTramo(numero, tramo) {
    const tieneRango = tramo.desde !== null || tramo.hasta !== null;
    if (tieneRango) {
        if (numero <= 0 && tramo.desde !== 0) return false;
        if (tramo.desde !== null && numero < tramo.desde) return false;
        if (tramo.hasta !== null && numero > tramo.hasta) return false;
    }

    if (tramo.paridad === 'pares') {
        if (numero <= 0 || numero % 2 !== 0) return false;
    } else if (tramo.paridad === 'impares') {
        if (numero <= 0 || numero % 2 === 0) return false;
    }

    return true;
}

/**
 * Renderiza los chips interactivos de las calles / tramos agregados.
 */
function renderChipsCalles() {
    const container = document.getElementById('recorridoCallesSeleccionadasContainer');
    const chipsList = document.getElementById('recorridoChipsList');
    if (!container || !chipsList) return;

    if (!callesSeleccionadas.length) {
        container.style.display = 'none';
        chipsList.innerHTML = '';
        return;
    }

    container.style.display = 'block';
    chipsList.innerHTML = callesSeleccionadas.map(c => {
        const tieneRango = c.desde !== null || c.hasta !== null;
        const estiloRango = tieneRango
            ? 'background:var(--celeste-pale); color:var(--celeste-dark); font-weight:700;'
            : 'background:var(--gray-100); color:var(--gray-600); font-weight:600;';
        return `
        <div style="display:inline-flex; align-items:center; gap:8px; padding:6px 12px; background:white; border:1px solid var(--celeste-light); border-radius:20px; box-shadow:0 1px 4px rgba(0,119,182,0.08); font-size:0.85rem; flex-wrap:wrap;">
            <span style="font-weight:700; color:var(--celeste-dark);">${c.nombre}</span>
            <span style="padding:2px 8px; border-radius:10px; font-size:0.75rem; ${estiloRango}">
                ${formatearTextoRango(c.desde, c.hasta)}
            </span>
            <select onchange="cambiarParidadCalle(${c.id}, this.value)"
                    style="padding:2px 8px; font-size:0.75rem; border-radius:10px; border:1px solid var(--gray-300); background:var(--gray-50); cursor:pointer; color:var(--gray-700);">
                <option value="ambas" ${c.paridad === 'ambas' ? 'selected' : ''}>Pares e Impares</option>
                <option value="pares" ${c.paridad === 'pares' ? 'selected' : ''}>Solo Pares</option>
                <option value="impares" ${c.paridad === 'impares' ? 'selected' : ''}>Solo Impares</option>
            </select>
            <button type="button" onclick="eliminarCalle(${c.id})"
                    style="background:none; border:none; color:var(--danger); cursor:pointer; font-weight:bold; font-size:0.95rem; padding:0 2px; line-height:1;"
                    title="Quitar tramo">✕</button>
        </div>
        `;
    }).join('');
}

/**
 * Filtra el padrón según las calles, rangos de alturas y paridades elegidas, y genera la vista.
 */
function renderRecorrido() {
    renderChipsCalles();

    const controles = document.getElementById('recorridoControles');
    const btnExcel = document.getElementById('recorridoBtnExcelContainer');
    const vacio = document.getElementById('recorridoVacio');
    const listaContainer = document.getElementById('recorridoLista');
    const contador = document.getElementById('recorridoContador');

    // Si no hay calles elegidas, mostramos pantalla inicial
    if (!callesSeleccionadas.length) {
        if (controles) controles.style.display = 'none';
        if (btnExcel) btnExcel.style.display = 'none';
        if (vacio) vacio.style.display = 'block';
        if (listaContainer) listaContainer.innerHTML = '';
        afiliadosRecorridoActuales = [];
        return;
    }

    if (vacio) vacio.style.display = 'none';

    // Capturar filtro de estado de contacto (todos, sin contactar, contactados)
    const filtroContactoEl = document.getElementById('recorridoFiltroContacto');
    const filtroContacto = filtroContactoEl ? filtroContactoEl.value : 'todos';

    // Agrupar tramos por nombre de calle (permite múltiples rangos para una misma calle)
    const tramosPorCalle = new Map();
    callesSeleccionadas.forEach(tramo => {
        if (!tramosPorCalle.has(tramo.nombre)) {
            tramosPorCalle.set(tramo.nombre, []);
        }
        tramosPorCalle.get(tramo.nombre).push(tramo);
    });

    // Filtrar afiliados del padrón que pertenezcan a alguno de los tramos configurados
    const padronTotal = (typeof PADRON !== 'undefined' && Array.isArray(PADRON)) ? PADRON : [];

    const afiliadosFiltrados = padronTotal.filter(a => {
        const { calle, numero } = parsearDomicilio(a.domicilio);
        const tramos = tramosPorCalle.get(calle);
        if (!tramos || !tramos.some(t => cumpleTramo(numero, t))) return false;

        // Filtro opcional de contacto
        const tieneContacto = Boolean(a.tipoContacto && a.tipoContacto !== '—' && a.tipoContacto.trim() !== '');
        if (filtroContacto === 'sin_contacto' && tieneContacto) return false;
        if (filtroContacto === 'contactados' && !tieneContacto) return false;

        return true;
    });

    // Ordenamiento por calle y altura
    afiliadosFiltrados.sort((a, b) => {
        const domA = parsearDomicilio(a.domicilio);
        const domB = parsearDomicilio(b.domicilio);

        const compCalle = domA.calle.localeCompare(domB.calle, 'es');
        if (compCalle !== 0) return compCalle;

        return recorridoOrdenAsc ? domA.numero - domB.numero : domB.numero - domA.numero;
    });

    afiliadosRecorridoActuales = afiliadosFiltrados;

    // Mostrar barra de controles y botón de Excel
    if (controles) controles.style.display = 'flex';
    if (btnExcel) btnExcel.style.display = afiliadosFiltrados.length ? 'block' : 'none';

    if (contador) {
        const cantTramos = callesSeleccionadas.length;
        const cantCallesUnicas = tramosPorCalle.size;
        const textoSeleccion = cantTramos === cantCallesUnicas
            ? `${cantCallesUnicas} calle${cantCallesUnicas !== 1 ? 's' : ''}`
            : `${cantTramos} tramos (${cantCallesUnicas} calle${cantCallesUnicas !== 1 ? 's' : ''})`;
        contador.textContent = afiliadosFiltrados.length
            ? `📍 ${afiliadosFiltrados.length} afiliado${afiliadosFiltrados.length !== 1 ? 's' : ''} en ${textoSeleccion}`
            : `No se encontraron afiliados en ${textoSeleccion} con los filtros seleccionados.`;
    }

    if (!afiliadosFiltrados.length) {
        listaContainer.innerHTML = `
            <div style="text-align:center; padding:32px; color:var(--gray-500); background:white; border-radius:var(--radius-sm); border:1px dashed var(--gray-300);">
                🔍 No hay afiliados para mostrar en las calles seleccionadas con el filtro actual.
            </div>
        `;
        return;
    }

    // Agrupación por calle y altura
    const porCalleYNumero = {};
    afiliadosFiltrados.forEach(a => {
        const { calle, numero } = parsearDomicilio(a.domicilio);
        const key = `${calle}___${numero}`;
        if (!porCalleYNumero[key]) {
            porCalleYNumero[key] = { calle, numero, items: [] };
        }
        porCalleYNumero[key].items.push(a);
    });

    const grupos = Object.values(porCalleYNumero);

    const html = grupos.map(g => `
        <div style="margin-bottom:12px; background:white; border:1px solid var(--gray-200); border-radius:var(--radius-sm); padding:10px 14px; box-shadow:0 1px 3px rgba(0,0,0,0.04);">
            <div style="font-size:0.8rem; font-weight:700; color:var(--celeste-dark); text-transform:uppercase; letter-spacing:0.04em; margin-bottom:8px; display:flex; justify-content:space-between; align-items:center;">
                <span>📍 ${g.calle} ${g.numero > 0 ? g.numero : 'S/N'}</span>
                <span class="badge ${g.numero > 0 ? (g.numero % 2 === 0 ? 'badge-blue' : 'badge-purple') : 'badge-gray'}">
                    ${g.numero > 0 ? (g.numero % 2 === 0 ? 'Par' : 'Impar') : 'S/N'} · ${g.items.length} persona${g.items.length !== 1 ? 's' : ''}
                </span>
            </div>
            <div style="display:flex; flex-direction:column; gap:6px;">
                ${g.items.map(a => {
                    const contactado = a.tipoContacto && a.tipoContacto !== '—' && a.tipoContacto.trim() !== '';
                    const badgeClass = contactado ? 'badge-green' : 'badge-yellow';
                    const badgeText = contactado ? a.tipoContacto : 'Sin contacto';
                    const esInactiva = a.activo === false;
                    const bgBase = esInactiva ? '#FEF2F2' : 'var(--gray-50)';
                    const borderBase = esInactiva ? '#FCA5A5' : 'var(--gray-200)';
                    const badgeInactiva = esInactiva ? '<span class="badge-inactiva-row">Inactiva</span>' : '';
                    return `
                        <div onclick="openModal(${a.id})"
                             style="display:flex; align-items:center; justify-content:space-between; gap:10px; padding:8px 10px; background:${bgBase}; border:1px solid ${borderBase}; border-radius:6px; cursor:pointer; transition:all 0.15s;"
                             onmouseover="this.style.background='${esInactiva ? '#FEE2E2' : 'var(--celeste-xpale)'}'; this.style.borderColor='${esInactiva ? '#EF4444' : 'var(--celeste)'}'"
                             onmouseout="this.style.background='${bgBase}'; this.style.borderColor='${borderBase}'">
                            <div style="display:flex; align-items:center; gap:10px; flex:1; min-width:0;">
                                <div style="width:32px; height:32px; border-radius:50%; background:${esInactiva ? '#FEE2E2' : 'var(--celeste-pale)'}; color:${esInactiva ? '#B91C1C' : 'var(--celeste-dark)'}; display:flex; align-items:center; justify-content:center; font-weight:700; font-size:0.85rem; flex-shrink:0;">
                                    ${(a.apellido || '?').charAt(0)}
                                </div>
                                <div style="flex:1; min-width:0;">
                                    <div style="font-weight:600; font-size:0.88rem; color:var(--gray-900); white-space:nowrap; overflow:hidden; text-overflow:ellipsis;">
                                        ${a.apellido}, ${a.nombre}${badgeInactiva}
                                    </div>
                                    <div style="font-size:0.76rem; color:var(--gray-600); display:flex; gap:8px; flex-wrap:wrap;">
                                        <span>DNI: <strong>${a.dni}</strong></span>
                                        ${a.pisoDpto && a.pisoDpto !== '—' ? `<span>· ${a.pisoDpto}</span>` : ''}
                                        ${a.circuito && a.circuito !== '—' ? `<span>· Circuito ${a.circuito}</span>` : ''}
                                        ${a.telefono && a.telefono !== '—' ? `<span>· 📞 ${a.telefono}</span>` : ''}
                                        ${a.organizacion ? `<span style="color:#6d28d9; font-weight:600;">· 🏛️ ${a.organizacion}</span>` : ''}
                                        ${a.referenciaGremial ? `<span style="color:#0369a1; font-weight:600;">· 🔧 ${a.referenciaGremial}</span>` : ''}
                                    </div>
                                </div>
                            </div>
                            <div style="display:flex; align-items:center; gap:8px; flex-shrink:0;">
                                <span class="badge ${badgeClass}" style="font-size:0.7rem;">${badgeText}</span>
                                <span style="color:var(--gray-400); font-size:1.1rem; line-height:1;">›</span>
                            </div>
                        </div>
                    `;
                }).join('')}
            </div>
        </div>
    `).join('');

    listaContainer.innerHTML = html;
}

/**
 * Descarga los afiliados actualmente listados en un archivo Excel (.xlsx).
 */
function descargarRecorridoXLSX() {
    if (!afiliadosRecorridoActuales || !afiliadosRecorridoActuales.length) {
        alert('No hay afiliados en el recorrido para descargar.');
        return;
    }

    if (typeof XLSX === 'undefined') {
        alert('La librería para exportar a Excel no está disponible.');
        return;
    }

    const rows = afiliadosRecorridoActuales.map(a => {
        const dom = parsearDomicilio(a.domicilio);
        return {
            "DNI": a.dni || '',
            "Apellido": a.apellido || '',
            "Nombre": a.nombre || '',
            "Calle": dom.calle || '',
            "Altura": dom.numero > 0 ? dom.numero : '',
            "Domicilio Completo": a.domicilio || '',
            "Piso / Dpto": a.pisoDpto || a.piso_dpto || '',
            "Código Postal": a.cp || '',
            "Circuito": a.circuito || '',
            "Barrio": a.barrio || '',
            "Comuna": a.comuna || '',
            "Teléfono": a.telefono || '',
            "Teléfono Alternativo": a.telalt || a.telefono_alternativo || '',
            "Mail": a.mail || '',
            "Género": a.genero || '',
            "Fecha Nacimiento": a.nacimiento || a.fecha_nacimiento || '',
            "Profesión": a.profesion || '',
            "Novedad": a.novedad || '',
            "Organización": a.organizacion || '',
            "Referencia Gremial": a.referenciaGremial || '',
            "Grupo": a.grupo || '',
            "Alianza": a.alianza || '',
            "Resultado Contacto": (a.tipoContacto && a.tipoContacto !== '—') ? a.tipoContacto : '',
            "Último Contacto": a.ultimoContacto || '',
            "Operador": (a.operador && a.operador !== '—') ? a.operador : '',
            "Observaciones": (a.observaciones && a.observaciones !== '—') ? a.observaciones : ''
        };
    });

    const ws = XLSX.utils.json_to_sheet(rows);
    const wb = XLSX.utils.book_new();
    XLSX.utils.book_append_sheet(wb, ws, "Recorrido");

    const ahora = new Date();
    const fechaStr = `${ahora.getFullYear()}${String(ahora.getMonth() + 1).padStart(2, '0')}${String(ahora.getDate()).padStart(2, '0')}_${String(ahora.getHours()).padStart(2, '0')}${String(ahora.getMinutes()).padStart(2, '0')}`;

    XLSX.writeFile(wb, `recorrido_calles_${fechaStr}.xlsx`);
}