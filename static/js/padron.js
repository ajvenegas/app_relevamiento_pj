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
        if (!a.seguimientos.some(s => (s.resultado_contacto || s.tipo) === contacto)) return false;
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

        let kpisData = null;
        try {
            const resKpis = await fetch('/kpis', { cache: 'no-store' });
            if (resKpis.ok) kpisData = await resKpis.json();
        } catch(e) { console.warn('Error fetching /kpis:', e); }

        // 2. Obtener estadísticas correspondientes al rol
        let statsData = {};
        try {
            let statsUrl = '/estadisticas_admin';
            if (isComuna) statsUrl = '/estadisticas_comuna';
            if (isBasica) statsUrl = '/estadisticas_basica';

            const resStats = await fetch(statsUrl, { cache: 'no-store' });
            if (resStats.ok) statsData = await resStats.json();
        } catch(e) { console.warn('Error fetching stats:', e); }

        // 3. Renderizar gráficos como imágenes nítidas
        let sectionsHTML = '';

        if (isAdmin) {
            // ADMIN
            sectionsHTML += `<div class="pdf-section-title">1. Estado General CABA</div>`;

            // Gráfico 1: Ranking Comunas
            if (statsData.grafico_ranking_comuna && statsData.grafico_ranking_comuna.length > 0) {
                const imgRanking = await renderChartToImage({
                    type: 'bar',
                    data: {
                        labels: statsData.grafico_ranking_comuna.map(d => `Comuna ${d.comuna}`),
                        datasets: [{
                            label: '% Contactados',
                            data: statsData.grafico_ranking_comuna.map(d => d.porcentaje),
                            backgroundColor: '#5BC4F5',
                            barThickness: 12,
                            borderRadius: 2
                        }]
                    },
                    options: {
                        indexAxis: 'y',
                        plugins: { legend: { display: false } },
                        scales: {
                            x: { min: 0, max: 100, ticks: { stepSize: 25, callback: (v) => `${v}%` }, grid: { borderDash: [4, 4] } },
                            y: { grid: { display: false } }
                        }
                    }
                }, 680, 290);

                if (imgRanking) {
                    sectionsHTML += `
                        <div class="pdf-card">
                            <div class="pdf-card-header">
                                <div class="pdf-card-title">RANKING DE COMUNAS POR % CONTACTADOS</div>
                                <div class="pdf-card-sub">de mayor a menor</div>
                            </div>
                            <div class="pdf-img-wrap"><img src="${imgRanking}"></div>
                        </div>
                    `;
                }
            }

            // Gráfico 2: Afiliados por Comuna
            if (statsData.grafico_cantidad_afiliados && statsData.grafico_cantidad_afiliados.length > 0) {
                const imgAfiliados = await renderChartToImage({
                    type: 'bar',
                    data: {
                        labels: statsData.grafico_cantidad_afiliados.map(d => `C${d.comuna}`),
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
                            x: { title: { display: true, text: 'Comuna' }, grid: { display: false } },
                            y: { beginAtZero: true, grid: { borderDash: [4, 4] } }
                        }
                    }
                }, 680, 260);

                if (imgAfiliados) {
                    sectionsHTML += `
                        <div class="pdf-card">
                            <div class="pdf-card-header">
                                <div class="pdf-card-title">AFILIADOS POR COMUNA</div>
                                <div class="pdf-card-sub">tamaño del padrón</div>
                            </div>
                            <div class="pdf-img-wrap"><img src="${imgAfiliados}"></div>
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
                            <div class="pdf-img-wrap"><img src="${imgEdades}"></div>
                        </div>
                    `;
                }
            }

            // Gráfico 4: Estado Contacto por Comuna
            if (statsData.grafico_estado_contacto && statsData.grafico_estado_contacto.length > 0) {
                const totalContactos = statsData.grafico_estado_contacto.reduce((acc, obj) => acc + (obj.contactado || 0) + (obj.no_respondio || 0) + (obj.no_vive_mas_ahi || 0), 0);
                const imgEstadoComuna = await renderChartToImage({
                    type: 'bar',
                    data: {
                        labels: statsData.grafico_estado_contacto.map(d => `C${d.comuna}`),
                        datasets: [
                            { label: 'Contactado', data: statsData.grafico_estado_contacto.map(d => d.contactado || 0), backgroundColor: '#56A8D6', maxBarThickness: 30 },
                            { label: 'No respondió', data: statsData.grafico_estado_contacto.map(d => d.no_respondio || 0), backgroundColor: '#C88D33', maxBarThickness: 30 },
                            { label: 'No vive más ahí', data: statsData.grafico_estado_contacto.map(d => d.no_vive_mas_ahi || 0), backgroundColor: '#863935', maxBarThickness: 30 }
                        ]
                    },
                    options: {
                        scales: {
                            x: { stacked: true, title: { display: true, text: 'Comuna' }, grid: { display: false } },
                            y: { stacked: true, beginAtZero: true, grid: { borderDash: [4, 4] } }
                        },
                        plugins: { legend: { position: 'top', align: 'end', labels: { usePointStyle: true, boxWidth: 10 } } }
                    }
                }, 680, 280);

                if (imgEstadoComuna) {
                    sectionsHTML += `
                        <div class="pdf-card">
                            <div class="pdf-card-header">
                                <div class="pdf-card-title">ESTADO DEL CONTACTO POR COMUNA</div>
                                <div class="pdf-card-sub">Sobre ${totalContactos.toLocaleString('es-AR')} intentos de contacto</div>
                            </div>
                            <div class="pdf-img-wrap"><img src="${imgEstadoComuna}"></div>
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
                    "La Cámpora - Adherente": "#a9d1e5", "La Cámpora": "#4ba3d7",
                    "Kirchnerismo no Organizado": "#b9b9b9", "NEP": "#4a9c67",
                    "Otros": "#e3e1d6", "PxC": "#8f68a8", "Aliados": "#ffc107"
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
                                <div class="pdf-card-sub">Apilado por comuna</div>
                            </div>
                            <div class="pdf-img-wrap"><img src="${imgRef}"></div>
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
                            <div class="pdf-card-title">RANKING DE COMUNAS POR % AFINES</div>
                            <div class="pdf-card-sub">Cámpora + PxC + NEP + Adherente, sobre contactados</div>
                        </div>
                        <table class="pdf-table">
                            <thead>
                                <tr>
                                    <th style="text-align: left; padding: 5px 8px; background: #f1f5f9; border-bottom: 2px solid #cbd5e1;">Comuna</th>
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
            sectionsHTML += `<div class="pdf-section-title">1. Padrón de la Comuna</div>`;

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
                            <div class="pdf-img-wrap"><img src="${imgEdades}"></div>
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
                            <div class="pdf-img-wrap"><img src="${imgCircuitos}"></div>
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
                        estadoCardContent = `<div class="pdf-img-wrap"><img src="${imgEstado}"></div>`;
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
                            <div class="pdf-img-wrap"><img src="${imgRecepcion}"></div>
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
                    "La Cámpora - Adherente": "#a9d1e5", "La Cámpora": "#4ba3d7",
                    "Kirchnerismo no Organizado": "#b9b9b9", "NEP": "#4a9c67",
                    "Otros": "#e3e1d6", "PxC": "#8f68a8", "Aliados": "#ffc107"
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
                            <div class="pdf-img-wrap"><img src="${imgRef}"></div>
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
                            <div class="pdf-img-wrap"><img src="${imgEdades}"></div>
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
                            <div class="pdf-img-wrap"><img src="${imgCircuitos}"></div>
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
                        estadoCardContent = `<div class="pdf-img-wrap"><img src="${imgEstado}"></div>`;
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
                            <div class="pdf-img-wrap"><img src="${imgRecepcion}"></div>
                        </div>
                    `;
                }
            }
        }

        // 4. Header del reporte
        let titleReporte = 'Partido Justicialista · CABA';
        if (isComuna) {
            titleReporte = `Partido Justicialista · Comuna ${meData.comuna}`;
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
                        <div class="pdf-kpi-sub">Sobre el total de contactados</div>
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
            await html2pdf().set(opt).from(reportDiv).save();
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