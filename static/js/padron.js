function initPadronFilters() {

    const barrios = [...new Set(PADRON.map(a => a.barrio))].sort();
    const bEl = document.getElementById('filtBarrio');
    barrios.forEach(b => { const o = document.createElement('option'); o.value = b; o.textContent = b; bEl.appendChild(o); });

    const circuitos = [...new Set(PADRON.map(a => a.circuito))].sort();
    const circEl = document.getElementById('filtCircuito');
    circuitos.forEach(c => { const o = document.createElement('option'); o.value = c; o.textContent = 'Circuito ' + c; circEl.appendChild(o); });

    const orgEl = document.getElementById('filtOrganizacion');
    if (orgEl) {
    const organizaciones = [...new Set(PADRON.map(a => a.organizacion || a.Organizacion).filter(Boolean))].sort();
    organizaciones.forEach(org => { const o = document.createElement('option'); o.value = org; o.textContent = org; orgEl.appendChild(o); });
    }

}

function filterPadron() {
    const search = document.getElementById('searchInput').value.toLowerCase().trim();
    const barrio = document.getElementById('filtBarrio').value;
    const circuito = document.getElementById('filtCircuito').value;
    const contacto = document.getElementById('filtContacto').value;
    const orgEl = document.getElementById('filtOrganizacion');
    const organizacion = orgEl ? orgEl.value : '';


    filteredPadron = PADRON.filter(a => {
    if (search) {
        const fullName = (a.apellido + ' ' + a.nombre).toLowerCase();
        if (!fullName.includes(search) && !a.dni.includes(search)) return false;
    }
    if (barrio && a.barrio !== barrio) return false;
    if (circuito && a.circuito !== circuito) return false;
    if (organizacion) {
        const aOrg = a.organizacion || a.Organizacion || '';
        if (aOrg !== organizacion) return false;
    }
    if (contacto === 'sin_contacto' && a.seguimientos.length > 0) return false;
    if (contacto && contacto !== 'sin_contacto') {
        if (!a.seguimientos.some(s => s.tipo === contacto)) return false;
    }
    return true;
    });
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

    filteredPadron = [...PADRON];
    currentPage = 1;
    renderPadron();
}

async function renderPadron() {
    const total = filteredPadron.length;
    const totalPages = Math.ceil(total / PAGE_SIZE);
    const start = (currentPage - 1) * PAGE_SIZE;
    const end = Math.min(start + PAGE_SIZE, total);
    const slice = filteredPadron.slice(start, end);

    document.getElementById('padronInfo').textContent = `Mostrando ${start + 1}–${end} de ${total} afiliados`;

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
            const orgBadge = a.organizacion ? `<span class="badge badge-purple" title="${a.organizacion}">${a.organizacion.split(' ')[0]}</span>` : '—';
            html += `<tr>
            <td style="cursor:pointer; font-weight:600;" onclick="openModal(${a.id})">${a.apellido}, ${a.nombre}</td>
            <td>${a.dni}</td>
            <td style="font-size:0.8rem;">${a.domicilio}</td>
            <td>${a.pisoDpto}</td>
            <td>${a.barrio}</td>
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

    document.getElementById('padronBody').innerHTML = html || '<tr><td colspan="8"><div class="empty-state"><div class="icon">🔍</div><p>No se encontraron afiliados</p></div></td></tr>';

    // Pagination
    let pages = '';
    const range = 2;
    const prev = `<button class="page-btn" onclick="goPage(${currentPage - 1})" ${currentPage === 1 ? 'disabled' : ''}>‹</button>`;
    const next = `<button class="page-btn" onclick="goPage(${currentPage + 1})" ${currentPage === totalPages ? 'disabled' : ''}>›</button>`;
    pages += prev;
    for (let p = 1; p <= totalPages; p++) {
        if (p === 1 || p === totalPages || (p >= currentPage - range && p <= currentPage + range)) {
            pages += `<button class="page-btn ${p === currentPage ? 'active' : ''}" onclick="goPage(${p})">${p}</button>`;
        } else if (p === currentPage - range - 1 || p === currentPage + range + 1) {
            pages += `<span style="padding:0 4px;color:var(--gray-400)">…</span>`;
        }
    }
    pages += next;
    pages += `<span class="page-info">Pág. ${currentPage} / ${totalPages || 1}</span>`;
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
    const lastSeg = hist.length > 0 ? hist[hist.length - 1] : null;

    // Lógica de prioridad: Si hay dato en el último seguimiento, lo usamos. Si no, usamos el del padrón.
    const telEfectivo = (lastSeg && lastSeg.telefono) 
        ? `<span style="color:var(--primary-color); font-weight:600;">${lastSeg.telefono} 🔄</span>` 
        : (a.telefono || '—');
    
    const orgEfectiva = (lastSeg && lastSeg.organizacion) ? lastSeg.organizacion : (a.organizacion || '—');
    const vinculoEfectivo = (lastSeg && lastSeg.vinculo) ? lastSeg.vinculo : '—';
    const gremioEfectivo = (lastSeg && lastSeg.referencia_gremial) ? lastSeg.referencia_gremial : '—';

    // 1. Llenar datos fijos y dinámicos
    document.getElementById('modalNombre').textContent = `${a.apellido}, ${a.nombre}`;
    document.getElementById('mDNI').textContent = a.dni;
    document.getElementById('mMail').textContent = (lastSeg && lastSeg.mail) ? lastSeg.mail : (a.mail || '—');
    document.getElementById('mDomicilio').textContent = a.domicilio;
    document.getElementById('mPisoDepto').textContent = a.pisoDpto ||  '—';
    document.getElementById('mBarrio').textContent = a.barrio;
    document.getElementById('mCircuito').textContent = `${a.circuito} — Comuna ${a.comuna}`;
    document.getElementById('mNacimiento').textContent = formatearFecha(a.nacimiento);
    
    // Inyectamos los datos dinámicos
    document.getElementById('mTelefono').innerHTML = telEfectivo;
    document.getElementById('mOrgPadron').textContent = orgEfectiva;
    document.getElementById('mVinculoPadron').textContent = vinculoEfectivo;
    document.getElementById('mGremioPadron').textContent = gremioEfectivo;

    // 2. Llenar el Historial agregando Gremio y Vínculo
    if (hist.length === 0) {
        document.getElementById('modalHistorial').innerHTML = '<p style="color:var(--gray-400); font-size:0.85rem;">Sin seguimientos registrados.</p>';
    } else {
        document.getElementById('modalHistorial').innerHTML = [...hist].reverse().map(s => `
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
            const afiliado = PADRON.find(x => x.dni === dni);
            if (afiliado) {
                if (!afiliado.seguimientos) afiliado.seguimientos = [];
                // Le inyectamos el seguimiento que acabamos de armar
                afiliado.seguimientos.push(payload.seguimiento);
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

// ── EXPORTAR XLSX ────────────────────────────────────────────────────
function exportarPadronXLSX() {
    if (!PADRON.length) { alert('No hay datos para exportar.'); return; }

    // Filas del padrón
    const rowsPadron = PADRON.map(a => ({
    'COMUNA':            a.comuna,
    'BARRIO':            a.barrio,
    'CIRCUITO':          a.circuito,
    'APELLIDO':          a.apellido,
    'NOMBRE':            a.nombre,
    'DNI':               a.dni,
    'GÉNERO':            a.genero,
    'FECHA_NACIMIENTO':  a.nacimiento,
    'FECHA_AFILIACION':  a.afiliacion,
    'DOMICILIO':         a.domicilio,
    'TELÉFONO':          a.telefono,
    'TEL_ALTERNATIVO':   a.telalt,
    'CORREO_ELECT':      a.mail,
    'ORGANIZACIÓN':      a.organizacion,
    'QUIERE_CARNET':     a.quiereCarnet,
    'FECHA_DE_CONTACTO':   a.ultimoContacto || '',
    'TIPO_DE_TIPO':       a.ultimoTipo || '',
    'QUIEN_CARGO':   a.ultimoOperador || '',
    'OBSERVACIONES':   a.observaciones
    }));

    const wb = XLSX.utils.book_new();
    XLSX.utils.book_append_sheet(wb, XLSX.utils.json_to_sheet(rowsPadron), 'Padrón');
    
    XLSX.writeFile(wb, 'padron_relevamiento.xlsx');
}


// ── EXPORTAR PDF ─────────────────────────────────────────────────────
function exportarEstadisticasPDF() {
    if (!PADRON.length) { alert('No hay datos para exportar.'); return; }

    const total       = PADRON.length;
    const contactados = PADRON.filter(a => a.ultimoTipo).length;
    const conCarnet   = PADRON.filter(a => (a.quiereCarnet || '').toUpperCase() === 'SI').length;
    const pctContacto = total > 0 ? Math.round(contactados / total * 100) : 0;

    // Contar por tipo de contacto
    const porTipo = {};
    PADRON.forEach(a => {
    if (a.ultimoTipo) porTipo[a.ultimoTipo] = (porTipo[a.ultimoTipo] || 0) + 1;
    });

    // Contar por barrio
    const porBarrio = {};
    PADRON.forEach(a => {
    if (a.barrio) porBarrio[a.barrio] = (porBarrio[a.barrio] || 0) + 1;
    });
    const topBarrios = Object.entries(porBarrio).sort((a,b) => b[1]-a[1]).slice(0, 5);

    // Contar por organización
    const porOrg = {};
    PADRON.forEach(a => {
    if (a.organizacion) porOrg[a.organizacion] = (porOrg[a.organizacion] || 0) + 1;
    });
    const topOrgs = Object.entries(porOrg).sort((a,b) => b[1]-a[1]).slice(0, 8);

    const fecha = new Date().toLocaleDateString('es-AR', { day:'2-digit', month:'2-digit', year:'numeric' });

    const html = `<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="UTF-8">
<title>Reporte de Relevamiento Territorial</title>
<style>
body { font-family: Arial, sans-serif; color: #1e293b; margin: 0; padding: 24px; font-size: 13px; }
h1 { color: #0077B6; font-size: 20px; margin-bottom: 4px; }
h2 { color: #0077B6; font-size: 15px; border-bottom: 2px solid #009BDF; padding-bottom: 4px; margin-top: 24px; }
.subtitle { color: #64748b; font-size: 12px; margin-bottom: 24px; }
.stats { display: flex; gap: 16px; margin: 16px 0; flex-wrap: wrap; }
.stat { background: #EDF8FD; border-radius: 8px; padding: 14px 20px; flex: 1; min-width: 120px; text-align: center; }
.stat .num { font-size: 28px; font-weight: 700; color: #0077B6; }
.stat .lbl { font-size: 11px; color: #64748b; margin-top: 4px; }
table { width: 100%; border-collapse: collapse; margin-top: 10px; }
th { background: #0077B6; color: white; padding: 7px 10px; text-align: left; font-size: 12px; }
td { padding: 6px 10px; border-bottom: 1px solid #E2E8F0; font-size: 12px; }
tr:nth-child(even) td { background: #F8FAFC; }
.footer { margin-top: 32px; font-size: 10px; color: #94a3b8; text-align: center; border-top: 1px solid #E2E8F0; padding-top: 8px; }
@media print { body { padding: 0; } }
</style>
</head>
<body>
<h1>⭐ Reporte de Relevamiento Territorial — PJ CABA · Comuna 5</h1>
<div class="subtitle">Generado el ${fecha}</div>

<h2>Resumen General</h2>
<div class="stats">
<div class="stat"><div class="num">${total.toLocaleString('es-AR')}</div><div class="lbl">Afiliados en el padrón</div></div>
<div class="stat"><div class="num">${contactados.toLocaleString('es-AR')}</div><div class="lbl">Contactados</div></div>
<div class="stat"><div class="num">${pctContacto}%</div><div class="lbl">Cobertura</div></div>
<div class="stat"><div class="num">${conCarnet.toLocaleString('es-AR')}</div><div class="lbl">Quieren carnet</div></div>
</div>

<h2>Por Tipo de Contacto</h2>
<table>
<tr><th>Tipo</th><th>Cantidad</th><th>%</th></tr>
${Object.entries(porTipo).sort((a,b)=>b[1]-a[1]).map(([tipo, cnt]) =>
`<tr><td>${tipo}</td><td>${cnt.toLocaleString('es-AR')}</td><td>${Math.round(cnt/total*100)}%</td></tr>`
).join('')}
</table>

<h2>Top 5 Barrios</h2>
<table>
<tr><th>Barrio</th><th>Afiliados</th><th>%</th></tr>
${topBarrios.map(([b, cnt]) =>
`<tr><td>${b}</td><td>${cnt.toLocaleString('es-AR')}</td><td>${Math.round(cnt/total*100)}%</td></tr>`
).join('')}
</table>

<h2>Por Organización</h2>
<table>
<tr><th>Organización</th><th>Afiliados</th><th>%</th></tr>
${topOrgs.map(([o, cnt]) =>
`<tr><td>${o}</td><td>${cnt.toLocaleString('es-AR')}</td><td>${Math.round(cnt/total*100)}%</td></tr>`
).join('')}
</table>

<div class="footer">Sistema de Relevamiento Territorial PJ CABA · Comuna 5</div>
</body></html>`;

    const win = window.open('', '_blank');
    win.document.write(html);
    win.document.close();
    setTimeout(() => win.print(), 500);
}

function filterAndGoToPadron(circuito) {
    showPage('padron');
    document.getElementById('filtCircuito').value = circuito;
    filterPadron();
}