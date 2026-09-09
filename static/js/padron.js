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
    'NO RESPONDIÓ PERO DEJAMOS LA CARTA': 'badge-yellow',
    'PUDIMOS CONTACTAR (MALA RECEPCIÓN)': 'badge-red',
    'PUDIMOS CONTACTAR (BUENA RECEPCIÓN)': 'badge-green',
    'NO VIVE MÁS ACÁ': 'badge-gray',
    'ENTREGAMOS CARNET': 'badge-blue'
    };
    const tipoShort = {
    'NO RESPONDIÓ PERO DEJAMOS LA CARTA': 'No respondió',
    'PUDIMOS CONTACTAR (MALA RECEPCIÓN)': 'Mala rec.',
    'PUDIMOS CONTACTAR (BUENA RECEPCIÓN)': 'Buena rec.',
    'NO VIVE MÁS ACÁ': 'No vive acá',
    'ENTREGAMOS CARNET': 'Carnet ✓'
    };

    let html = '';
    slice.forEach(a => {
        try{
            const lastSeg = a.seguimientos.length > 0 ? a.seguimientos[a.seguimientos.length - 1] : null;
            // Fíjate que ahora dice lastSeg.tipo_contacto en vez de lastSeg.tipo
            const badge = lastSeg 
            ? `<span class="badge ${tipoBadge[lastSeg.tipo] || 'badge-gray'}">${tipoShort[lastSeg.tipo] || lastSeg.tipo}</span>` 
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

function openModal(id) {
    const a = PADRON.find(x => x.id === id);
    if (!a) return;
    selectedAfiliadoId = id;

    document.getElementById('modalNombre').textContent = `${a.apellido}, ${a.nombre}`;
    document.getElementById('mDNI').textContent = a.dni;
    document.getElementById('mMail').textContent = a.mail || '—';
    document.getElementById('mDomicilio').textContent = a.domicilio;
    document.getElementById('mPisoDepto').textContent = a.pisoDpto ||  '—';
    document.getElementById('mBarrio').textContent = a.barrio;
    document.getElementById('mCircuito').textContent = `${a.circuito} — Comuna ${a.comuna}`;
    document.getElementById('mTelefono').textContent = a.telefono || '—';
    document.getElementById('mNacimiento').textContent = formatearFecha(a.nacimiento);
    document.getElementById('mOrgPadron').textContent = a.organizacion || '—';

    // Historial
    const hist = a.seguimientos;
    if (hist.length === 0) {
        document.getElementById('modalHistorial').innerHTML = '<p style="color:var(--gray-400); font-size:0.85rem;">Sin seguimientos registrados.</p>';
    } else {
        document.getElementById('modalHistorial').innerHTML = [...hist].reverse().map(s => `
        <div class="historial-item">
            <div class="historial-meta">
                <span>📅 ${formatearFecha(s.fecha)}</span>
                <span>👤 ${s.operador}</span>
            </div>
            
            <div style="font-weight:600; margin-bottom:3px;">${s.tipo}</div>
            
            ${s.carnet ? `<div style="font-size:0.78rem;">Carnet: ${s.carnet}</div>` : ''}
            
            ${s.telefono ? `<div style="font-size:0.78rem;">Tel: ${s.telefono}</div>` : ''}
            
            ${s.observaciones ? `<div style="font-size:0.78rem; color:var(--gray-600); margin-top:4px;">${s.observaciones}</div>` : ''}
        </div>
        `).join('');
    }

    // Reset form
    ['mOperador', 'mTelefonoNew', 'mObservaciones'].forEach(id => document.getElementById(id).value = '');
    document.getElementById('mTipoContacto').value = '';
    document.getElementById('mOrganizacion').value = '';
    document.getElementById('mCarnet').value = '';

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
    if (!selectedAfiliadoId) return;
    const operador = document.getElementById('mOperador').value.trim();
    const tipo     = document.getElementById('mTipoContacto').value;
    if (!operador || !tipo) {
    alert('Por favor completá el nombre del compañero/a y el tipo de contacto.');
    return;
    }
    const a      = PADRON.find(x => x.id === selectedAfiliadoId);
    const tel    = document.getElementById('mTelefonoNew').value.trim();
    const org    = document.getElementById('mOrganizacion').value;
    const carnet = document.getElementById('mCarnet').value;
    const obs    = document.getElementById('mObservaciones').value.trim();
    const fecha  = fmtDate(new Date());

    const seg = { fecha, operador, tipo, organizacion: org, carnet, telefono: tel, observaciones: obs };

    try {
        const res = await fetch('/seguimiento', {
            method:  'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            body:    JSON.stringify({
            action:      'guardarSeguimiento',
            dni:         a.dni,
            seguimiento: seg
            })
        });

        if (!res.ok) {
            const error_crudo = await res.text();
            console.error("Error devuelto por la API:", error_crudo);
            alert("Hubo un error al guardar. Revisá la consola (F12).");
            return;
        }

        const data = await res.json();
        console.log("¡Guardado con exito!", data);
    } catch (error) {
        console.error("Fallo la conexión con el servidor:", error);
    }

    // Actualizar en memoria para refrescar la vista sin recargar
    a.seguimientos.push(seg);
    a.ultimoContacto = fecha;
    a.ultimoTipo     = tipo;
    a.ultimoOperador = operador;
    if (org)    a.organizacion  = org;
    if (carnet) a.quiereCarnet  = carnet;
    if (tel)    a.telefono      = tel;

    closeModal();
    renderPadron();
    if (document.getElementById('page-inicio').classList.contains('active')) renderInicio();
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