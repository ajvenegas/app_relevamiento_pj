// ====================================================================
// GESTIÓN DE RECORRIDO POR CALLES (Solo para usuario Básica)
// ====================================================================

let callesSeleccionadas = []; // Elementos: { nombre: string, paridad: 'ambas' | 'pares' | 'impares' }
let recorridoOrdenAsc = true;
let afiliadosRecorridoActuales = []; // Caché de los afiliados actualmente mostrados para exportación Excel

/**
 * Inicializa la pestaña de recorrido al entrar.
 */
function initRecorrido() {
    const input = document.getElementById('recorridoInput');
    if (input) input.value = '';
    const dropdown = document.getElementById('recorridoDropdown');
    if (dropdown) dropdown.style.display = 'none';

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

    // Busca la calle y el número final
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
 * Selecciona una calle del menú desplegable de sugerencias.
 */
function seleccionarCalleSugerida(calle) {
    const input = document.getElementById('recorridoInput');
    if (input) input.value = calle;
    const dropdown = document.getElementById('recorridoDropdown');
    if (dropdown) dropdown.style.display = 'none';
    agregarCalle(calle);
}

/**
 * Permite agregar la calle al presionar la tecla Enter.
 */
function handleRecorridoKey(e) {
    if (e.key === 'Enter') {
        e.preventDefault();
        agregarCalleDesdeInput();
    }
}

/**
 * Agrega la calle escrita en el input de búsqueda.
 */
function agregarCalleDesdeInput() {
    const input = document.getElementById('recorridoInput');
    const dropdown = document.getElementById('recorridoDropdown');
    if (!input) return;

    const q = input.value.trim().toUpperCase();
    if (!q) return;

    if (dropdown) dropdown.style.display = 'none';

    const todasCalles = obtenerCallesDisponibles();
    // Búsqueda exacta primero, luego parcial, o el texto ingresado
    const coincidenciaExacta = todasCalles.find(c => c === q);
    const calleAAgregar = coincidenciaExacta || todasCalles.find(c => c.includes(q)) || q;

    agregarCalle(calleAAgregar);
}

/**
 * Agrega una calle al conjunto de calles seleccionadas.
 */
function agregarCalle(nombreCalle) {
    const paridadSelect = document.getElementById('recorridoParidadInput');
    const paridad = paridadSelect ? paridadSelect.value : 'ambas';

    const index = callesSeleccionadas.findIndex(c => c.nombre === nombreCalle);
    if (index >= 0) {
        // Si ya estaba agregada, actualizamos su paridad
        callesSeleccionadas[index].paridad = paridad;
    } else {
        callesSeleccionadas.push({
            nombre: nombreCalle,
            paridad: paridad
        });
    }

    // Limpiamos el buscador para que pueda seguir buscando más calles
    const input = document.getElementById('recorridoInput');
    if (input) {
        input.value = '';
        input.focus();
    }

    renderRecorrido();
}

/**
 * Quita una calle de la lista de seleccionadas.
 */
function eliminarCalle(nombreCalle) {
    callesSeleccionadas = callesSeleccionadas.filter(c => c.nombre !== nombreCalle);
    renderRecorrido();
}

/**
 * Cambia la paridad (ambas/pares/impares) de una calle ya seleccionada.
 */
function cambiarParidadCalle(nombreCalle, nuevaParidad) {
    const item = callesSeleccionadas.find(c => c.nombre === nombreCalle);
    if (item) {
        item.paridad = nuevaParidad;
        renderRecorrido();
    }
}

/**
 * Vacía la lista de calles seleccionadas.
 */
function limpiarTodasLasCalles() {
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
 * Renderiza los chips interactivos de las calles agregadas.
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
    chipsList.innerHTML = callesSeleccionadas.map(c => `
        <div style="display:inline-flex; align-items:center; gap:8px; padding:6px 12px; background:white; border:1px solid var(--celeste-light); border-radius:20px; box-shadow:0 1px 4px rgba(0,119,182,0.08); font-size:0.85rem;">
            <span style="font-weight:700; color:var(--celeste-dark);">${c.nombre}</span>
            <select onchange="cambiarParidadCalle('${c.nombre.replace(/'/g, "\\'")}', this.value)"
                    style="padding:2px 8px; font-size:0.75rem; border-radius:10px; border:1px solid var(--gray-300); background:var(--gray-50); cursor:pointer; color:var(--gray-700);">
                <option value="ambas" ${c.paridad === 'ambas' ? 'selected' : ''}>Ambas alturas</option>
                <option value="pares" ${c.paridad === 'pares' ? 'selected' : ''}>Solo Pares</option>
                <option value="impares" ${c.paridad === 'impares' ? 'selected' : ''}>Solo Impares</option>
            </select>
            <button type="button" onclick="eliminarCalle('${c.nombre.replace(/'/g, "\\'")}')"
                    style="background:none; border:none; color:var(--danger); cursor:pointer; font-weight:bold; font-size:0.95rem; padding:0 2px; line-height:1;"
                    title="Quitar calle">✕</button>
        </div>
    `).join('');
}

/**
 * Filtra el padrón según las calles y paridades elegidas, y genera la vista.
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

    // Mapa de calles y sus paridades
    const mapCalles = new Map(callesSeleccionadas.map(c => [c.nombre, c.paridad]));

    // Filtrar afiliados del padrón que pertenezcan a alguna de las calles
    const padronTotal = (typeof PADRON !== 'undefined' && Array.isArray(PADRON)) ? PADRON : [];

    const afiliadosFiltrados = padronTotal.filter(a => {
        const { calle, numero } = parsearDomicilio(a.domicilio);
        if (!mapCalles.has(calle)) return false;

        const paridad = mapCalles.get(calle);
        if (paridad === 'pares') {
            if (numero <= 0 || numero % 2 !== 0) return false;
        } else if (paridad === 'impares') {
            if (numero <= 0 || numero % 2 === 0) return false;
        }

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
        const cantCalles = callesSeleccionadas.length;
        const textoCalles = `${cantCalles} calle${cantCalles !== 1 ? 's' : ''}`;
        contador.textContent = afiliadosFiltrados.length
            ? `📍 ${afiliadosFiltrados.length} afiliado${afiliadosFiltrados.length !== 1 ? 's' : ''} en ${textoCalles}`
            : `No se encontraron afiliados en ${textoCalles} con los filtros seleccionados.`;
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
                    return `
                        <div onclick="openModal(${a.id})"
                             style="display:flex; align-items:center; justify-content:space-between; gap:10px; padding:8px 10px; background:var(--gray-50); border:1px solid var(--gray-200); border-radius:6px; cursor:pointer; transition:all 0.15s;"
                             onmouseover="this.style.background='var(--celeste-xpale)'; this.style.borderColor='var(--celeste)'"
                             onmouseout="this.style.background='var(--gray-50)'; this.style.borderColor='var(--gray-200)'">
                            <div style="display:flex; align-items:center; gap:10px; flex:1; min-width:0;">
                                <div style="width:32px; height:32px; border-radius:50%; background:var(--celeste-pale); color:var(--celeste-dark); display:flex; align-items:center; justify-content:center; font-weight:700; font-size:0.85rem; flex-shrink:0;">
                                    ${(a.apellido || '?').charAt(0)}
                                </div>
                                <div style="flex:1; min-width:0;">
                                    <div style="font-weight:600; font-size:0.88rem; color:var(--gray-900); white-space:nowrap; overflow:hidden; text-overflow:ellipsis;">
                                        ${a.apellido}, ${a.nombre}
                                    </div>
                                    <div style="font-size:0.76rem; color:var(--gray-600); display:flex; gap:8px; flex-wrap:wrap;">
                                        <span>DNI: <strong>${a.dni}</strong></span>
                                        ${a.pisoDpto && a.pisoDpto !== '—' ? `<span>· ${a.pisoDpto}</span>` : ''}
                                        ${a.circuito && a.circuito !== '—' ? `<span>· Circuito ${a.circuito}</span>` : ''}
                                        ${a.telefono && a.telefono !== '—' ? `<span>· 📞 ${a.telefono}</span>` : ''}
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
            "Resultado Contacto": a.tipoContacto || '',
            "Último Contacto": a.ultimoContacto || '',
            "Operador": a.operador || '',
            "Organización": a.organizacion || '',
            "Observaciones": a.observaciones || ''
        };
    });

    const ws = XLSX.utils.json_to_sheet(rows);
    const wb = XLSX.utils.book_new();
    XLSX.utils.book_append_sheet(wb, ws, "Recorrido");

    const ahora = new Date();
    const fechaStr = `${ahora.getFullYear()}${String(ahora.getMonth() + 1).padStart(2, '0')}${String(ahora.getDate()).padStart(2, '0')}_${String(ahora.getHours()).padStart(2, '0')}${String(ahora.getMinutes()).padStart(2, '0')}`;

    XLSX.writeFile(wb, `recorrido_calles_${fechaStr}.xlsx`);
}