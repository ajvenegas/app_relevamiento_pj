// Variable global para guardar los datos de la búsqueda actual
let dataMilitanteActual = null;
let listaBasicasBusqueda = [];
let basicasCargadas = false;
let basicaSeleccionadaId = null;
let basicaDropdownIndex = -1;
let basicasFiltradasActuales = [];
let basicaSearchInicializado = false;

function normalizarTextoBasica(texto) {
    return String(texto || '')
        .normalize('NFD')
        .replace(/[\u0300-\u036f]/g, '')
        .toLowerCase();
}

function escaparHtmlBasica(texto) {
    return String(texto || '')
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;')
        .replace(/'/g, '&#39;');
}

async function cargarListaBasicasBusqueda() {
    if (basicasCargadas && listaBasicasBusqueda.length > 0) {
        return listaBasicasBusqueda;
    }
    try {
        const res = await fetch('/basicas', {
            method: 'GET',
            credentials: 'same-origin',
            cache: 'no-store'
        });
        if (res.ok) {
            listaBasicasBusqueda = await res.json();
            basicasCargadas = true;
        }
    } catch (error) {
        console.error('Error cargando lista de básicas:', error);
    }
    return listaBasicasBusqueda;
}

function ocultarDropdownBasicas() {
    const dropdown = document.getElementById('milBasicaDropdown');
    if (dropdown) {
        dropdown.style.display = 'none';
        dropdown.innerHTML = '';
    }
    basicaDropdownIndex = -1;
    basicasFiltradasActuales = [];
}

function seleccionarBasicaSugerida(basica) {
    const inputNombre = document.getElementById('milBasicaNombre');
    const inputComuna = document.getElementById('milBasicaComuna');
    if (inputNombre) inputNombre.value = basica.nombre;
    if (inputComuna) inputComuna.value = basica.comuna;
    basicaSeleccionadaId = basica.id;
    ocultarDropdownBasicas();
}

function actualizarResaltadoDropdownBasicas() {
    const dropdown = document.getElementById('milBasicaDropdown');
    if (!dropdown) return;
    const items = dropdown.querySelectorAll('.search-result-item');
    items.forEach((item, idx) => {
        if (idx === basicaDropdownIndex) {
            item.classList.add('active');
            item.scrollIntoView({ block: 'nearest' });
        } else {
            item.classList.remove('active');
        }
    });
}

function renderDropdownBasicas(texto) {
    const dropdown = document.getElementById('milBasicaDropdown');
    if (!dropdown) return;

    const queryNorm = normalizarTextoBasica(texto).trim();
    if (!queryNorm) {
        ocultarDropdownBasicas();
        return;
    }

    const coincidencias = listaBasicasBusqueda.filter(b =>
        normalizarTextoBasica(b.nombre).includes(queryNorm)
    );
    basicasFiltradasActuales = coincidencias;
    basicaDropdownIndex = -1;

    if (coincidencias.length === 0) {
        dropdown.innerHTML = '<div class="search-results-empty">No se encontraron básicas que coincidan.</div>';
        dropdown.style.display = 'block';
        return;
    }

    dropdown.innerHTML = coincidencias.map((b, idx) => {
        const barrioMeta = b.barrio && b.barrio !== '-' ? ` · ${escaparHtmlBasica(b.barrio)}` : '';
        return `
            <div class="search-result-item" data-index="${idx}">
                <div class="name">${escaparHtmlBasica(b.nombre)}</div>
                <div class="meta">Comuna ${escaparHtmlBasica(b.comuna)}${barrioMeta}</div>
            </div>
        `;
    }).join('');

    dropdown.querySelectorAll('.search-result-item').forEach(item => {
        item.addEventListener('mousedown', (e) => {
            e.preventDefault();
            const idx = Number(item.getAttribute('data-index'));
            const basica = basicasFiltradasActuales[idx];
            if (basica) seleccionarBasicaSugerida(basica);
        });
    });

    dropdown.style.display = 'block';
}

function inicializarBuscadorBasicas() {
    if (basicaSearchInicializado) return;
    const inputNombre = document.getElementById('milBasicaNombre');
    const dropdown = document.getElementById('milBasicaDropdown');
    if (!inputNombre || !dropdown) return;

    basicaSearchInicializado = true;

    inputNombre.addEventListener('input', async () => {
        basicaSeleccionadaId = null;
        if (!basicasCargadas) {
            await cargarListaBasicasBusqueda();
        }
        renderDropdownBasicas(inputNombre.value);
    });

    inputNombre.addEventListener('focus', async () => {
        if (!basicasCargadas) {
            await cargarListaBasicasBusqueda();
        }
        if (inputNombre.value.trim()) {
            renderDropdownBasicas(inputNombre.value);
        }
    });

    inputNombre.addEventListener('keydown', (e) => {
        if (dropdown.style.display === 'none' || basicasFiltradasActuales.length === 0) {
            if (e.key === 'Escape') ocultarDropdownBasicas();
            return;
        }

        if (e.key === 'ArrowDown') {
            e.preventDefault();
            basicaDropdownIndex = (basicaDropdownIndex + 1) % basicasFiltradasActuales.length;
            actualizarResaltadoDropdownBasicas();
        } else if (e.key === 'ArrowUp') {
            e.preventDefault();
            basicaDropdownIndex = basicaDropdownIndex <= 0
                ? basicasFiltradasActuales.length - 1
                : basicaDropdownIndex - 1;
            actualizarResaltadoDropdownBasicas();
        } else if (e.key === 'Enter') {
            if (basicaDropdownIndex >= 0 && basicasFiltradasActuales[basicaDropdownIndex]) {
                e.preventDefault();
                seleccionarBasicaSugerida(basicasFiltradasActuales[basicaDropdownIndex]);
            }
        } else if (e.key === 'Escape') {
            e.preventDefault();
            ocultarDropdownBasicas();
        }
    });

    document.addEventListener('click', (e) => {
        if (!e.target.closest('#milBasicaNombre') && !e.target.closest('#milBasicaDropdown')) {
            ocultarDropdownBasicas();
        }
    });
}

document.addEventListener('DOMContentLoaded', () => {
    inicializarBuscadorBasicas();
});

async function buscarParaMilitante() {
    const dniInput = document.getElementById('milSearchDni');
    const dni = dniInput.value.trim();
    const errorDiv = document.getElementById('milSearchError');
    const resultCard = document.getElementById('milResultCard');
    const generalMsg = document.getElementById('milGeneralMsg');
    
    errorDiv.style.display = 'none';
    resultCard.style.display = 'none';
    if (generalMsg) generalMsg.textContent = '';
    
    // Feedback de carga
    const btnBuscar = document.getElementById('btnBuscarMilitante');
    const textoOriginal = btnBuscar.innerHTML;
    btnBuscar.innerHTML = '⏳...';
    btnBuscar.disabled = true;

    if (!dni) {
        errorDiv.textContent = '⚠️ Por favor, ingresá un DNI válido.';
        errorDiv.style.display = 'block';
        dniInput.focus();
        btnBuscar.innerHTML = textoOriginal;
        btnBuscar.disabled = false;
        return;
    }

    try {
        const res = await fetch('/consulta?dni=' + dni);
        const data = await res.json();

        if (!res.ok) {
            errorDiv.textContent = '❌  ' + (data.detail || 'Afiliado no encontrado.');
            errorDiv.style.display = 'block';
            return;
        }

        // Guardamos los datos para usarlos en el modal
        dataMilitanteActual = data;
        const a = data.afiliado;

        // 1. Mostrar siempre los datos del Padrón
        document.getElementById('milNombreResult').textContent = `${a.apellido}, ${a.nombre}`;
        document.getElementById('milDNI').textContent = a.dni;
        document.getElementById('milNacimiento').textContent = typeof formatearFecha === 'function' ? formatearFecha(a.fecha_nacimiento || a.nacimiento) : (a.fecha_nacimiento || a.nacimiento || '—');
        document.getElementById('milDomicilio').textContent = a.domicilio || '—';
        document.getElementById('milPisoDepto').textContent = a.piso_dpto || a.pisoDpto || '—';
        document.getElementById('milBarrio').textContent = a.barrio || '—';
        document.getElementById('milCircuito').textContent = `${a.circuito || '—'} — Comuna ${a.comuna || '—'}`;
        document.getElementById('milTelInfo').textContent = a.telefono || '—';
        document.getElementById('milMailInfo').textContent = a.mail || '—';
        const elOrg = document.getElementById('milOrgInfo');
        if (elOrg) elOrg.textContent = a.organizacion || '—';
        const elGremio = document.getElementById('milGremioInfo');
        if (elGremio) elGremio.textContent = a.referencia_gremial || '—';
        const elGrupo = document.getElementById('milGrupoInfo');
        if (elGrupo) elGrupo.textContent = a.grupo || '—';

        // 2. Estado del Badge
        const statusBadge = document.getElementById('milStatusBadge');
        const inactivaBadge = (a.activo === false)
            ? `<span style="background-color: #fee2e2; color: #b91c1c; border: 1px solid #fca5a5; padding: 5px 10px; border-radius: 4px; font-weight: 700; font-size: 0.82rem; margin-right: 6px;">⚠️ INACTIVA</span>`
            : '';
        if (data.es_militante) {
            statusBadge.innerHTML = `${inactivaBadge}<span style="background-color: #dcfce7; color: #166534; padding: 5px 10px; border-radius: 4px; font-weight: 600; font-size: 0.85rem;">✅ Militante en ${escaparHtmlBasica(data.basica.nombre)}</span>`;
        } else {
            statusBadge.innerHTML = `${inactivaBadge}<span style="background-color: #f3f4f6; color: #4b5563; padding: 5px 10px; border-radius: 4px; font-weight: 600; font-size: 0.85rem;">Solo Padrón</span>`;
        }

        resultCard.style.display = 'block';

    } catch (error) {
        console.error(error);
        errorDiv.textContent = '❌ Error de conexión con el servidor.';
        errorDiv.style.display = 'block';
    } finally {
        btnBuscar.innerHTML = textoOriginal;
        btnBuscar.disabled = false;
    }
}

async function abrirModalMilitante() {
    if (!dataMilitanteActual) return;

    inicializarBuscadorBasicas();
    cargarListaBasicasBusqueda();
    ocultarDropdownBasicas();

    const a = dataMilitanteActual.afiliado;
    
    // Llenar inputs con datos existentes
    if (dataMilitanteActual.es_militante) {
        document.getElementById('milBasicaNombre').value = dataMilitanteActual.basica.nombre;
        document.getElementById('milBasicaComuna').value = dataMilitanteActual.basica.comuna;
        basicaSeleccionadaId = dataMilitanteActual.basica.id || null;
    } else {
        document.getElementById('milBasicaNombre').value = '';
        document.getElementById('milBasicaComuna').value = '';
        basicaSeleccionadaId = null;
    }
    
    document.getElementById('milTelefono').value = a.telefono || '';
    document.getElementById('milTelefonoAlt').value = a.telefono_alternativo || a.telefono_alt || '';
    document.getElementById('milMail').value = a.mail || '';
    
    document.getElementById('milSaveError').style.display = 'none';
    
    // Abrir modal
    document.getElementById('modalMilitanteOverlay').classList.add('open');
}

function cerrarModalMilitante() {
    ocultarDropdownBasicas();
    document.getElementById('modalMilitanteOverlay').classList.remove('open');
}

function sincronizarMilitanteEnPadron(dataRespuesta) {
    if (typeof PADRON === 'undefined' || !Array.isArray(PADRON) || !dataRespuesta) return;
    const afResp = dataRespuesta.afiliado;
    const basicaResp = dataRespuesta.basica;
    if (!afResp) return;

    const actualizarRegistro = (registro) => {
        if (!registro) return;
        if (basicaResp) {
            registro.basicaMilitante = {
                id: basicaResp.id,
                nombre: basicaResp.nombre,
                comuna: basicaResp.comuna
            };
        }
        if (afResp.telefono !== undefined && afResp.telefono !== null) {
            registro.telefono = afResp.telefono || '—';
        }
        if (afResp.telefono_alternativo !== undefined && afResp.telefono_alternativo !== null) {
            registro.telalt = afResp.telefono_alternativo || '—';
        }
        if (afResp.mail !== undefined && afResp.mail !== null) {
            registro.mail = afResp.mail || '—';
        }
    };

    const enPadron = PADRON.find(x => x.id === afResp.id || String(x.dni) === String(afResp.dni));
    actualizarRegistro(enPadron);

    if (typeof filteredPadron !== 'undefined' && Array.isArray(filteredPadron)) {
        const enFiltrado = filteredPadron.find(x => x.id === afResp.id || String(x.dni) === String(afResp.dni));
        if (enFiltrado && enFiltrado !== enPadron) {
            actualizarRegistro(enFiltrado);
        }
    }

    if (typeof renderPadron === 'function') {
        renderPadron();
    }
}

async function guardarMilitante() {
    if (!dataMilitanteActual) return;

    const basicaNombreRaw = document.getElementById('milBasicaNombre').value;
    const basicaNombre = basicaNombreRaw.trim();
    const basicaComuna = document.getElementById('milBasicaComuna').value.trim();
    const errorDiv = document.getElementById('milSaveError');
    
    errorDiv.style.display = 'none';

    if (!basicaNombre || !basicaComuna) {
        errorDiv.textContent = '⚠️ El nombre y la comuna de la básica son obligatorios.';
        errorDiv.style.display = 'block';
        return;
    }

    const payload = {
        dni: dataMilitanteActual.afiliado.dni,
        basica_id: basicaSeleccionadaId,
        basica_nombre: basicaNombreRaw,
        basica_comuna: parseInt(basicaComuna, 10),
        telefono: document.getElementById('milTelefono').value.trim() || null,
        telefono_alt: document.getElementById('milTelefonoAlt').value.trim() || null,
        mail: document.getElementById('milMail').value.trim() || null
    };

    const btn = document.getElementById('btnGuardarMilitante');
    const originalText = btn.textContent;
    btn.textContent = '⏳ Guardando...';
    btn.disabled = true;

    try {
        const res = await fetch('/consulta', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        });
        
        const data = await res.json();
        
        if (res.ok) {
            sincronizarMilitanteEnPadron(data);
            cerrarModalMilitante();
            // Actualizar la búsqueda para reflejar los cambios visualmente
            await buscarParaMilitante();
            
            const generalMsg = document.getElementById('milGeneralMsg');
            generalMsg.textContent = '✅ ' + data.mensaje;
            generalMsg.style.color = '#16a34a';
        } else {
            errorDiv.textContent = '❌ ' + (data.detail || 'Error al guardar.');
            errorDiv.style.display = 'block';
        }
    } catch (error) {
        console.error(error);
        errorDiv.textContent = '❌ Error de conexión con el servidor.';
        errorDiv.style.display = 'block';
    } finally {
        btn.textContent = originalText;
        btn.disabled = false;
    }
}
