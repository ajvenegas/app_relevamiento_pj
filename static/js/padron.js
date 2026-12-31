function initPadronFilters() {

    const barrios = [...new Set(PADRON.map(a => a.barrio).filter(Boolean))].sort();
    const bEl = document.getElementById('filtBarrio');
    if (bEl) {
        bEl.innerHTML = '<option value="">Todos los barrios</option>';
        barrios.forEach(b => { const o = document.createElement('option'); o.value = b; o.textContent = b; bEl.appendChild(o); });
    }

    const circuitos = [...new Set(PADRON.map(a => a.circuito).filter(Boolean))].sort((a, b) => Number(a) - Number(b));
    const circEl = document.getElementById('filtCircuito');
    if (circEl) {
        circEl.innerHTML = '<option value="">Todos los circuitos</option>';
        circuitos.forEach(c => { const o = document.createElement('option'); o.value = c; o.textContent = 'Circuito ' + c; circEl.appendChild(o); });
    }

    const organizaciones = [...new Set(
        PADRON.map(a => a.organizacion || a.Organizacion)
              .filter(org => org && org !== '—')
    )].sort();

    const orgEl = document.getElementById('filtOrganizacion');
    if (orgEl) {
        orgEl.innerHTML = '<option value="">Todas las organizaciones</option>';
        organizaciones.forEach(org => { const o = document.createElement('option'); o.value = org; o.textContent = org; orgEl.appendChild(o); });
    }

    const anios = [...new Set(
        PADRON.map(a => {
            const m = (a.afiliacion || '').match(/(\d{4})$/);
            return m ? m[1] : null;
        }).filter(Boolean)
    )].sort((a, b) => Number(b) - Number(a));

    const anioEl = document.getElementById('filtAnioAfiliacion');
    if (anioEl) {
        anioEl.innerHTML = '<option value="">Todos los años</option>';
        anios.forEach(anio => { const o = document.createElement('option'); o.value = anio; o.textContent = anio; anioEl.appendChild(o); });
    }

    // Agregar organizaciones extra del padrón al selector del modal de seguimiento
    const mOrgSelect = document.getElementById('mOrganizacion');
    if (mOrgSelect) {
        const prevGroup = mOrgSelect.querySelector('optgroup[data-padron-extra="1"]');
        if (prevGroup) prevGroup.remove();
        const existingOrgs = new Set([...mOrgSelect.options].map(o => o.value || o.textContent));
        const extraOrgs = organizaciones.filter(org => !existingOrgs.has(org));
        if (extraOrgs.length > 0) {
            const optGroup = document.createElement('optgroup');
            optGroup.label = 'Otras del padrón';
            optGroup.setAttribute('data-padron-extra', '1');
            extraOrgs.forEach(org => {
                const o = document.createElement('option');
                o.value = org;
                o.textContent = org;
                optGroup.appendChild(o);
            });
            mOrgSelect.appendChild(optGroup);
        }
    }

    // Agregar referencias gremiales extra del padrón al selector del modal de seguimiento
    const mGremioSelect = document.getElementById('mReferenciaGremial');
    if (mGremioSelect) {
        const prevGroup = mGremioSelect.querySelector('optgroup[data-padron-extra="1"]');
        if (prevGroup) prevGroup.remove();
        const gremios = [...new Set(
            PADRON.map(a => a.referenciaGremial)
                  .filter(g => g && g !== '—')
        )].sort();
        const existingGremios = new Set([...mGremioSelect.options].map(o => o.value || o.textContent));
        const extraGremios = gremios.filter(g => !existingGremios.has(g));
        if (extraGremios.length > 0) {
            const optGroup = document.createElement('optgroup');
            optGroup.label = 'Otras del padrón';
            optGroup.setAttribute('data-padron-extra', '1');
            extraGremios.forEach(g => {
                const o = document.createElement('option');
                o.value = g;
                o.textContent = g;
                optGroup.appendChild(o);
            });
            mGremioSelect.appendChild(optGroup);
        }
    }

    actualizarBadgeFiltros();
}

function abrirModalFiltros() {
    const modal = document.getElementById('modalFiltros');
    if (modal) modal.classList.add('open');
}

function cerrarModalFiltros() {
    const modal = document.getElementById('modalFiltros');
    if (modal) modal.classList.remove('open');
}

function actualizarBadgeFiltros() {
    const ids = ['filtOrganizacion', 'filtBarrio', 'filtCircuito', 'filtContacto', 'filtAnioAfiliacion'];
    const activos = ids.reduce((acc, id) => {
        const el = document.getElementById(id);
        return acc + (el && el.value ? 1 : 0);
    }, 0);
    const badge = document.getElementById('filtrosActivosBadge');
    if (badge) {
        if (activos > 0) {
            badge.textContent = activos;
            badge.style.display = 'inline-block';
        } else {
            badge.style.display = 'none';
        }
    }
}

function filterPadron() {
    const search = document.getElementById('searchInput').value.toLowerCase().trim();
    const barrio = document.getElementById('filtBarrio').value;
    const circuito = document.getElementById('filtCircuito').value;
    const contacto = document.getElementById('filtContacto').value;
    const orgEl = document.getElementById('filtOrganizacion');
    const organizacion = orgEl ? orgEl.value : '';
    const anioEl = document.getElementById('filtAnioAfiliacion');
    const anioAfiliacion = anioEl ? anioEl.value : '';


    filteredPadron = PADRON.filter(a => {
    if (search) {
        const fullName = (a.apellido + ' ' + a.nombre).toLowerCase();
        if (!fullName.includes(search) && !String(a.dni || '').includes(search)) return false;
    }
    if (barrio && a.barrio !== barrio) return false;
    if (circuito && String(a.circuito) !== String(circuito)) return false;
    if (organizacion) {
        const aOrg = a.organizacion || a.Organizacion || '';
        if (aOrg !== organizacion) return false;
    }
    if (anioAfiliacion) {
        const matchAnio = (a.afiliacion || '').match(/(\d{4})$/);
        if (!matchAnio || matchAnio[1] !== anioAfiliacion) return false;
    }
    if (contacto === 'sin_contacto' && a.seguimientos.length > 0) return false;
    if (contacto && contacto !== 'sin_contacto') {
        if (!a.seguimientos.some(s => (s.resultado_contacto || s.tipo) === contacto)) return false;
    }
    return true;
    });
    actualizarBadgeFiltros();
    currentPage = 1;
    renderPadron();
}

function clearFilters() {
    document.getElementById('searchInput').value = '';
    document.getElementById('filtBarrio').value = '';
    document.getElementById('filtCircuito').value = '';
    document.getElementById('filtContacto').value = '';
    const orgEl = document.getElementById('filtOrganizacion');
    if (orgEl) orgEl.value = '';
    const anioEl = document.getElementById('filtAnioAfiliacion');
    if (anioEl) anioEl.value = '';

    actualizarBadgeFiltros();
    filteredPadron = [...PADRON];
    currentPage = 1;
    renderPadron();
}

async function renderPadron() {
    const total = filteredPadron.length;
    const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));
    if (currentPage > totalPages) currentPage = totalPages;
    const start = (currentPage - 1) * PAGE_SIZE;
    const end = Math.min(start + PAGE_SIZE, total);
    const slice = filteredPadron.slice(start, end);

    document.getElementById('padronInfo').textContent = total > 0
        ? `Mostrando ${start + 1}–${end} de ${total} afiliados`
        : 'Mostrando 0 de 0 afiliados';

const tipoBadge = {
        'Contactado – buena recepción': 'badge-green',
        'Contactado – mala recepción': 'badge-yellow',
        'No respondió – dejamos carta': 'badge-blue',
        'No respondió – no dejamos nada': 'badge-gray',
        'No vive más ahí / se mudó': 'badge-red',
        'Dirección incorrecta / no ubicado': 'badge-red',
        'Fallecido/a': 'badge-red', 
        'No está afiliado (según la persona)': 'badge-red',
        'Se desafilió / pidió baja': 'badge-red'
    };
    
    const tipoShort = {
        'Contactado – buena recepción': 'Buena rec.',
        'Contactado – mala recepción': 'Mala rec.',
        'No respondió – dejamos carta': 'Dejamos carta',
        'No respondió – no dejamos nada': 'No respondió',
        'No vive más ahí / se mudó': 'Se mudó',
        'Dirección incorrecta / no ubicado': 'Dir. incorrecta',
        'Fallecido/a': 'Fallecido',
        'No está afiliado (según la persona)': 'No afiliado',
        'Se desafilió / pidió baja': 'Baja'
    };

    let html = '';
    
    slice.forEach((a, index) => {
        try {
            const lastSeg = (a.seguimientos && a.seguimientos.length > 0) ? a.seguimientos[a.seguimientos.length - 1] : null;
            
            // Leemos resultado_contacto en lugar del viejo .tipo
            const resContacto = lastSeg ? (lastSeg.resultado_contacto || lastSeg.tipo) : null;
            
            const badge = resContacto 
                ? `<span class="badge ${tipoBadge[resContacto] || 'badge-gray'}">${tipoShort[resContacto] || resContacto}</span>` 
                : '<span class="badge badge-gray">Sin contacto</span>';
            const badgesAfiliacion = [];
            if (a.basicaMilitante && a.basicaMilitante.nombre) {
                const basNombre = a.basicaMilitante.nombre.trim();
                const basShort = basNombre.length > 18 ? basNombre.slice(0, 16) + '…' : basNombre;
                badgesAfiliacion.push(`<span class="badge badge-green" title="Militante en ${basNombre} (Comuna ${a.basicaMilitante.comuna})">⭐ ${basShort}</span>`);
            }
            if (a.organizacion && a.organizacion !== '—') {
                const orgShort = a.organizacion.length > 18 ? a.organizacion.slice(0, 16) + '…' : a.organizacion;
                badgesAfiliacion.push(`<span class="badge badge-purple" title="${a.organizacion}">${orgShort}</span>`);
            }
            if (a.referenciaGremial && a.referenciaGremial !== '—') {
                const gremShort = a.referenciaGremial.length > 14 ? a.referenciaGremial.slice(0, 12) + '…' : a.referenciaGremial;
                badgesAfiliacion.push(`<span class="badge badge-blue" title="Gremio: ${a.referenciaGremial}">${gremShort}</span>`);
            }
            const orgBadge = badgesAfiliacion.length > 0 ? badgesAfiliacion.join(' ') : '—';
            const esInactiva = a.activo === false;
            const rowClass = esInactiva ? ' class="row-inactiva"' : '';
            const badgeInactiva = esInactiva ? '<span class="badge-inactiva-row">Inactiva</span>' : '';
            const nombreCompleto = `${a.apellido}, ${a.nombre}`;
            html += `<tr${rowClass}>
            <td style="cursor:pointer; font-weight:600;" onclick="openModal(${a.id})" title="${nombreCompleto}${esInactiva ? ' (Inactiva)' : ''}">${nombreCompleto}${badgeInactiva}</td>
            <td title="${a.dni}">${a.dni}</td>
            <td style="font-size:0.8rem;" title="${a.domicilio}">${a.domicilio}</td>
            <td title="${a.pisoDpto}">${a.pisoDpto}</td>
            <td title="${a.barrio}">${a.barrio}</td>
            <td>${a.circuito}</td>
            <td>${badge}</td>
            <td>${orgBadge}</td>
            <td><button class="btn-icon" onclick="openModal(${a.id})" title="Registrar seguimiento">+</button></td>
        </tr>`;
        } catch (error) {
            console.error(`❌ Error dibujando al afiliado ${a.dni} en el índice ${index}:`, error);
            console.log("Datos que rompieron el código:", a);
        }
    });

    if (slice.length > 0 && slice.length < PAGE_SIZE) {
        const faltantes = PAGE_SIZE - slice.length;
        for (let i = 0; i < faltantes; i++) {
            html += '<tr class="padron-empty-row"><td colspan="9">&nbsp;</td></tr>';
        }
    }

    document.getElementById('padronBody').innerHTML = html || `<tr style="height:${PAGE_SIZE * 46}px;"><td colspan="9" style="height:${PAGE_SIZE * 46}px; text-align:center;"><div class="empty-state"><div class="icon">🔍</div><p>No se encontraron afiliados</p></div></td></tr>`;

    // Pagination con cantidad fija de botones (7 slots) para evitar desplazamientos horizontales
    let pages = '';
    const prev = `<button class="page-btn" onclick="goPage(${currentPage - 1})" ${currentPage === 1 ? 'disabled' : ''}>‹</button>`;
    const next = `<button class="page-btn" onclick="goPage(${currentPage + 1})" ${currentPage === totalPages ? 'disabled' : ''}>›</button>`;
    pages += prev;

    const slots = [];
    if (totalPages <= 7) {
        for (let p = 1; p <= totalPages; p++) slots.push(p);
    } else if (currentPage <= 4) {
        slots.push(1, 2, 3, 4, 5, '…', totalPages);
    } else if (currentPage >= totalPages - 3) {
        slots.push(1, '…', totalPages - 4, totalPages - 3, totalPages - 2, totalPages - 1, totalPages);
    } else {
        slots.push(1, '…', currentPage - 1, currentPage, currentPage + 1, '…', totalPages);
    }

    for (const item of slots) {
        if (item === '…') {
            pages += `<span class="page-ellipsis">…</span>`;
        } else {
            pages += `<button class="page-btn ${item === currentPage ? 'active' : ''}" onclick="goPage(${item})">${item}</button>`;
        }
    }

    pages += next;
    pages += `<span class="page-info">Pág. ${currentPage} / ${totalPages}</span>`;
    document.getElementById('padronPagination').innerHTML = pages;
}

function goPage(p) {
    const total = filteredPadron.length;
    const totalPages = Math.ceil(total / PAGE_SIZE);
    if (p < 1 || p > totalPages) return;
    currentPage = p;
    renderPadron();
}


// =================== MODAL ===================

function formatearFecha(fechaStr) {
    if (!fechaStr) return '—';
    const soloFecha = fechaStr.toString().split('T')[0];
    const partes = soloFecha.split('-');
    if (partes.length === 3) {
    const [anio, mes, dia] = partes;
    return `${dia}/${mes}/${anio}`;
    }
    return fechaStr;
}

function openModal(id){
    const a = PADRON.find(x => x.id === id);
    if (!a) return;
    selectedAfiliadoId = id;

    const hist = a.seguimientos || [];
    const histRev = [...hist].reverse();

    const segTel = histRev.find(s => s.telefono && s.telefono.trim());
    const segTelAlt = histRev.find(s => s.telefono_alt && s.telefono_alt.trim());
    const segMail = histRev.find(s => s.mail && s.mail.trim());
    const segOrg = histRev.find(s => s.organizacion && s.organizacion.trim());
    const segVinculo = histRev.find(s => s.vinculo && s.vinculo.trim());
    const segGremio = histRev.find(s => s.referencia_gremial && s.referencia_gremial.trim());

    // Lógica de prioridad: Si hay dato en un seguimiento, lo usamos con indicador 🔄; si no, usamos el del padrón.
    const telEfectivo = segTel
        ? `<span style="color:var(--primary-color); font-weight:600;">${segTel.telefono} 🔄</span>`
        : (a.telefono || '—');

    const telAltEfectivo = segTelAlt
        ? `<span style="color:var(--primary-color); font-weight:600;">${segTelAlt.telefono_alt} 🔄</span>`
        : (a.telalt || '—');

    const orgEfectivaHTML = segOrg
        ? `<span style="color:var(--primary-color); font-weight:600;" title="Actualizado por seguimiento${a.organizacionPadron ? ' (Padrón: ' + a.organizacionPadron + ')' : ''}">${segOrg.organizacion} 🔄</span>`
        : (a.organizacionPadron || a.organizacion || '—');

    const vinculoEfectivo = segVinculo ? segVinculo.vinculo : '—';

    const gremioEfectivoHTML = segGremio
        ? `<span style="color:var(--primary-color); font-weight:600;" title="Actualizado por seguimiento${a.referenciaGremialPadron ? ' (Padrón: ' + a.referenciaGremialPadron + ')' : ''}">${segGremio.referencia_gremial} 🔄</span>`
        : (a.referenciaGremialPadron || a.referenciaGremial || '—');

    // 1. Llenar datos fijos y dinámicos
    const esInactiva = a.activo === false;
    const modalNombreEl = document.getElementById('modalNombre');
    if (modalNombreEl) {
        modalNombreEl.innerHTML = `${a.apellido}, ${a.nombre}${esInactiva ? '<span class="modal-inactiva-badge">INACTIVA</span>' : ''}`;
    }
    const modalBody = document.querySelector('#modalAfiliado .modal-body');
    if (modalBody) {
        let bannerInactiva = document.getElementById('modalBannerInactiva');
        if (esInactiva) {
            if (!bannerInactiva) {
                bannerInactiva = document.createElement('div');
                bannerInactiva.id = 'modalBannerInactiva';
                bannerInactiva.className = 'modal-inactiva-banner';
                modalBody.prepend(bannerInactiva);
            }
            bannerInactiva.innerHTML = '<span>⚠️</span><span>INACTIVA — Esta persona ya no figura en el padrón nuevo.</span>';
            bannerInactiva.style.display = 'flex';
        } else if (bannerInactiva) {
            bannerInactiva.style.display = 'none';
        }
    }
    document.getElementById('mDNI').textContent = a.dni;
    document.getElementById('mMail').textContent = segMail ? segMail.mail : (a.mail || '—');
    document.getElementById('mDomicilio').textContent = a.domicilio;
    document.getElementById('mPisoDepto').textContent = a.pisoDpto ||  '—';
    document.getElementById('mBarrio').textContent = a.barrio;
    document.getElementById('mCircuito').textContent = `${a.circuito} — Comuna ${a.comuna}`;
    document.getElementById('mNacimiento').textContent = formatearFecha(a.nacimiento);
    
    // Inyectamos los datos dinámicos
    document.getElementById('mTelefono').innerHTML = telEfectivo;
    const mTelAltEl = document.getElementById('mTelAlt');
    if (mTelAltEl) mTelAltEl.innerHTML = telAltEfectivo;
    document.getElementById('mOrgPadron').innerHTML = orgEfectivaHTML;
    document.getElementById('mVinculoPadron').textContent = vinculoEfectivo;
    document.getElementById('mGremioPadron').innerHTML = gremioEfectivoHTML;
    const mGrupoEl = document.getElementById('mGrupoPadron');
    if (mGrupoEl) mGrupoEl.textContent = a.grupo || '—';
    const mBasicaEl = document.getElementById('mBasicaMilitante');
    if (mBasicaEl) {
        if (a.basicaMilitante && a.basicaMilitante.nombre) {
            mBasicaEl.innerHTML = `<span class="badge badge-green">⭐ ${a.basicaMilitante.nombre} (Comuna ${a.basicaMilitante.comuna})</span>`;
        } else {
            mBasicaEl.textContent = '—';
        }
    }

    // 2. Llenar el Historial agregando Gremio y Vínculo
    if (hist.length === 0) {
        document.getElementById('modalHistorial').innerHTML = '<p style="color:var(--gray-400); font-size:0.85rem;">Sin seguimientos registrados.</p>';
    } else {
        document.getElementById('modalHistorial').innerHTML = histRev.map(s => `
        <div class="historial-item">
            <div class="historial-meta">
                <span>📅 ${formatearFecha(s.fecha)}</span>
                <span>👤 ${s.quien_cargo || s.operador || '—'}</span>
            </div>
            
            <div style="font-weight:600; margin-bottom:3px;">${s.resultado_contacto || s.tipo || '—'}</div>
            
            ${s.estado_carnet ? `<div style="font-size:0.78rem;">Carnet: ${s.estado_carnet}</div>` : ''}
            ${s.organizacion ? `<div style="font-size:0.78rem;">Org: ${s.organizacion} ${s.vinculo ? `(${s.vinculo})` : ''}</div>` : ''}
            ${s.referencia_gremial ? `<div style="font-size:0.78rem;">Gremio: ${s.referencia_gremial}</div>` : ''}
            ${s.telefono ? `<div style="font-size:0.78rem;">Tel actualizado: ${s.telefono}</div>` : ''}
            ${s.observaciones ? `<div style="font-size:0.78rem; color:var(--gray-600); margin-top:4px;">${s.observaciones}</div>` : ''}
        </div>
        `).join('');
    }

    // 3. Resetear todos los campos del nuevo formulario
    document.getElementById('mOperador').value = '';
    document.getElementById('mResultadoContacto').value = '';
    document.getElementById('mQuienAtendio').value = '';
    document.getElementById('mOrganizacion').value = '';
    document.getElementById('mVinculo').value = '';
    document.getElementById('mReferenciaGremial').value = '';
    document.getElementById('mEstadoCarnet').value = '';
    document.getElementById('mCertificador').value = '';
    document.getElementById('mRequiereSeguimiento').value = 'NO';
    document.getElementById('mTelefonoNew').value = '';
    document.getElementById('mTelefonoAlt').value = '';
    document.getElementById('mMailNew').value = '';
    document.getElementById('mObservaciones').value = '';

    // 4. Abrir Modal
    document.getElementById('modalOverlay').classList.add('open');
}

function closeModal() {
    document.getElementById('modalOverlay').classList.remove('open');
    selectedAfiliadoId = null;
}

function closeModalIfOutside(e) {
    if (e.target === document.getElementById('modalOverlay')) closeModal();
}

async function guardarSeguimientoModal() {
    const dni = document.getElementById('mDNI').textContent;
    const quienCargo = document.getElementById('mOperador').value.trim();
    const resultadoContacto = document.getElementById('mResultadoContacto').value;

    if (!quienCargo || !resultadoContacto) {
        alert("Por favor completá quién carga y el resultado del contacto.");
        return;
    }

    // 1. Capturamos el botón y lo deshabilitamos
    const btnGuardar = document.querySelector('#modalAfiliado .btn-primary');
    const textoOriginal = btnGuardar.textContent;
    btnGuardar.disabled = true;
    btnGuardar.textContent = '⏳ Guardando...';

    const payload = {
        dni: dni,
        afiliado_id: selectedAfiliadoId,
        seguimiento: {
            fecha: new Date().toLocaleDateString('es-AR', {day: '2-digit', month: '2-digit', year: 'numeric'}), 
            quien_cargo: quienCargo,
            resultado_contacto: resultadoContacto,
            quien_atendio: document.getElementById('mQuienAtendio').value,
            organizacion: document.getElementById('mOrganizacion').value,
            vinculo: document.getElementById('mVinculo').value,
            referencia_gremial: document.getElementById('mReferenciaGremial').value,
            estado_carnet: document.getElementById('mEstadoCarnet').value,
            certificador_afiliacion: document.getElementById('mCertificador').value,
            requiere_seguimiento: document.getElementById('mRequiereSeguimiento').value,
            telefono: document.getElementById('mTelefonoNew').value,
            telefono_alt: document.getElementById('mTelefonoAlt').value,
            mail: document.getElementById('mMailNew').value,
            observaciones: document.getElementById('mObservaciones').value
        }
    };

    try {
        const res = await fetch('/seguimiento', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        });
        
        if (res.ok) {
            // Buscamos al afiliado en la memoria local
            const afiliado = PADRON.find(x => x.id === selectedAfiliadoId) || PADRON.find(x => x.dni === dni);
            if (afiliado) {
                if (!afiliado.seguimientos) afiliado.seguimientos = [];
                // Le inyectamos el seguimiento que acabamos de armar
                afiliado.seguimientos.push(payload.seguimiento);
                if (payload.seguimiento.organizacion && payload.seguimiento.organizacion.trim()) {
                    afiliado.organizacion = payload.seguimiento.organizacion.trim();
                    const orgEl = document.getElementById('filtOrganizacion');
                    if (orgEl && ![...orgEl.options].some(o => o.value === afiliado.organizacion)) {
                        const o = document.createElement('option');
                        o.value = afiliado.organizacion;
                        o.textContent = afiliado.organizacion;
                        orgEl.appendChild(o);
                    }
                }
                if (payload.seguimiento.referencia_gremial && payload.seguimiento.referencia_gremial.trim()) {
                    afiliado.referenciaGremial = payload.seguimiento.referencia_gremial.trim();
                }
            }
            
            closeModal();
            renderPadron(); // Redibuja la tabla al instante conservando la página actual
        } else {
            alert("Hubo un error al guardar. Intentá de nuevo.");
        }
    } catch (error) {
        console.error("Error al guardar:", error);
        alert("Fallo de conexión.");
    } finally {
        // 2. Pase lo que pase, restauramos el botón a su estado normal
        btnGuardar.disabled = false;
        btnGuardar.textContent = textoOriginal;
    }
}



// =================== CARGA RAPIDA ===================
let cargaSelectedId = null;

// ── MODAL Y SELECCIÓN DE COLUMNAS PARA EXPORTAR XLSX ─────────────────
function abrirModalExportXLSX() {
    const modal = document.getElementById('modalExportXLSX');
    if (modal) modal.classList.add('open');
}

function cerrarModalExportXLSX() {
    const modal = document.getElementById('modalExportXLSX');
    if (modal) modal.classList.remove('open');
}

function seleccionarTodasColumnas() {
    document.querySelectorAll('.col-checkbox').forEach(cb => {
        if (!cb.disabled) cb.checked = true;
    });
}

function soloObligatoriasColumnas() {
    document.querySelectorAll('.col-checkbox').forEach(cb => {
        if (!cb.disabled) cb.checked = false;
    });
}

// ── EXPORTAR XLSX ────────────────────────────────────────────────────
async function exportarPadronXLSX() {
    // 1. Columnas seleccionadas en el modal
    const checkboxes = document.querySelectorAll('.col-checkbox:checked');
    const columnas = Array.from(checkboxes).map(cb => cb.value);

    // Asegurar siempre las obligatorias (ID ya NO es obligatorio)
    const mandatory = ['dni', 'apellido', 'nombre', 'comuna', 'barrio', 'domicilio', 'piso_dpto'];
    mandatory.forEach(col => {
        if (!columnas.includes(col)) columnas.push(col);
    });

    // 2. Modo de seguimiento (todos, ultimo, ninguno)
    const modoRadio = document.querySelector('input[name="exportSeguimiento"]:checked');
    const modo_seguimiento = modoRadio ? modoRadio.value : 'ultimo';

    // 3. Feedback visual en el botón del modal
    const btn = document.getElementById('btnDescargarXLSX');
    const originalText = btn ? btn.innerHTML : '';
    if (btn) {
        btn.disabled = true;
        btn.innerHTML = '⏳ Generando Excel...';
    }

    try {
        const res = await fetch('/exportar/xlsx', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            credentials: 'same-origin',
            body: JSON.stringify({
                columnas: columnas,
                modo_seguimiento: modo_seguimiento
            })
        });

        if (!res.ok) {
            const err = await res.json().catch(() => ({ detail: 'Error en el servidor al exportar' }));
            throw new Error(err.detail || 'Error al procesar la exportación');
        }

        const blob = await res.blob();
        const url = window.URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        const now = new Date();
        const dateStr = `${now.getFullYear()}${String(now.getMonth()+1).padStart(2,'0')}${String(now.getDate()).padStart(2,'0')}_${String(now.getHours()).padStart(2,'0')}${String(now.getMinutes()).padStart(2,'0')}`;
        a.download = `padron_relevamiento_${dateStr}.xlsx`;
        document.body.appendChild(a);
        a.click();
        a.remove();
        window.URL.revokeObjectURL(url);
        cerrarModalExportXLSX();
    } catch (error) {
        console.error('Error al exportar padrón:', error);
        alert('Error al exportar padrón: ' + error.message);
    } finally {
        if (btn) {
            btn.disabled = false;
            btn.innerHTML = originalText;
        }
    }
}

// ── HELPER PARA GENERAR IMÁGENES NÍTIDAS DE GRÁFICOS EN MEMORIA ────────
function renderChartToImage(config, width = 680, height = 280) {
    return new Promise((resolve) => {
        try {
            const canvas = document.createElement('canvas');
            canvas.width = width;
            canvas.height = height;

            // Plugin para fondo blanco sólido en el canvas
            const whiteBg = {
                id: 'whiteBg',
                beforeDraw: (c) => {
                    const ctx = c.ctx;
                    ctx.save();
                    ctx.fillStyle = '#ffffff';
                    ctx.fillRect(0, 0, c.width, c.height);
                    ctx.restore();
                }
            };

            const chart = new Chart(canvas, {
                ...config,
                plugins: [whiteBg, ...(config.plugins || [])],
                options: {
                    ...(config.options || {}),
                    responsive: false,
                    animation: false,
                    devicePixelRatio: 2
                }
            });

            const dataUrl = canvas.toDataURL('image/png');
            chart.destroy();
            resolve(dataUrl);
        } catch (e) {
            console.error('Error generando imagen de gráfico para PDF:', e);
            resolve(null);
        }
    });
}

// ── EXPORTAR PDF DIRECTO (SIN ABRIR NUEVA PESTAÑA NI CABEZAL) ───────────
async function exportarEstadisticasPDF() {
    const btn = document.getElementById('btnDescargarPDF');
    const originalText = btn ? btn.innerHTML : '';
    if (btn) {
        btn.disabled = true;
        btn.innerHTML = '⏳ Generando PDF...';
    }

    let stagingContainer = null;
    let prevScrollX = 0;
    let prevScrollY = 0;
    let hasScrolled = false;

    try {
        // 1. Obtener datos de usuario y KPIs
        let meData = { comuna: 0, es_basica: false };
        try {
            const resMe = await fetch('/me', { cache: 'no-store' });
            if (resMe.ok) meData = await resMe.json();
        } catch(e) { console.warn('Error fetching /me:', e); }

        const comunaNum = parseInt(meData.comuna, 10);
        const esBasica = Boolean(meData.es_basica);
        const isAdmin = isNaN(comunaNum) || comunaNum === 0;
        const isComuna = comunaNum > 0 && !esBasica;
        const isBasica = !isAdmin && !isComuna;

        const comunaFiltroAdmin = isAdmin && window.filtroComunaAdmin ? window.filtroComunaAdmin : null;
        const basicaFiltroComuna = isComuna && window.filtroBasicaComuna ? window.filtroBasicaComuna : null;

        let kpisData = null;
        try {
            let kpisUrl = '/kpis';
            if (comunaFiltroAdmin) kpisUrl += `?comuna=${comunaFiltroAdmin}`;
            else if (basicaFiltroComuna?.id) kpisUrl += `?basica_id=${basicaFiltroComuna.id}`;

            const resKpis = await fetch(kpisUrl, { cache: 'no-store' });
            if (resKpis.ok) kpisData = await resKpis.json();
        } catch(e) { console.warn('Error fetching /kpis:', e); }

        // 2. Obtener estadísticas correspondientes al rol
        let statsData = {};
        try {
            let statsUrl = '/estadisticas_admin';
            if (comunaFiltroAdmin) {
                const agruparParam = window.filtroAgruparRankingAdmin === 'basica' ? '&agrupar_ranking=basica' : '';
                statsUrl = `/estadisticas_admin?comuna=${comunaFiltroAdmin}${agruparParam}`;
            }
            else if (isComuna) {
                statsUrl = basicaFiltroComuna?.id
                    ? `/estadisticas_comuna?basica_id=${basicaFiltroComuna.id}`
                    : '/estadisticas_comuna';
            } else if (isBasica) {
                statsUrl = '/estadisticas_basica';
            }

            const resStats = await fetch(statsUrl, { cache: 'no-store' });
            if (resStats.ok) statsData = await resStats.json();
        } catch(e) { console.warn('Error fetching stats:', e); }

        // 3. Renderizar gráficos como imágenes nítidas
        let sectionsHTML = '';

        if (isAdmin) {
            const esCirc = Boolean(comunaFiltroAdmin);
            const esBasicaRanking = esCirc && window.filtroAgruparRankingAdmin === 'basica';
            // ADMIN
            sectionsHTML += `<div class="pdf-section-title">1. ${esCirc ? `Estado General · Comuna ${comunaFiltroAdmin}` : 'Estado General CABA'}</div>`;

            // Gráfico 1: Ranking Comunas / Circuitos / Básicas
            if (statsData.grafico_ranking_comuna && statsData.grafico_ranking_comuna.length > 0) {
                const netosRanking = statsData.grafico_ranking_comuna.map(d => d.contactados ?? 0);
                const pluginNetosRanking = {
                    id: 'netosRankingPDF',
                    afterDatasetsDraw(chart) {
                        const { ctx } = chart;
                        const meta = chart.getDatasetMeta(0);
                        if (!meta || !meta.data) return;
                        ctx.save();
                        ctx.font = '500 9.5px sans-serif';
                        ctx.fillStyle = 'rgba(100, 116, 139, 0.72)';
                        ctx.textAlign = 'left';
                        ctx.textBaseline = 'middle';
                        meta.data.forEach((barra, index) => {
                            const neto = netosRanking[index];
                            if (neto !== undefined && neto !== null) {
                                const texto = Number(neto).toLocaleString('es-AR');
                                ctx.fillText(texto, barra.x + 5, barra.y);
                            }
                        });
                        ctx.restore();
                    }
                };

                const imgRanking = await renderChartToImage({
                    type: 'bar',
                    data: {
                        labels: statsData.grafico_ranking_comuna.map(d => esBasicaRanking ? `${d.comuna}` : (esCirc ? `Circuito ${d.comuna}` : `Comuna ${d.comuna}`)),
                        datasets: [{
                            label: '% Contactados',
                            data: statsData.grafico_ranking_comuna.map(d => d.porcentaje),
                            backgroundColor: '#5BC4F5',
                            barThickness: 10,
                            borderRadius: 2
                        }]
                    },
                    plugins: [pluginNetosRanking],
                    options: {
                        indexAxis: 'y',
                        layout: { padding: { right: 24 } },
                        plugins: { legend: { display: false } },
                        scales: {
                            x: { min: 0, max: 100, ticks: { stepSize: 25, callback: (v) => `${v}%` }, grid: { borderDash: [4, 4] } },
                            y: { grid: { display: false }, ticks: { autoSkip: false, font: { size: 9.5 } } }
                        }
                    }
                }, 680, 290);

                if (imgRanking) {
                    const tituloRankingPDF = esBasicaRanking
                        ? `RANKING DE BÁSICAS POR % CONTACTADOS (COMUNA ${comunaFiltroAdmin})`
                        : (esCirc ? `RANKING DE CIRCUITOS POR % CONTACTADOS (COMUNA ${comunaFiltroAdmin})` : 'RANKING DE COMUNAS POR % CONTACTADOS');
                    const subRankingPDF = esBasicaRanking
                        ? 'sobre el padrón de la comuna · de mayor a menor'
                        : 'de mayor a menor';
                    sectionsHTML += `
                        <div class="pdf-card">
                            <div class="pdf-card-header">
                                <div class="pdf-card-title">${tituloRankingPDF}</div>
                                <div class="pdf-card-sub">${subRankingPDF}</div>
                            </div>
                            <div class="pdf-img-wrap"><img src="${imgRanking}" width="680" height="290" style="width:100%; height:auto; aspect-ratio:680/290;"></div>
                        </div>
                    `;
                }
            }

            // Gráfico 2: Afiliados por Comuna / Circuito
            if (statsData.grafico_cantidad_afiliados && statsData.grafico_cantidad_afiliados.length > 0) {
                const imgAfiliados = await renderChartToImage({
                    type: 'bar',
                    data: {
                        labels: statsData.grafico_cantidad_afiliados.map(d => esCirc ? `${d.comuna}` : `C${d.comuna}`),
                        datasets: [{
                            label: 'Total de Afiliados',
                            data: statsData.grafico_cantidad_afiliados.map(d => d.total),
                            backgroundColor: '#2F6E65',
                            barThickness: 20,
                            borderRadius: 2
                        }]
                    },
                    options: {
                        plugins: { legend: { display: false } },
                        scales: {
                            x: { title: { display: true, text: esCirc ? 'Circuito' : 'Comuna' }, grid: { display: false } },
                            y: { beginAtZero: true, grid: { borderDash: [4, 4] } }
                        }
                    }
                }, 680, 260);

                if (imgAfiliados) {
                    sectionsHTML += `
                        <div class="pdf-card">
                            <div class="pdf-card-header">
                                <div class="pdf-card-title">${esCirc ? `AFILIADOS POR CIRCUITO (COMUNA ${comunaFiltroAdmin})` : 'AFILIADOS POR COMUNA'}</div>
                                <div class="pdf-card-sub">tamaño del padrón</div>
                            </div>
                            <div class="pdf-img-wrap"><img src="${imgAfiliados}" width="680" height="260" style="width:100%; height:auto; aspect-ratio:680/260;"></div>
                        </div>
                    `;
                }
            }

            // Salto a Página 2
            sectionsHTML += `<div class="html2pdf__page-break"></div>`;
            sectionsHTML += `<div class="pdf-section-title">2. Padrón Demográfico y Contacto</div>`;

            // Gráfico 3: Edades
            if (statsData.grafico_edades && statsData.grafico_edades.etiquetas) {
                const totM = (statsData.grafico_edades.mujeres || []).reduce((a,b) => a + b, 0);
                const totV = (statsData.grafico_edades.varones || []).reduce((a,b) => a + b, 0);
                const imgEdades = await renderChartToImage({
                    type: 'bar',
                    data: {
                        labels: statsData.grafico_edades.etiquetas,
                        datasets: [
                            { label: 'Mujeres', data: statsData.grafico_edades.mujeres, backgroundColor: '#388e3c' },
                            { label: 'Varones', data: statsData.grafico_edades.varones, backgroundColor: '#7e57c2' }
                        ]
                    },
                    options: {
                        scales: { x: { stacked: true }, y: { stacked: true } },
                        plugins: { legend: { position: 'top', align: 'end' } }
                    }
                }, 680, 240);

                if (imgEdades) {
                    sectionsHTML += `
                        <div class="pdf-card">
                            <div class="pdf-card-header">
                                <div class="pdf-card-title">AFILIADOS POR GRUPO ETARIO</div>
                                <div class="pdf-card-sub">Cinco grupos separados por sexo</div>
                            </div>
                            <div style="display:flex; gap:16px; margin-bottom:8px; font-size:12px;">
                                <span style="color:#2e7d32; font-weight:600;">● Total mujeres: ${totM.toLocaleString('es-AR')}</span>
                                <span style="color:#6a1b9a; font-weight:600;">● Total varones: ${totV.toLocaleString('es-AR')}</span>
                            </div>
                            <div class="pdf-img-wrap"><img src="${imgEdades}" width="680" height="240" style="width:100%; height:auto; aspect-ratio:680/240;"></div>
                        </div>
                    `;
                }
            }

            // Gráfico 4: Estado Contacto por Comuna / Circuito
            if (statsData.grafico_estado_contacto && statsData.grafico_estado_contacto.length > 0) {
                const totalContactos = statsData.grafico_estado_contacto.reduce((acc, obj) => acc + (obj.contactado || 0) + (obj.no_respondio || 0) + (obj.no_vive_mas_ahi || 0), 0);
                const imgEstadoComuna = await renderChartToImage({
                    type: 'bar',
                    data: {
                        labels: statsData.grafico_estado_contacto.map(d => esCirc ? `${d.comuna}` : `C${d.comuna}`),
                        datasets: [
                            { label: 'Contactado', data: statsData.grafico_estado_contacto.map(d => d.contactado || 0), backgroundColor: '#56A8D6', maxBarThickness: 30 },
                            { label: 'No respondió', data: statsData.grafico_estado_contacto.map(d => d.no_respondio || 0), backgroundColor: '#C88D33', maxBarThickness: 30 },
                            { label: 'No vive más ahí', data: statsData.grafico_estado_contacto.map(d => d.no_vive_mas_ahi || 0), backgroundColor: '#863935', maxBarThickness: 30 }
                        ]
                    },
                    options: {
                        scales: {
                            x: { stacked: true, title: { display: true, text: esCirc ? 'Circuito' : 'Comuna' }, grid: { display: false } },
                            y: { stacked: true, beginAtZero: true, grid: { borderDash: [4, 4] } }
                        },
                        plugins: { legend: { position: 'top', align: 'end', labels: { usePointStyle: true, boxWidth: 10 } } }
                    }
                }, 680, 280);

                if (imgEstadoComuna) {
                    sectionsHTML += `
                        <div class="pdf-card">
                            <div class="pdf-card-header">
                                <div class="pdf-card-title">${esCirc ? `ESTADO DEL CONTACTO POR CIRCUITO (COMUNA ${comunaFiltroAdmin})` : 'ESTADO DEL CONTACTO POR COMUNA'}</div>
                                <div class="pdf-card-sub">Sobre ${totalContactos.toLocaleString('es-AR')} intentos de contacto</div>
                            </div>
                            <div class="pdf-img-wrap"><img src="${imgEstadoComuna}" width="680" height="280" style="width:100%; height:auto; aspect-ratio:680/280;"></div>
                        </div>
                    `;
                }
            }

            // Salto a Página 3
            sectionsHTML += `<div class="html2pdf__page-break"></div>`;
            sectionsHTML += `<div class="pdf-section-title">3. Referencia Política y Afinidad</div>`;

            // Gráfico 5: Referencia Política
            if (statsData.grafico_referencia_politica && statsData.grafico_referencia_politica.datasets && statsData.grafico_referencia_politica.etiquetas?.length > 0) {
                const coloresRef = {
                    "La Cámpora + Aliados": "#4ba3d7",
                    "NEP + Aliados": "#4a9c67",
                    "PxC": "#8f68a8",
                    "MDF": "#d97706",
                    "La Cámpora - Adherente": "#a9d1e5", "La Cámpora": "#4ba3d7",
                    "Kirchnerismo no Organizado": "#b9b9b9", "NEP": "#4a9c67",
                    "Otros": "#e3e1d6", "Aliados": "#ffc107",
                    "PJ": "#1d4ed8", "MOV. EVITA": "#ea580c",
                    "El Hormiguero": "#dc2626", "PM": "#7c3aed", "NE": "#0d9488",
                    "UyO": "#db2777", "SOMOS BARRIOS DE PIE": "#ca8a04",
                    "Otro espacio (especificar)": "#cbd5e1", "Sin organización": "#94a3b8"
                };
                const imgRef = await renderChartToImage({
                    type: 'bar',
                    data: {
                        labels: statsData.grafico_referencia_politica.etiquetas,
                        datasets: statsData.grafico_referencia_politica.datasets.map(ds => ({
                            label: ds.label,
                            data: ds.data,
                            backgroundColor: coloresRef[ds.label] || '#cccccc',
                            maxBarThickness: 30
                        }))
                    },
                    options: {
                        scales: {
                            x: { stacked: true, grid: { display: false } },
                            y: { stacked: true, border: { dash: [4, 4] } }
                        },
                        plugins: { legend: { position: 'top', align: 'end', labels: { usePointStyle: true, boxWidth: 10 } } }
                    }
                }, 680, 280);

                if (imgRef) {
                    sectionsHTML += `
                        <div class="pdf-card">
                            <div class="pdf-card-header">
                                <div class="pdf-card-title">REFERENCIA POLÍTICA / ORGANIZACIÓN</div>
                                <div class="pdf-card-sub">${esCirc ? `Apilado por circuito · Comuna ${comunaFiltroAdmin}` : 'Apilado por comuna'}</div>
                            </div>
                            <div class="pdf-img-wrap"><img src="${imgRef}" width="680" height="280" style="width:100%; height:auto; aspect-ratio:680/280;"></div>
                        </div>
                    `;
                }
            }

            // Tabla Ranking Afines
            if (statsData.grafico_ranking_afines && statsData.grafico_ranking_afines.length > 0) {
                const rows = statsData.grafico_ranking_afines.map(fila => `
                    <tr>
                        <td style="padding: 5px 8px; border-bottom: 1px solid #e2e8f0;">${fila.comuna}</td>
                        <td style="text-align: right; padding: 5px 8px; border-bottom: 1px solid #e2e8f0; color: #64748b;">${Number(fila.afiliados || 0).toLocaleString('es-AR')}</td>
                        <td style="text-align: right; padding: 5px 8px; border-bottom: 1px solid #e2e8f0; color: #64748b;">${Number(fila.contactados || 0).toLocaleString('es-AR')}</td>
                        <td style="text-align: right; padding: 5px 8px; border-bottom: 1px solid #e2e8f0; color: #334155;">${fila.pct_contactados}%</td>
                        <td style="text-align: right; padding: 5px 8px; border-bottom: 1px solid #e2e8f0; font-weight: bold; color: #0f172a;">${fila.pct_afines}%</td>
                    </tr>
                `).join('');

                sectionsHTML += `
                    <div class="pdf-card">
                        <div class="pdf-card-header">
                            <div class="pdf-card-title">${esCirc ? `RANKING DE CIRCUITOS POR % AFINES (COMUNA ${comunaFiltroAdmin})` : 'RANKING DE COMUNAS POR % AFINES'}</div>
                            <div class="pdf-card-sub">La Cámpora + PxC + NEP + Adherente, sobre el padrón</div>
                        </div>
                        <table class="pdf-table">
                            <thead>
                                <tr>
                                    <th style="text-align: left; padding: 5px 8px; background: #f1f5f9; border-bottom: 2px solid #cbd5e1;">${esCirc ? 'Circuito' : 'Comuna'}</th>
                                    <th style="text-align: right; padding: 5px 8px; background: #f1f5f9; border-bottom: 2px solid #cbd5e1;">Afiliados</th>
                                    <th style="text-align: right; padding: 5px 8px; background: #f1f5f9; border-bottom: 2px solid #cbd5e1;">Contactados</th>
                                    <th style="text-align: right; padding: 5px 8px; background: #f1f5f9; border-bottom: 2px solid #cbd5e1;">% Contactados</th>
                                    <th style="text-align: right; padding: 5px 8px; background: #f1f5f9; border-bottom: 2px solid #cbd5e1;">% Afines</th>
                                </tr>
                            </thead>
                            <tbody>${rows}</tbody>
                        </table>
                    </div>
                `;
            }

        } else if (isComuna) {
            // COMUNA
            sectionsHTML += `<div class="pdf-section-title">1. ${basicaFiltroComuna ? `Padrón · ${basicaFiltroComuna.nombre}` : 'Padrón de la Comuna'}</div>`;

            // Gráfico Edades
            if (statsData.grafico_edades && statsData.grafico_edades.etiquetas) {
                const totM = (statsData.grafico_edades.mujeres || []).reduce((a,b) => a + b, 0);
                const totV = (statsData.grafico_edades.varones || []).reduce((a,b) => a + b, 0);
                const imgEdades = await renderChartToImage({
                    type: 'bar',
                    data: {
                        labels: statsData.grafico_edades.etiquetas,
                        datasets: [
                            { label: 'Mujeres', data: statsData.grafico_edades.mujeres, backgroundColor: '#388e3c' },
                            { label: 'Varones', data: statsData.grafico_edades.varones, backgroundColor: '#7e57c2' }
                        ]
                    },
                    options: {
                        scales: { x: { stacked: true }, y: { stacked: true } },
                        plugins: { legend: { position: 'top', align: 'end' } }
                    }
                }, 680, 240);

                if (imgEdades) {
                    sectionsHTML += `
                        <div class="pdf-card">
                            <div class="pdf-card-header">
                                <div class="pdf-card-title">AFILIADOS POR GRUPO ETARIO</div>
                                <div class="pdf-card-sub">Cinco grupos separados por sexo</div>
                            </div>
                            <div style="display:flex; gap:16px; margin-bottom:8px; font-size:12px;">
                                <span style="color:#2e7d32; font-weight:600;">● Total mujeres: ${totM.toLocaleString('es-AR')}</span>
                                <span style="color:#6a1b9a; font-weight:600;">● Total varones: ${totV.toLocaleString('es-AR')}</span>
                            </div>
                            <div class="pdf-img-wrap"><img src="${imgEdades}" width="680" height="240" style="width:100%; height:auto; aspect-ratio:680/240;"></div>
                        </div>
                    `;
                }
            }

            // Gráfico Circuitos
            if (statsData.grafico_circuitos && statsData.grafico_circuitos.etiquetas?.length > 0) {
                const imgCircuitos = await renderChartToImage({
                    type: 'bar',
                    data: {
                        labels: statsData.grafico_circuitos.etiquetas,
                        datasets: [
                            { label: 'Contactados', data: statsData.grafico_circuitos.contactados, backgroundColor: '#4ba3d7', barThickness: 22 },
                            { label: 'No contactados', data: statsData.grafico_circuitos.no_contactados, backgroundColor: '#b9b9b9', barThickness: 22 }
                        ]
                    },
                    options: {
                        scales: {
                            x: { stacked: true, grid: { display: false } },
                            y: { stacked: true, border: { dash: [4, 4] }, grid: { color: '#eeeeee' } }
                        },
                        plugins: { legend: { position: 'top', align: 'end', labels: { usePointStyle: true, boxWidth: 10 } } }
                    }
                }, 680, 250);

                if (imgCircuitos) {
                    sectionsHTML += `
                        <div class="pdf-card">
                            <div class="pdf-card-header">
                                <div class="pdf-card-title">DISTRIBUCIÓN POR CIRCUITO</div>
                                <div class="pdf-card-sub">Cantidad de afiliados por circuito electoral</div>
                            </div>
                            <div class="pdf-img-wrap"><img src="${imgCircuitos}" width="680" height="250" style="width:100%; height:auto; aspect-ratio:680/250;"></div>
                        </div>
                    `;
                }
            }

            // Salto a Página 2
            sectionsHTML += `<div class="html2pdf__page-break"></div>`;
            sectionsHTML += `<div class="pdf-section-title">2. Gestión de Contacto</div>`;

            // Gráfico Estado
            if (statsData.grafico_estado_contacto && statsData.grafico_estado_contacto.valores) {
                const totalEstado = statsData.grafico_estado_contacto.valores.reduce((a,b) => a + b, 0);
                const coloresEstado = { 'Contactado': '#5b9bd5', 'No respondió': '#ed7d31', 'No vive más ahí': '#a54452' };
                let estadoCardContent = '';

                if (totalEstado > 0) {
                    const imgEstado = await renderChartToImage({
                        type: 'bar',
                        data: {
                            labels: [''],
                            datasets: statsData.grafico_estado_contacto.etiquetas.map((etiq, idx) => ({
                                label: etiq,
                                data: [statsData.grafico_estado_contacto.valores[idx]],
                                backgroundColor: coloresEstado[etiq] || '#cccccc',
                                barThickness: 45
                            }))
                        },
                        options: {
                            indexAxis: 'y',
                            scales: { x: { stacked: true, display: false }, y: { stacked: true, display: false } },
                            plugins: { legend: { position: 'top', align: 'start', labels: { usePointStyle: true, boxWidth: 10 } } }
                        }
                    }, 680, 140);

                    if (imgEstado) {
                        estadoCardContent = `<div class="pdf-img-wrap"><img src="${imgEstado}" width="680" height="140" style="width:100%; height:auto; aspect-ratio:680/140;"></div>`;
                    }
                } else {
                    estadoCardContent = `
                        <div style="text-align: center; padding: 20px 12px; background: #f8fafc; border-radius: 6px; border: 1px dashed #cbd5e1; color: #64748b; font-size: 11px; margin-top: 6px;">
                            Sin intentos de contacto registrados aún
                        </div>
                    `;
                }

                sectionsHTML += `
                    <div class="pdf-card">
                        <div class="pdf-card-header">
                            <div class="pdf-card-title">ESTADO DEL CONTACTO</div>
                            <div class="pdf-card-sub">Sobre ${totalEstado.toLocaleString('es-AR')} intentos de contacto</div>
                        </div>
                        ${estadoCardContent}
                    </div>
                `;
            }

            // Gráfico Recepción
            if (statsData.grafico_recepcion_contacto && statsData.grafico_recepcion_contacto.valores) {
                const totalRec = statsData.grafico_recepcion_contacto.valores.reduce((a,b) => a + b, 0);
                const hasRecData = totalRec > 0;
                const imgRecepcion = await renderChartToImage({
                    type: 'doughnut',
                    data: {
                        labels: hasRecData ? statsData.grafico_recepcion_contacto.etiquetas : ['Sin contactos registrados'],
                        datasets: [{
                            data: hasRecData ? statsData.grafico_recepcion_contacto.valores : [1],
                            backgroundColor: hasRecData ? ['#5b9bd5', '#b9b9b9'] : ['#e2e8f0'],
                            borderWidth: 1
                        }]
                    },
                    options: {
                        cutout: '65%',
                        plugins: { legend: { position: 'bottom', labels: { usePointStyle: true, boxWidth: 10 } } }
                    }
                }, 360, 200);

                if (imgRecepcion) {
                    sectionsHTML += `
                        <div class="pdf-card">
                            <div class="pdf-card-header">
                                <div class="pdf-card-title">RECEPCIÓN DEL CONTACTO</div>
                                <div class="pdf-card-sub">Sobre ${totalRec.toLocaleString('es-AR')} que respondieron</div>
                            </div>
                            <div class="pdf-img-wrap"><img src="${imgRecepcion}" width="360" height="200" style="width:360px; max-width:100%; height:auto; aspect-ratio:360/200;"></div>
                        </div>
                    `;
                }
            }

            // Tabla Cruzada
            if (statsData.grafico_tabla_cruzada && statsData.grafico_tabla_cruzada.length > 0) {
                let t_nr_m = 0, t_nr_v = 0, t_rb_m = 0, t_rb_v = 0;
                const rows = statsData.grafico_tabla_cruzada.map(f => {
                    const tot_nr = (f.nr_m || 0) + (f.nr_v || 0);
                    const tot_rb = (f.rb_m || 0) + (f.rb_v || 0);
                    t_nr_m += (f.nr_m || 0); t_nr_v += (f.nr_v || 0);
                    t_rb_m += (f.rb_m || 0); t_rb_v += (f.rb_v || 0);
                    return `
                        <tr>
                            <td style="text-align: center; padding: 5px 8px; border-bottom: 1px solid #e2e8f0;">${f.rango}</td>
                            <td style="text-align: center; padding: 5px 8px; border-bottom: 1px solid #e2e8f0;">${f.nr_m || 0}</td>
                            <td style="text-align: center; padding: 5px 8px; border-bottom: 1px solid #e2e8f0;">${f.nr_v || 0}</td>
                            <td style="text-align: center; padding: 5px 8px; border-bottom: 1px solid #e2e8f0; font-weight: bold;">${tot_nr}</td>
                            <td style="text-align: center; padding: 5px 8px; border-bottom: 1px solid #e2e8f0;">${f.rb_m || 0}</td>
                            <td style="text-align: center; padding: 5px 8px; border-bottom: 1px solid #e2e8f0;">${f.rb_v || 0}</td>
                            <td style="text-align: center; padding: 5px 8px; border-bottom: 1px solid #e2e8f0; font-weight: bold;">${tot_rb}</td>
                        </tr>
                    `;
                }).join('');
                const gran_tot_nr = t_nr_m + t_nr_v;
                const gran_tot_rb = t_rb_m + t_rb_v;

                sectionsHTML += `
                    <div class="pdf-card">
                        <div class="pdf-card-header">
                            <div class="pdf-card-title">NO RESPONDIÓ Y RECEPCIÓN BUENA, POR EDAD Y SEXO</div>
                            <div class="pdf-card-sub">Totales sobre el padrón de la comuna</div>
                        </div>
                        <table class="pdf-table" style="text-align:center;">
                            <thead>
                                <tr style="border-bottom: 2px solid #cbd5e1;">
                                    <th rowspan="2" style="text-align:center; vertical-align:middle;">Rango etario</th>
                                    <th colspan="3" style="color:#ed7d31; text-align:center; border-bottom: 1px solid #cbd5e1;">No respondió</th>
                                    <th colspan="3" style="color:#5b9bd5; text-align:center; border-bottom: 1px solid #cbd5e1;">Recepción buena</th>
                                </tr>
                                <tr style="border-bottom: 1px solid #cbd5e1; font-weight:normal; color:#64748b;">
                                    <th style="text-align:center;">Mujeres</th><th style="text-align:center;">Varones</th><th style="text-align:center; font-weight:bold; color:#000;">Total</th>
                                    <th style="text-align:center;">Mujeres</th><th style="text-align:center;">Varones</th><th style="text-align:center; font-weight:bold; color:#000;">Total</th>
                                </tr>
                            </thead>
                            <tbody>${rows}</tbody>
                            <tfoot style="font-weight:bold; border-top:2px solid #334155; background:#f8fafc;">
                                <tr>
                                    <td style="text-align:center; padding:5px 8px;">Total</td>
                                    <td style="text-align:center; padding:5px 8px;">${t_nr_m}</td>
                                    <td style="text-align:center; padding:5px 8px;">${t_nr_v}</td>
                                    <td style="text-align:center; padding:5px 8px;">${gran_tot_nr}</td>
                                    <td style="text-align:center; padding:5px 8px;">${t_rb_m}</td>
                                    <td style="text-align:center; padding:5px 8px;">${t_rb_v}</td>
                                    <td style="text-align:center; padding:5px 8px;">${gran_tot_rb}</td>
                                </tr>
                            </tfoot>
                        </table>
                    </div>
                `;
            }

            // Salto a Página 3
            sectionsHTML += `<div class="html2pdf__page-break"></div>`;
            sectionsHTML += `<div class="pdf-section-title">3. Referencia Política</div>`;

            // Gráfico Referencia Política
            if (statsData.grafico_referencia_politica && statsData.grafico_referencia_politica.datasets && statsData.grafico_referencia_politica.etiquetas?.length > 0) {
                const coloresRef = {
                    "La Cámpora + Aliados": "#4ba3d7",
                    "NEP + Aliados": "#4a9c67",
                    "PxC": "#8f68a8",
                    "MDF": "#d97706",
                    "La Cámpora - Adherente": "#a9d1e5", "La Cámpora": "#4ba3d7",
                    "Kirchnerismo no Organizado": "#b9b9b9", "NEP": "#4a9c67",
                    "Otros": "#e3e1d6", "Aliados": "#ffc107",
                    "PJ": "#1d4ed8", "MOV. EVITA": "#ea580c",
                    "El Hormiguero": "#dc2626", "PM": "#7c3aed", "NE": "#0d9488",
                    "UyO": "#db2777", "SOMOS BARRIOS DE PIE": "#ca8a04",
                    "Otro espacio (especificar)": "#cbd5e1", "Sin organización": "#94a3b8"
                };
                const imgRef = await renderChartToImage({
                    type: 'bar',
                    data: {
                        labels: statsData.grafico_referencia_politica.etiquetas,
                        datasets: statsData.grafico_referencia_politica.datasets.map(ds => ({
                            label: ds.label,
                            data: ds.data,
                            backgroundColor: coloresRef[ds.label] || '#cccccc',
                            maxBarThickness: 30
                        }))
                    },
                    options: {
                        scales: {
                            x: { stacked: true, grid: { display: false } },
                            y: { stacked: true, border: { dash: [4, 4] } }
                        },
                        plugins: { legend: { position: 'top', align: 'end', labels: { usePointStyle: true, boxWidth: 10 } } }
                    }
                }, 680, 280);

                if (imgRef) {
                    sectionsHTML += `
                        <div class="pdf-card">
                            <div class="pdf-card-header">
                                <div class="pdf-card-title">REFERENCIA POLÍTICA / ORGANIZACIÓN</div>
                                <div class="pdf-card-sub">Apilado por circuito</div>
                            </div>
                            <div class="pdf-img-wrap"><img src="${imgRef}" width="680" height="280" style="width:100%; height:auto; aspect-ratio:680/280;"></div>
                        </div>
                    `;
                }
            }

        } else {
            // BÁSICA
            sectionsHTML += `<div class="pdf-section-title">1. Padrón Territorial</div>`;

            // Gráfico Edades
            if (statsData.grafico_edades && statsData.grafico_edades.etiquetas) {
                const totM = (statsData.grafico_edades.mujeres || []).reduce((a,b) => a + b, 0);
                const totV = (statsData.grafico_edades.varones || []).reduce((a,b) => a + b, 0);
                const imgEdades = await renderChartToImage({
                    type: 'bar',
                    data: {
                        labels: statsData.grafico_edades.etiquetas,
                        datasets: [
                            { label: 'Mujeres', data: statsData.grafico_edades.mujeres, backgroundColor: '#388e3c' },
                            { label: 'Varones', data: statsData.grafico_edades.varones, backgroundColor: '#7e57c2' }
                        ]
                    },
                    options: {
                        scales: { x: { stacked: true }, y: { stacked: true } },
                        plugins: { legend: { position: 'top', align: 'end' } }
                    }
                }, 680, 240);

                if (imgEdades) {
                    sectionsHTML += `
                        <div class="pdf-card">
                            <div class="pdf-card-header">
                                <div class="pdf-card-title">AFILIADOS POR GRUPO ETARIO</div>
                                <div class="pdf-card-sub">Cinco grupos separados por sexo</div>
                            </div>
                            <div style="display:flex; gap:16px; margin-bottom:8px; font-size:12px;">
                                <span style="color:#2e7d32; font-weight:600;">● Total mujeres: ${totM.toLocaleString('es-AR')}</span>
                                <span style="color:#6a1b9a; font-weight:600;">● Total varones: ${totV.toLocaleString('es-AR')}</span>
                            </div>
                            <div class="pdf-img-wrap"><img src="${imgEdades}" width="680" height="240" style="width:100%; height:auto; aspect-ratio:680/240;"></div>
                        </div>
                    `;
                }
            }

            // Gráfico Circuitos
            if (statsData.grafico_circuitos && statsData.grafico_circuitos.etiquetas?.length > 0) {
                const imgCircuitos = await renderChartToImage({
                    type: 'bar',
                    data: {
                        labels: statsData.grafico_circuitos.etiquetas,
                        datasets: [
                            { label: 'Contactados', data: statsData.grafico_circuitos.contactados, backgroundColor: '#4ba3d7', barThickness: 24 },
                            { label: 'No contactados', data: statsData.grafico_circuitos.no_contactados, backgroundColor: '#b9b9b9', barThickness: 24 }
                        ]
                    },
                    options: {
                        scales: {
                            x: { stacked: true, grid: { display: false } },
                            y: { stacked: true, border: { dash: [4, 4] }, grid: { color: '#eeeeee' } }
                        },
                        plugins: { legend: { position: 'top', align: 'end', labels: { usePointStyle: true, boxWidth: 10 } } }
                    }
                }, 680, 250);

                if (imgCircuitos) {
                    sectionsHTML += `
                        <div class="pdf-card">
                            <div class="pdf-card-header">
                                <div class="pdf-card-title">DISTRIBUCIÓN POR CIRCUITO</div>
                                <div class="pdf-card-sub">Circuitos asignados a la básica</div>
                            </div>
                            <div class="pdf-img-wrap"><img src="${imgCircuitos}" width="680" height="250" style="width:100%; height:auto; aspect-ratio:680/250;"></div>
                        </div>
                    `;
                }
            }

            // Salto a Página 2
            sectionsHTML += `<div class="html2pdf__page-break"></div>`;
            sectionsHTML += `<div class="pdf-section-title">2. Gestión de Contacto</div>`;

            // Gráfico Estado
            if (statsData.grafico_estado_contacto && statsData.grafico_estado_contacto.valores) {
                const totalEstado = statsData.grafico_estado_contacto.valores.reduce((a,b) => a + b, 0);
                const coloresEstado = { 'Contactado': '#5b9bd5', 'No respondió': '#ed7d31', 'No vive más ahí': '#a54452' };
                let estadoCardContent = '';

                if (totalEstado > 0) {
                    const imgEstado = await renderChartToImage({
                        type: 'bar',
                        data: {
                            labels: [''],
                            datasets: statsData.grafico_estado_contacto.etiquetas.map((etiq, idx) => ({
                                label: etiq,
                                data: [statsData.grafico_estado_contacto.valores[idx]],
                                backgroundColor: coloresEstado[etiq] || '#cccccc',
                                barThickness: 45
                            }))
                        },
                        options: {
                            indexAxis: 'y',
                            scales: { x: { stacked: true, display: false }, y: { stacked: true, display: false } },
                            plugins: { legend: { position: 'top', align: 'start', labels: { usePointStyle: true, boxWidth: 10 } } }
                        }
                    }, 680, 140);

                    if (imgEstado) {
                        estadoCardContent = `<div class="pdf-img-wrap"><img src="${imgEstado}" width="680" height="140" style="width:100%; height:auto; aspect-ratio:680/140;"></div>`;
                    }
                } else {
                    estadoCardContent = `
                        <div style="text-align: center; padding: 20px 12px; background: #f8fafc; border-radius: 6px; border: 1px dashed #cbd5e1; color: #64748b; font-size: 11px; margin-top: 6px;">
                            Sin intentos de contacto registrados aún
                        </div>
                    `;
                }

                sectionsHTML += `
                    <div class="pdf-card">
                        <div class="pdf-card-header">
                            <div class="pdf-card-title">ESTADO DEL CONTACTO</div>
                            <div class="pdf-card-sub">Sobre ${totalEstado.toLocaleString('es-AR')} intentos de contacto</div>
                        </div>
                        ${estadoCardContent}
                    </div>
                `;
            }

            // Gráfico Recepción
            if (statsData.grafico_recepcion_contacto && statsData.grafico_recepcion_contacto.valores) {
                const totalRec = statsData.grafico_recepcion_contacto.valores.reduce((a,b) => a + b, 0);
                const hasRecData = totalRec > 0;
                const imgRecepcion = await renderChartToImage({
                    type: 'doughnut',
                    data: {
                        labels: hasRecData ? statsData.grafico_recepcion_contacto.etiquetas : ['Sin contactos registrados'],
                        datasets: [{
                            data: hasRecData ? statsData.grafico_recepcion_contacto.valores : [1],
                            backgroundColor: hasRecData ? ['#5b9bd5', '#b9b9b9'] : ['#e2e8f0'],
                            borderWidth: 1
                        }]
                    },
                    options: {
                        cutout: '65%',
                        plugins: { legend: { position: 'bottom', labels: { usePointStyle: true, boxWidth: 10 } } }
                    }
                }, 360, 200);

                if (imgRecepcion) {
                    sectionsHTML += `
                        <div class="pdf-card">
                            <div class="pdf-card-header">
                                <div class="pdf-card-title">RECEPCIÓN DEL CONTACTO</div>
                                <div class="pdf-card-sub">Sobre ${totalRec.toLocaleString('es-AR')} que respondieron</div>
                            </div>
                            <div class="pdf-img-wrap"><img src="${imgRecepcion}" width="360" height="200" style="width:360px; max-width:100%; height:auto; aspect-ratio:360/200;"></div>
                        </div>
                    `;
                }
            }
        }

        // 4. Header del reporte
        let titleReporte = comunaFiltroAdmin
            ? `Partido Justicialista · CABA · Comuna ${comunaFiltroAdmin}`
            : 'Partido Justicialista · CABA';
        if (isComuna) {
            titleReporte = basicaFiltroComuna
                ? `Partido Justicialista · Comuna ${meData.comuna} · ${basicaFiltroComuna.nombre}`
                : `Partido Justicialista · Comuna ${meData.comuna}`;
        } else if (isBasica) {
            titleReporte = `Partido Justicialista · ${meData.nombre || 'Básica'}`;
        }

        const fechaFmt = new Date().toLocaleDateString('es-AR', {
            day: '2-digit', month: '2-digit', year: 'numeric',
            hour: '2-digit', minute: '2-digit'
        });

        const headerHTML = `
            <div style="border-bottom: 2px solid #0077b6; padding-bottom: 12px; margin-bottom: 20px; display: flex; justify-content: space-between; align-items: flex-end;">
                <div>
                    <div style="font-size: 20px; font-weight: 800; color: #0077b6; text-transform: uppercase; letter-spacing: 0.5px;">
                        ${titleReporte}
                    </div>
                    <div style="font-size: 13px; color: #475569; font-weight: 600; margin-top: 2px;">
                        Reporte de Estadísticas y Relevamiento Territorial
                    </div>
                </div>
                <div style="text-align: right; font-size: 11px; color: #64748b;">
                    <div>Generado el <strong>${fechaFmt} hs</strong></div>
                    <div style="color: #0077b6; font-weight: 600; font-size: 10px; margin-top: 2px;">PJ CABA · Sistema de Relevamiento</div>
                </div>
            </div>
        `;

        // 5. HTML de KPIs
        let kpisHTML = '';
        if (kpisData) {
            kpisHTML = `
                <div class="pdf-kpis-grid">
                    <div class="pdf-kpi-card">
                        <div class="pdf-kpi-lbl">AFILIADOS</div>
                        <div class="pdf-kpi-num">${Number(kpisData.total_afiliados || 0).toLocaleString('es-AR')}</div>
                        <div class="pdf-kpi-sub">Total sobre el padrón</div>
                    </div>
                    <div class="pdf-kpi-card">
                        <div class="pdf-kpi-lbl">COBERTURA</div>
                        <div class="pdf-kpi-num">${kpisData.porcentaje_contacto || 0}%</div>
                        <div class="pdf-kpi-sub">${Number(kpisData.total_contactados || 0).toLocaleString('es-AR')} de ${Number(kpisData.total_afiliados || 0).toLocaleString('es-AR')} afiliados</div>
                    </div>
                    <div class="pdf-kpi-card">
                        <div class="pdf-kpi-lbl">AFINIDAD POLÍTICA</div>
                        <div class="pdf-kpi-num">${kpisData.porcentaje_afiliacion || 0}%</div>
                        <div class="pdf-kpi-sub">${Number(kpisData.total_afiliacion_politica || 0).toLocaleString('es-AR')} con afiliación (padrón + contactos)</div>
                    </div>
                </div>
            `;
        }

        // 6. Construir elemento contenedor
        const reportDiv = document.createElement('div');
        reportDiv.className = 'reporte-pdf-render';
        reportDiv.innerHTML = `
            <style>
                .reporte-pdf-render {
                    width: 100%;
                    max-width: 100%;
                    background: #ffffff;
                    color: #1e293b;
                    font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif;
                    padding: 10px 14px;
                    margin: 0;
                    box-sizing: border-box;
                }
                .pdf-kpis-grid {
                    display: flex;
                    gap: 12px;
                    margin-bottom: 16px;
                }
                .pdf-kpi-card {
                    flex: 1;
                    background: #f0f9ff;
                    border: 1px solid #bae6fd;
                    border-radius: 8px;
                    padding: 10px;
                    text-align: center;
                }
                .pdf-kpi-lbl {
                    font-size: 11px;
                    font-weight: 700;
                    color: #0369a1;
                    text-transform: uppercase;
                    margin-bottom: 4px;
                }
                .pdf-kpi-num {
                    font-size: 22px;
                    font-weight: 800;
                    color: #0077b6;
                    line-height: 1.1;
                }
                .pdf-kpi-sub {
                    font-size: 10px;
                    color: #64748b;
                    margin-top: 4px;
                }
                .pdf-section-title {
                    background: #edf8fd;
                    color: #0077b6;
                    padding: 7px 12px;
                    border-left: 4px solid #0077b6;
                    font-size: 14px;
                    font-weight: bold;
                    margin: 16px 0 12px 0;
                    border-radius: 0 4px 4px 0;
                }
                .pdf-card {
                    border: 1px solid #e2e8f0;
                    border-radius: 8px;
                    padding: 12px;
                    margin-bottom: 14px;
                    background: #ffffff;
                }
                .pdf-card-header {
                    margin-bottom: 6px;
                }
                .pdf-card-title {
                    font-size: 12px;
                    font-weight: 700;
                    color: #0f172a;
                }
                .pdf-card-sub {
                    font-size: 10px;
                    color: #64748b;
                }
                .pdf-img-wrap {
                    text-align: center;
                    margin-top: 6px;
                }
                .pdf-img-wrap img {
                    max-width: 100%;
                    height: auto;
                    display: block;
                    margin: 0 auto;
                }
                .pdf-table {
                    width: 100%;
                    border-collapse: collapse;
                    font-size: 10.5px;
                    margin-top: 6px;
                }
                .pdf-table th {
                    background: #f1f5f9;
                    color: #334155;
                    padding: 5px 8px;
                    border-bottom: 2px solid #cbd5e1;
                    font-weight: 700;
                }
                .pdf-table td {
                    padding: 5px 8px;
                    border-bottom: 1px solid #e2e8f0;
                    color: #334155;
                }
                .pdf-table tr:nth-child(even) td {
                    background: #f8fafc;
                }
            </style>
            ${headerHTML}
            ${kpisHTML}
            ${sectionsHTML}
        `;

        // Ubicar en contenedor offscreen completamente fuera de pantalla para calcular estilos sin flash visible
        stagingContainer = document.createElement('div');
        stagingContainer.id = 'pdf-staging-container';
        stagingContainer.style.position = 'fixed';
        stagingContainer.style.left = '-10000px';
        stagingContainer.style.top = '0';
        stagingContainer.style.width = '720px';
        stagingContainer.style.zIndex = '-9999';
        stagingContainer.style.opacity = '0';
        stagingContainer.style.pointerEvents = 'none';

        stagingContainer.appendChild(reportDiv);
        document.body.appendChild(stagingContainer);

        // Esperar a que las imágenes insertadas estén completamente decodificadas y listas
        const imgs = Array.from(reportDiv.querySelectorAll('img'));
        if (imgs.length > 0) {
            await Promise.all(imgs.map(img => {
                if (img.complete && img.naturalHeight !== 0) return Promise.resolve();
                return new Promise(resolve => {
                    img.onload = () => resolve();
                    img.onerror = () => resolve();
                    setTimeout(resolve, 500);
                });
            }));
        }

        // Guardar scroll actual y mover temporalmente a (0,0) para evitar que html2canvas desplace el canvas
        prevScrollX = window.scrollX || window.pageXOffset || 0;
        prevScrollY = window.scrollY || window.pageYOffset || 0;
        hasScrolled = true;
        window.scrollTo(0, 0);

        const now = new Date();
        const dateStr = `${now.getFullYear()}${String(now.getMonth()+1).padStart(2,'0')}${String(now.getDate()).padStart(2,'0')}_${String(now.getHours()).padStart(2,'0')}${String(now.getMinutes()).padStart(2,'0')}`;
        const pdfFileName = `reporte_estadisticas_${dateStr}.pdf`;

        if (typeof html2pdf !== 'undefined') {
            const opt = {
                margin: [8, 8, 8, 8],
                filename: pdfFileName,
                image: { type: 'jpeg', quality: 0.98 },
                html2canvas: {
                    scale: 2,
                    useCORS: true,
                    logging: false,
                    backgroundColor: '#ffffff'
                },
                jsPDF: { unit: 'mm', format: 'a4', orientation: 'portrait' },
                pagebreak: { mode: ['legacy'] }
            };
            const worker = html2pdf().set(opt).from(reportDiv);
            await worker.toContainer();
            if (worker.prop && worker.prop.container) {
                const clonedImgs = Array.from(worker.prop.container.querySelectorAll('img'));
                if (clonedImgs.length > 0) {
                    await Promise.all(clonedImgs.map(img => {
                        if (img.complete && img.naturalHeight !== 0) return Promise.resolve();
                        if (typeof img.decode === 'function') {
                            return img.decode().catch(() => {});
                        }
                        return new Promise(resolve => {
                            img.onload = () => resolve();
                            img.onerror = () => resolve();
                            setTimeout(resolve, 500);
                        });
                    }));
                }
            }
            await worker.save();
        } else {
            console.warn('html2pdf no está cargado.');
            alert('No se pudo cargar la librería para exportar a PDF.');
        }

    } catch (error) {
        console.error('Error al generar PDF:', error);
        alert('Error al generar el reporte en PDF: ' + error.message);
    } finally {
        if (hasScrolled) {
            window.scrollTo(prevScrollX, prevScrollY);
        }
        if (stagingContainer && stagingContainer.parentNode) {
            stagingContainer.remove();
        }
        if (btn) {
            btn.disabled = false;
            btn.innerHTML = originalText;
        }
    }
}

function filterAndGoToPadron(circuito) {
    showPage('padron');
    document.getElementById('filtCircuito').value = circuito;
    filterPadron();
}