// Chart instances to allow destroy/recreate on re-render
let _charts = {};

// Estado global de filtros para gráficos de Inicio
window.filtroComunaAdmin = null;   // null = todas las comunas, 1..15 = comuna específica
window.filtroAgruparRankingAdmin = 'circuito'; // 'circuito' | 'basica' (solo aplica cuando filtroComunaAdmin != null)
window.filtroBasicaComuna = null;  // null = todas las básicas, { id, nombre } = básica específica
window.listaBasicasComuna = [];
window.meDataCache = null;

function destroyChart(id) {
    if (_charts[id]) { _charts[id].destroy(); delete _charts[id]; }
}

// Cerrar dropdowns de filtro al hacer click afuera
document.addEventListener('click', (e) => {
    if (!e.target.closest('.chart-filter-wrapper')) {
        document.querySelectorAll('.chart-filter-dropdown.open').forEach(dd => dd.classList.remove('open'));
    }
});

function toggleDropdownFiltroGraficos(dropdownId, event) {
    if (event) event.stopPropagation();
    const dd = document.getElementById(dropdownId);
    if (!dd) return;
    const isOpen = dd.classList.contains('open');
    document.querySelectorAll('.chart-filter-dropdown.open').forEach(el => el.classList.remove('open'));
    if (!isOpen) {
        dd.classList.add('open');
    }
}

function renderDropdownComunaAdmin() {
    const dd = document.getElementById('dropdownFiltroComunaAdmin');
    const lbl = document.getElementById('lblFiltroComunaAdmin');
    const btn = document.getElementById('btnFiltroComunaAdmin');
    if (!dd) return;

    const actual = window.filtroComunaAdmin;
    if (lbl) {
        lbl.textContent = actual ? `Comuna: Comuna ${actual}` : 'Filtrar por comuna: Todas';
    }
    if (btn) {
        btn.classList.toggle('active-filter', Boolean(actual));
    }

    let html = `
        <button type="button" class="chart-filter-option ${!actual ? 'selected' : ''}" onclick="seleccionarFiltroComunaAdmin(null)">
            <span>Todas las comunas (CABA)</span>
            ${!actual ? '<span>✓</span>' : ''}
        </button>
        <div class="chart-filter-divider"></div>
    `;

    for (let i = 1; i <= 15; i++) {
        const isSel = actual === i;
        html += `
            <button type="button" class="chart-filter-option ${isSel ? 'selected' : ''}" onclick="seleccionarFiltroComunaAdmin(${i})">
                <span>Comuna ${i}</span>
                ${isSel ? '<span>✓</span>' : ''}
            </button>
        `;
    }
    dd.innerHTML = html;
    renderDropdownAgruparAdmin();
}

function renderDropdownAgruparAdmin() {
    const wrapper = document.getElementById('adminAgruparFilterWrapper');
    const dd = document.getElementById('dropdownFiltroAgruparAdmin');
    const lbl = document.getElementById('lblFiltroAgruparAdmin');
    const btn = document.getElementById('btnFiltroAgruparAdmin');
    if (!wrapper || !dd) return;

    const esAdmin = !window.meDataCache || window.meDataCache.comuna == 0;
    const hayComuna = Boolean(window.filtroComunaAdmin) && esAdmin;
    wrapper.style.display = hayComuna ? 'inline-block' : 'none';

    if (!hayComuna) {
        dd.classList.remove('open');
        return;
    }

    const modo = window.filtroAgruparRankingAdmin === 'basica' ? 'basica' : 'circuito';
    if (lbl) {
        lbl.textContent = modo === 'basica' ? 'Agrupar por: Básica' : 'Agrupar por: Circuito';
    }
    if (btn) {
        btn.classList.toggle('active-filter', modo === 'basica');
    }

    dd.innerHTML = `
        <button type="button" class="chart-filter-option ${modo === 'circuito' ? 'selected' : ''}" onclick="seleccionarFiltroAgruparAdmin('circuito')">
            <span>Por circuito</span>
            ${modo === 'circuito' ? '<span>✓</span>' : ''}
        </button>
        <button type="button" class="chart-filter-option ${modo === 'basica' ? 'selected' : ''}" onclick="seleccionarFiltroAgruparAdmin('basica')">
            <span>Por básica</span>
            ${modo === 'basica' ? '<span>✓</span>' : ''}
        </button>
    `;
}

async function seleccionarFiltroAgruparAdmin(modo) {
    window.filtroAgruparRankingAdmin = (modo === 'basica') ? 'basica' : 'circuito';
    const dd = document.getElementById('dropdownFiltroAgruparAdmin');
    if (dd) dd.classList.remove('open');

    renderDropdownAgruparAdmin();
    actualizarTextosAdmin(window.filtroComunaAdmin);
    await dibujarGraficosAdmin();
}

function actualizarTextosAdmin(comunaNum) {
    const elemTitulo = document.getElementById('titulo');
    if (elemTitulo) {
        elemTitulo.textContent = comunaNum
            ? `Partido Justicialista · CABA · Comuna ${comunaNum}`
            : 'Partido Justicialista · CABA';
    }
    const tabBtn1 = document.getElementById('tabBtnEstadoGeneral');
    if (tabBtn1) {
        tabBtn1.textContent = comunaNum
            ? `1. Estado general · Comuna ${comunaNum}`
            : '1. Estado general CABA';
    }
    const esBasica = Boolean(comunaNum && window.filtroAgruparRankingAdmin === 'basica');
    const titRanking = document.getElementById('titulo-ranking-admin');
    if (titRanking) {
        if (!comunaNum) {
            titRanking.textContent = 'RANKING DE COMUNAS POR % CONTACTADOS';
        } else if (esBasica) {
            titRanking.textContent = 'RANKING DE BÁSICAS POR % CONTACTADOS';
        } else {
            titRanking.textContent = 'RANKING DE CIRCUITOS POR % CONTACTADOS';
        }
    }
    const subRanking = document.getElementById('sub-ranking-admin');
    if (subRanking) {
        if (!comunaNum) {
            subRanking.textContent = 'de mayor a menor';
        } else if (esBasica) {
            subRanking.textContent = `Comuna ${comunaNum} · sobre el padrón de la comuna · de mayor a menor`;
        } else {
            subRanking.textContent = `Comuna ${comunaNum} · de mayor a menor`;
        }
    }
    const titAfiliados = document.getElementById('titulo-afiliados-admin');
    if (titAfiliados) {
        titAfiliados.textContent = comunaNum
            ? 'AFILIADOS POR CIRCUITO'
            : 'AFILIADOS POR COMUNA';
    }
    const subAfiliados = document.getElementById('sub-afiliados-admin');
    if (subAfiliados) {
        subAfiliados.textContent = comunaNum
            ? `tamaño del padrón · Comuna ${comunaNum}`
            : 'tamaño del padrón';
    }
    const subEdades = document.getElementById('sub-edades-admin');
    if (subEdades) {
        subEdades.textContent = comunaNum
            ? `Cinco grupos separados por sexo · Comuna ${comunaNum}`
            : 'Cinco grupos separados por sexo';
    }
    const subRef = document.getElementById('sub-referencia-admin');
    if (subRef) {
        subRef.textContent = comunaNum
            ? 'Apilado por circuito'
            : 'Apilado por comuna';
    }
    const titAfines = document.getElementById('titulo-ranking-afines-admin');
    if (titAfines) {
        titAfines.textContent = comunaNum
            ? 'RANKING DE CIRCUITOS POR % AFINES'
            : 'RANKING DE COMUNAS POR % AFINES';
    }
    const thAfines = document.getElementById('th-territorio-afines');
    if (thAfines) {
        thAfines.textContent = comunaNum ? 'Circuito' : 'Comuna';
    }
}

async function seleccionarFiltroComunaAdmin(comunaNum) {
    window.filtroComunaAdmin = comunaNum ? Number(comunaNum) : null;
    if (!window.filtroComunaAdmin) {
        window.filtroAgruparRankingAdmin = 'circuito';
    }
    const dd = document.getElementById('dropdownFiltroComunaAdmin');
    if (dd) dd.classList.remove('open');

    renderDropdownComunaAdmin();
    actualizarTextosAdmin(window.filtroComunaAdmin);
    await cargarKpisActuales();
    await dibujarGraficosAdmin();
}

async function cargarBasicasParaFiltroComuna() {
    try {
        const res = await fetch('/basicas_circuitos', { cache: 'no-store' });
        if (res.ok) {
            window.listaBasicasComuna = await res.json();
        }
    } catch (e) {
        console.error('Error al cargar básicas para filtro:', e);
    }
    renderDropdownBasicaComuna();
}

function renderDropdownBasicaComuna() {
    const dd = document.getElementById('dropdownFiltroBasicaComuna');
    const lbl = document.getElementById('lblFiltroBasicaComuna');
    const btn = document.getElementById('btnFiltroBasicaComuna');
    if (!dd) return;

    const actual = window.filtroBasicaComuna;
    if (lbl) {
        lbl.textContent = actual ? `Básica: ${actual.nombre}` : 'Filtrar por básica: Todas';
    }
    if (btn) {
        btn.classList.toggle('active-filter', Boolean(actual));
    }

    let html = `
        <button type="button" class="chart-filter-option ${!actual ? 'selected' : ''}" onclick="seleccionarFiltroBasicaComuna(null)">
            <span>Todas las básicas</span>
            ${!actual ? '<span>✓</span>' : ''}
        </button>
        <div class="chart-filter-divider"></div>
    `;

    (window.listaBasicasComuna || []).forEach(b => {
        const isSel = actual && Number(actual.id) === Number(b.basica_id);
        const safeName = String(b.nombre || '').replace(/"/g, '&quot;');
        html += `
            <button type="button" class="chart-filter-option ${isSel ? 'selected' : ''}" data-basica-id="${b.basica_id}" data-basica-nombre="${safeName}" onclick="seleccionarFiltroBasicaComuna(${b.basica_id}, this.getAttribute('data-basica-nombre'))">
                <span>${b.nombre}</span>
                ${isSel ? '<span>✓</span>' : ''}
            </button>
        `;
    });

    dd.innerHTML = html;
}

function actualizarTextosComuna() {
    const comNum = window.meDataCache?.comuna || '';
    const actual = window.filtroBasicaComuna;
    const elemTitulo = document.getElementById('titulo');
    if (elemTitulo && comNum) {
        elemTitulo.textContent = actual
            ? `Partido Justicialista · Comuna ${comNum} · ${actual.nombre}`
            : `Partido Justicialista · Comuna ${comNum}`;
    }
    const tabBtn1 = document.getElementById('tabBtnPadronComuna');
    if (tabBtn1) {
        tabBtn1.textContent = actual
            ? `1. Padrón · ${actual.nombre}`
            : '1. Padrón de la comuna';
    }
}

async function seleccionarFiltroBasicaComuna(basicaId, basicaNombre) {
    if (basicaId) {
        window.filtroBasicaComuna = { id: Number(basicaId), nombre: basicaNombre || '' };
    } else {
        window.filtroBasicaComuna = null;
    }
    const dd = document.getElementById('dropdownFiltroBasicaComuna');
    if (dd) dd.classList.remove('open');

    renderDropdownBasicaComuna();
    actualizarTextosComuna();
    await cargarKpisActuales();
    await dibujarGraficosComuna();
}

async function cargarKpisActuales() {
    try {
        const params = new URLSearchParams();
        if (window.filtroComunaAdmin) {
            params.set('comuna', window.filtroComunaAdmin);
        }
        if (window.filtroBasicaComuna && window.filtroBasicaComuna.id) {
            params.set('basica_id', window.filtroBasicaComuna.id);
        }
        const url = params.toString() ? `/kpis?${params.toString()}` : '/kpis';
        const stats_res = await fetch(url, {
            method: 'GET',
            credentials: 'same-origin',
            cache: 'no-store'
        });
        if (stats_res.ok) {
            const stats_data = await stats_res.json();
            document.getElementById('heroStats').innerHTML = `
            <div class="stat-card">
                <div class="lbl">Afiliados</div>
                <div class="num">${Number(stats_data.total_afiliados || 0).toLocaleString('es-AR')}</div>
                <div class="sub">Total sobre el padrón</div>
            </div>
            <div class="stat-card">
                <div class="lbl">Cobertura</div>
                <div class="num">${stats_data.porcentaje_contacto}%</div>
                <div class="sub">${Number(stats_data.total_contactados || 0).toLocaleString('es-AR')} de ${Number(stats_data.total_afiliados || 0).toLocaleString('es-AR')} afiliados</div>
            </div>
            <div class="stat-card">
                <div class="lbl">Afinidad política</div>
                <div class="num">${stats_data.porcentaje_afiliacion}%</div>
                <div class="sub">${Number(stats_data.total_afiliacion_politica || 0).toLocaleString('es-AR')} con afiliación (padrón + contactos)</div>
            </div>
            `;
        }
    } catch (error) {
        console.error("Error al cargar las estadísticas:", error);
    }
}

async function renderInicio() {
    const s = getStats();

    await cargarKpisActuales();

    try {
        const me_res = await fetch('/me', {cache: 'no-store'});
        if (me_res.ok){
            const me_data = await me_res.json();
            window.meDataCache = me_data;
            if (me_data.comuna == 0) {
                renderDropdownComunaAdmin();
                actualizarTextosAdmin(window.filtroComunaAdmin);
                dibujarGraficosAdmin();
            } else if (me_data.comuna != 0 && me_data.es_basica == false) {
                await cargarBasicasParaFiltroComuna();
                actualizarTextosComuna();
                dibujarGraficosComuna();   
            } else {
                dibujarGraficosBasica();
            }
        }
    } catch (error) {
        console.log("Error al obtener los permisos:", error);
    }
}

function poblarOrganizacionesGraficosAdmin(orgs) {
    const sel = document.getElementById('filtAdminGrafOrg');
    if (!sel || !Array.isArray(orgs)) return;
    const prev = sel.value;
    sel.innerHTML = '<option value="">Todas</option><option value="sin_organizacion">Sin organización</option>';
    orgs.forEach(org => {
        const o = document.createElement('option');
        o.value = org;
        o.textContent = org;
        sel.appendChild(o);
    });
    if (prev && [...sel.options].some(o => o.value === prev)) {
        sel.value = prev;
    }
}

function aplicarFiltrosGraficosAdmin() {
    dibujarGraficosAdmin();
}

function limpiarFiltrosGraficosAdmin() {
    const ids = ['filtAdminGrafGenero', 'filtAdminGrafEdad', 'filtAdminGrafContacto', 'filtAdminGrafOrg'];
    ids.forEach(id => {
        const el = document.getElementById(id);
        if (el) el.value = '';
    });
    dibujarGraficosAdmin();
}

async function dibujarGraficosAdmin(){
    try {
        const params = new URLSearchParams();
        if (window.filtroComunaAdmin) {
            params.set('comuna', window.filtroComunaAdmin);
            if (window.filtroAgruparRankingAdmin === 'basica') {
                params.set('agrupar_ranking', 'basica');
            }
        }
        const genero = document.getElementById('filtAdminGrafGenero')?.value || '';
        const grupoEtario = document.getElementById('filtAdminGrafEdad')?.value || '';
        const tipoContacto = document.getElementById('filtAdminGrafContacto')?.value || '';
        const organizacion = document.getElementById('filtAdminGrafOrg')?.value || '';

        if (genero) params.set('genero', genero);
        if (grupoEtario) params.set('grupo_etario', grupoEtario);
        if (tipoContacto) params.set('tipo_contacto', tipoContacto);
        if (organizacion) params.set('organizacion', organizacion);

        const url = params.toString()
            ? `/estadisticas_admin?${params.toString()}`
            : '/estadisticas_admin';
        const stats_res = await fetch(url, {
            method: 'GET',
            credentials: 'same-origin',
            cache: 'no-store'
        });
        if (stats_res.ok){
            const stats_data = await stats_res.json();
            poblarOrganizacionesGraficosAdmin(stats_data.organizaciones_disponibles);
            dibujarGraficoRankingComunas(stats_data.grafico_ranking_comuna);
            dibujarGraficoAfiliadosComuna(stats_data.grafico_cantidad_afiliados);
            dibujarGraficoEdades(stats_data.grafico_edades);
            dibujarGraficoEstadoPorComuna(stats_data.grafico_estado_contacto);
            dibujarGraficoReferencia(stats_data.grafico_referencia_politica);
            dibujarTablaRankingAfines(stats_data.grafico_ranking_afines);
        }
    } catch (error) {
        console.log("Error al cargar las datos de los gráficos", error);
    }
}

async function dibujarGraficosComuna(){
    try {
        const url = (window.filtroBasicaComuna && window.filtroBasicaComuna.id)
            ? `/estadisticas_comuna?basica_id=${encodeURIComponent(window.filtroBasicaComuna.id)}`
            : '/estadisticas_comuna';
        const stats_res = await fetch(url, {
            method: 'GET',
            credentials: 'same-origin',
            cache: 'no-store'
        });
        if (stats_res.ok){
            const stats_data = await stats_res.json();
            dibujarGraficoEdades(stats_data.grafico_edades);
            dibujarGraficoCircuitos(stats_data.grafico_circuitos);
            dibujarGraficoEstado(stats_data.grafico_estado_contacto);
            dibujarGraficoRecepcion(stats_data.grafico_recepcion_contacto);
            dibujarTablaCruzada(stats_data.grafico_tabla_cruzada);
            dibujarGraficoReferencia(stats_data.grafico_referencia_politica);
        }
    } catch (error) {
        console.log("Error al cargar las datos de los gráficos", error);
    }
}

async function dibujarGraficosBasica(){
    try {
        const stats_res = await fetch('/estadisticas_basica', {
            method: 'GET',
            credentials: 'same-origin',
            cache: 'no-store'
        });
        if (stats_res.ok){
            const stats_data = await stats_res.json();
            dibujarGraficoEdades(stats_data.grafico_edades);
            dibujarGraficoCircuitos(stats_data.grafico_circuitos);
            dibujarGraficoEstado(stats_data.grafico_estado_contacto);
            dibujarGraficoRecepcion(stats_data.grafico_recepcion_contacto);
        }
    } catch (error) {
        console.log("Error al cargar las datos de los gráficos", error);
    }
}

function renderPanel() {
    const padronActivo = PADRON.filter(a => a.activo !== false);
    // Coverage
    const byCirc = {};
    padronActivo.forEach(a => {
    if (!byCirc[a.circuito]) byCirc[a.circuito] = { total: 0, contactados: 0, buena: 0 };
    byCirc[a.circuito].total++;
    if (a.seguimientos.length > 0) byCirc[a.circuito].contactados++;
    if (a.seguimientos.some(s => (s.resultado_contacto || s.tipo) === 'Contactado – buena recepción')) byCirc[a.circuito].buena++;
    });

    let covHTML = '';
    Object.entries(byCirc).sort((a, b) => b[1].total - a[1].total).forEach(([c, d]) => {
    const pct = Math.round(d.contactados / d.total * 100);
    covHTML += `
    <div class="progress-wrap">
    <div class="progress-label">
        <span style="font-weight:600;">Circuito ${c}</span>
        <span>${d.contactados}/${d.total} · ${pct}%</span>
    </div>
    <div class="progress-bar"><div class="progress-fill" style="width:${pct}%; background:${pct > 70 ? 'linear-gradient(90deg,#10B981,#34D399)' : pct > 40 ? 'linear-gradient(90deg,var(--celeste-dark),var(--celeste-light))' : 'linear-gradient(90deg,#F59E0B,#FCD34D)'}"></div></div>
    </div>`;
    });
    document.getElementById('panelCoverage').innerHTML = covHTML;

    // Weekly chart (últimas 8 semanas)
    const now = new Date();
    const weekData = Array(8).fill(0);
    const weekLabels = [];
    for (let w = 7; w >= 0; w--) {
    const d = new Date(now);
    d.setDate(d.getDate() - w * 7);
    weekLabels.push(`S${8 - w}`);
    }

    padronActivo.forEach(a => {
    a.seguimientos.forEach(s => {
        const parts = s.fecha.split('/');
        const segDate = new Date(parts[2], parts[1] - 1, parts[0]);
        const diff = (now - segDate) / (1000 * 60 * 60 * 24);
        if (diff >= 0 && diff < 56) {
        const weekIdx = 7 - Math.floor(diff / 7);
        if (weekIdx >= 0 && weekIdx < 8) weekData[weekIdx]++;
        }
    });
    });

    const maxW = Math.max(...weekData) || 1;
    const chartEl = document.getElementById('weeklyChart');
    chartEl.innerHTML = weekData.map((val, i) => {
    const h = Math.round((val / maxW) * 90);
    return `<div class="week-bar-wrap">
    <div class="week-count">${val}</div>
    <div class="week-bar" style="height:${h}px" title="Semana ${weekLabels[i]}: ${val} seguimientos"></div>
    <div class="week-label">${weekLabels[i]}</div>
</div>`;
    }).join('');

    // Day activity
    const dayData = { Lun: 0, Mar: 0, Mié: 0, Jue: 0, Vie: 0, Sáb: 0, Dom: 0 };
    const dayKeys = ['Dom', 'Lun', 'Mar', 'Mié', 'Jue', 'Vie', 'Sáb'];
    padronActivo.forEach(a => {
    a.seguimientos.forEach(s => {
        const parts = s.fecha.split('/');
        const d = new Date(parts[2], parts[1] - 1, parts[0]);
        const dayName = dayKeys[d.getDay()];
        if (dayData[dayName] !== undefined) dayData[dayName]++;
    });
    });
    const maxDay = Math.max(...Object.values(dayData)) || 1;
    let dayHTML = '<div style="display:flex; gap:6px; align-items:flex-end; height:80px; padding-top:8px;">';
    Object.entries(dayData).forEach(([day, val]) => {
    const h = Math.round((val / maxDay) * 70);
    dayHTML += `<div style="flex:1; display:flex; flex-direction:column; align-items:center; gap:3px;">
    <span style="font-size:0.7rem; color:var(--celeste-dark); font-weight:600;">${val}</span>
    <div style="width:100%; height:${h}px; background:linear-gradient(180deg,var(--celeste-light),var(--celeste-dark)); border-radius:4px 4px 0 0; min-height:2px;"></div>
    <span style="font-size:0.68rem; color:var(--gray-400);">${day}</span>
</div>`;
    });
    dayHTML += '</div>';
    document.getElementById('dayActivity').innerHTML = dayHTML;

    // Avance table
    const byComBarCirc = {};
    padronActivo.forEach(a => {
    const key = `${a.comuna}|${a.barrio}|${a.circuito}`;
    if (!byComBarCirc[key]) byComBarCirc[key] = { comuna: a.comuna, barrio: a.barrio, circuito: a.circuito, total: 0, contactados: 0, buena: 0 };
    byComBarCirc[key].total++;
    if (a.seguimientos.length > 0) byComBarCirc[key].contactados++;
    if (a.seguimientos.some(s => (s.resultado_contacto || s.tipo) === 'Contactado – buena recepción')) byComBarCirc[key].buena++;
    });

    const rows = Object.values(byComBarCirc).sort((a, b) => parseInt(a.comuna) - parseInt(b.comuna) || a.barrio.localeCompare(b.barrio));
    let tableHTML = '';
    rows.forEach(r => {
    const pct = Math.round(r.contactados / r.total * 100);
    const color = pct > 70 ? 'badge-green' : pct > 40 ? 'badge-blue' : 'badge-yellow';
    tableHTML += `<tr class="clickable-row" onclick="filterAndGoToPadron('${r.circuito}')">
    <td><strong>${r.comuna}</strong></td>
    <td>${r.barrio}</td>
    <td>${r.circuito}</td>
    <td>${r.total}</td>
    <td>${r.contactados}</td>
    <td><span class="badge ${color}">${pct}%</span></td>
    <td>${r.buena}</td>
</tr>`;
    });
    document.getElementById('avanceTable').innerHTML = tableHTML;
}

function getStats() {
    const padronActivo = PADRON.filter(a => a.activo !== false);
    const total = padronActivo.length;
    const contactados = padronActivo.filter(a => a.seguimientos.length > 0).length;
    const carnets = padronActivo.filter(a => a.seguimientos.some(s => s.estado_carnet === 'Entregado' || s.carnet === 'Entregado')).length;
    const conOrg = padronActivo.filter(a => a.organizacion).length;
    const buena = padronActivo.filter(a => a.seguimientos.some(s => (s.resultado_contacto || s.tipo) === 'Contactado – buena recepción')).length;

    // Por tipo
    const byTipo = {};
    padronActivo.forEach(a => {
    if (a.seguimientos.length > 0) {
        const last = a.seguimientos[a.seguimientos.length - 1].resultado_contacto || a.seguimientos[a.seguimientos.length - 1].tipo;
        byTipo[last] = (byTipo[last] || 0) + 1;
    }
    });

    // Por org
    const byOrg = {};
    padronActivo.forEach(a => {
    if (a.organizacion) byOrg[a.organizacion] = (byOrg[a.organizacion] || 0) + 1;
    });

    return { total, contactados, carnets, conOrg, buena, byTipo, byOrg };
}

function cambiarTab(idTab, event) {
    // 1. Ocultamos todos los contenidos de las pestañas quitando la clase active
    const contenidos = document.querySelectorAll('.tab-content');
    contenidos.forEach(contenido => {
        contenido.style.display = '';
        contenido.classList.remove('active');
    });

    // 2. Le sacamos el color "activo" a todos los botones
    const botones = document.querySelectorAll('.tab-btn');
    botones.forEach(btn => {
        btn.classList.remove('active');
    });

    // 3. Mostramos la pestaña que el usuario clickeó agregando la clase active
    const tabSeleccionada = document.getElementById('tab-' + idTab);
    if (tabSeleccionada) {
        tabSeleccionada.style.display = '';
        tabSeleccionada.classList.add('active');
    }

    // 4. Marcamos el botón clickeado como activo
    if (event && event.currentTarget) {
        event.currentTarget.classList.add('active');
    }

    // 5. Recalcular dimensiones de Chart.js al mostrar una pestaña que estaba oculta
    requestAnimationFrame(() => {
        [
            window.chartRankingComuna,
            window.chartAfiliadosComuna,
            window.chartEdades,
            window.chartEstadoContactoPorComuna,
            window.chartReferencia,
            window.chartCircuitos,
            window.chartEstado,
            window.chartRecepcion
        ].forEach(ch => {
            if (ch && typeof ch.resize === 'function') {
                ch.resize();
            }
        });
    });
}

let chartEdades = null;
function dibujarGraficoEdades(data) {
    if (!data) return;
    if (chartEdades) chartEdades.destroy();
    // Sumamos todos los valores del array
    const totalMujeres = (data.mujeres || []).reduce((suma, valor) => suma + valor, 0);
    const totalVarones = (data.varones || []).reduce((suma, valor) => suma + valor, 0);

    // Los inyectamos en el HTML con el formato de miles
    const elMuj = document.getElementById('total-mujeres');
    if (elMuj) elMuj.innerText = totalMujeres.toLocaleString('es-AR');
    const elVar = document.getElementById('total-varones');
    if (elVar) elVar.innerText = totalVarones.toLocaleString('es-AR');
    
    const canvas = document.getElementById('graficoEdades');
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    chartEdades = new Chart(ctx, {
        type: 'bar',
        data: {
            labels: data.etiquetas, // Ej: ['16-25', '26-40', '41-55', '56-70', '71+']
            datasets: [
                {
                    label: 'Mujeres',
                    data: data.mujeres,
                    backgroundColor: '#388e3c' // Verde
                },
                {
                    label: 'Varones',
                    data: data.varones,
                    backgroundColor: '#7e57c2' // Violeta
                }
            ]
        },
        options: {
            responsive: true,
            maintainAspectRatio: window.innerWidth > 768,
            scales: {
                x: { stacked: true },
                y: { stacked: true }
            },
            plugins: {
                legend: {
                    position: 'top',
                    align: 'end'
                }
            }
        }
    });
    window.chartEdades = chartEdades;
}

let chartCircuitos = null;
function dibujarGraficoCircuitos(data) {
    if (!data) return;
    const canvas = document.getElementById('graficoCircuitos');
    if (!canvas) return;
    const ctx = canvas.getContext('2d');

    // Destruimos el gráfico anterior si existe para evitar superposiciones
    if (chartCircuitos) {
        chartCircuitos.destroy();
    }

    const dibujantePorcentajes = {
        id: 'porcentajes',
        afterDatasetsDraw(chart) {
            const { ctx, data } = chart;
            ctx.save();
            ctx.font = 'bold 13px sans-serif';
            ctx.fillStyle = '#2c3e50'; // Color oscuro para los porcentajes
            ctx.textAlign = 'center';
            ctx.textBaseline = 'bottom';

            // Agarramos las posiciones de la barra de Contactados (dataset 0)
            const barras = chart.getDatasetMeta(0).data;
            
            barras.forEach((barra, index) => {
                const contactados = data.datasets[0].data[index];
                const noContactados = data.datasets[1].data[index];
                const total = contactados + noContactados;

                // Solo dibujamos si hay gente real en este circuito
                if (total > 0 && contactados > 0) {
                    const porcentaje = Math.round((contactados / total) * 100) + '%';
                    // Lo dibujamos justo arriba del corte azul
                    ctx.fillText(porcentaje, barra.x, barra.y - 5);
                }
            });
            ctx.restore();
        }
    };

    // 2. Armamos el gráfico idéntico al PDF
    chartCircuitos = new Chart(ctx, {
        type: 'bar', // Cambiamos doughnut por bar
        data: {
            labels: data.etiquetas, // Ej: [1, 2, 3, 4, 5, 6]
            datasets: [
                {
                    label: 'Contactados',
                    data: data.contactados,
                    backgroundColor: '#4ba3d7', // Azul del diseño
                    barThickness: 30 // Grosor de las barras
                },
                {
                    label: 'No contactados',
                    data: data.no_contactados,
                    backgroundColor: '#b9b9b9', // Gris del diseño
                    barThickness: 30
                }
            ]
        },
        // Inyectamos nuestro dibujante de porcentajes
        plugins: [dibujantePorcentajes], 
        
        options: {
            responsive: true,
            maintainAspectRatio: false,
            scales: {
                x: {
                    stacked: true, // Magia: apila horizontal
                    grid: { display: false } // Saca las líneas verticales de fondo
                },
                y: {
                    stacked: true, // Magia: apila vertical
                    border: { dash: [4, 4] }, // Hace las líneas de fondo punteadas
                    grid: { color: '#eeeeee' } 
                }
            },
            plugins: {
                legend: {
                    display: true,
                    position: 'top',
                    align: 'end',
                    labels: {
                        usePointStyle: true, // Convierte los cuadraditos en circulitos/puntitos
                        boxWidth: 10,
                        padding: 20
                    }
                }
            }
        }
    });
    window.chartCircuitos = chartCircuitos;
}

let chartEstado = null;
function dibujarGraficoEstado(data) {
    if (!data || !data.valores) return;
    const canvas = document.getElementById('graficoEstado');
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (chartEstado) chartEstado.destroy();
    
    // Sumamos el total para actualizar el subtítulo
    const total = data.valores.reduce((a, b) => a + b, 0);
    const subEl = document.getElementById('sub-estado');
    if (subEl) subEl.innerText = `Sobre ${total.toLocaleString('es-AR')} intentos de contacto`;
    
    // Mapeamos los colores según la etiqueta para que respete tu diseño
    const colores = {
        'Contactado': '#5b9bd5',
        'No respondió': '#ed7d31',
        'No vive más ahí': '#a54452'
    };
    
    // Armamos un dataset por cada estado para que se apilen
    const datasetsApilados = data.etiquetas.map((etiqueta, index) => ({
        label: etiqueta,
        data: [data.valores[index]], // Un solo valor porque es una sola barra
        backgroundColor: colores[etiqueta] || '#cccccc',
        barThickness: 45
    }));
    
    chartEstado = new Chart(ctx, {
        type: 'bar',
        data: {
            labels: [''], // Una sola etiqueta vacía para la única barra
            datasets: datasetsApilados
        },
        options: {
            indexAxis: 'y', // MÁGIA: Acuesta el gráfico
            responsive: true,
            maintainAspectRatio: false,
            scales: {
                x: { stacked: true, display: false }, // Ocultamos las líneas de fondo
                y: { stacked: true, display: false }
            },
            plugins: {
                legend: { position: 'top', align: 'start', labels: { usePointStyle: true, boxWidth: 10 } }
            }
        }
    });
    window.chartEstado = chartEstado;
}

let chartRecepcion = null;
function dibujarGraficoRecepcion(data) {
    if (!data || !data.valores) return;
    const canvas = document.getElementById('graficoRecepcion');
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (chartRecepcion) chartRecepcion.destroy();

    const total = data.valores.reduce((a, b) => a + b, 0);
    const subEl = document.getElementById('sub-recepcion');
    if (subEl) subEl.innerText = `Sobre ${total.toLocaleString('es-AR')} que respondieron`;

    chartRecepcion = new Chart(ctx, {
        type: 'doughnut',
        data: {
            labels: data.etiquetas,
            datasets: [{
                data: data.valores,
                backgroundColor: ['#5b9bd5', '#b9b9b9'], // Azul (Buena) y Gris (Mala)
                borderWidth: 2
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            cutout: '65%', // Hace el agujero del medio más grande (como tu imagen)
            plugins: {
                legend: { position: 'bottom', labels: { usePointStyle: true, boxWidth: 10 } }
            }
        }
    });
    window.chartRecepcion = chartRecepcion;
}

function dibujarTablaCruzada(data) {
    if (!data) return;
    const tbody = document.getElementById('tablaCruzadaBody');
    const tfoot = document.getElementById('tablaCruzadaFoot');
    if (!tbody || !tfoot) return;

    tbody.innerHTML = '';
    
    // Variables para sumar las columnas completas
    let t_nr_m = 0, t_nr_v = 0, t_rb_m = 0, t_rb_v = 0;

    data.forEach(fila => {
        const tot_nr = fila.nr_m + fila.nr_v;
        const tot_rb = fila.rb_m + fila.rb_v;
        
        t_nr_m += fila.nr_m; t_nr_v += fila.nr_v;
        t_rb_m += fila.rb_m; t_rb_v += fila.rb_v;

        tbody.innerHTML += `
            <tr style="border-bottom: 1px solid #eee; line-height: 2.5;">
                <td style="text-align: center;">${fila.rango}</td>
                <td>${fila.nr_m}</td><td>${fila.nr_v}</td><td style="font-weight: bold;">${tot_nr}</td>
                <td>${fila.rb_m}</td><td>${fila.rb_v}</td><td style="font-weight: bold;">${tot_rb}</td>
            </tr>
        `;
    });

    const gran_tot_nr = t_nr_m + t_nr_v;
    const gran_tot_rb = t_rb_m + t_rb_v;

    // Dibujamos la fila final de Totales
    tfoot.innerHTML = `
        <tr style="line-height: 3;">
            <td style="text-align: center;">Total</td>
            <td>${t_nr_m}</td><td>${t_nr_v}</td><td>${gran_tot_nr}</td>
            <td>${t_rb_m}</td><td>${t_rb_v}</td><td>${gran_tot_rb}</td>
        </tr>
    `;

    // Actualizamos el subtítulo superior
    const subEl = document.getElementById('sub-tabla-cruzada');
    if (subEl) {
        subEl.innerText = `${gran_tot_nr.toLocaleString('es-AR')} no respondieron · ${gran_tot_rb.toLocaleString('es-AR')} con recepción buena`;
    }
}

let chartReferencia = null;
function dibujarGraficoReferencia(data) {
    if (!data || !data.datasets) return;
    const canvas = document.getElementById('graficoReferencia');
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (chartReferencia) chartReferencia.destroy();

    // Colores para las organizaciones políticas
    const colores = {
        "La Cámpora + Aliados": "#4ba3d7",
        "NEP + Aliados": "#4a9c67",
        "PxC": "#8f68a8",
        "MDF": "#d97706",
        "La Cámpora - Adherente": "#a9d1e5", 
        "La Cámpora": "#4ba3d7",
        "NEP": "#4a9c67",
        "PJ": "#2563eb",
        "MOV. EVITA": "#dc2626",
        "El Hormiguero": "#d97706",
        "PM": "#7c3aed",
        "Aliados": "#ffc107",
        "Kirchnerismo no Organizado": "#b9b9b9",
        "Otro espacio (especificar)": "#cbd5e1",
        "Otros": "#e3e1d6",
        "Sin organización": "#94a3b8"
    };

    const datasetsConColores = data.datasets.map(ds => ({
        label: ds.label,
        data: ds.data,
        backgroundColor: colores[ds.label] || '#cccccc',
        maxBarThickness: 50, 
        categoryPercentage: 0.5, 
        barPercentage: 0.8
    }));

    chartReferencia = new Chart(ctx, {
        type: 'bar',
        data: {
            labels: data.etiquetas,
            datasets: datasetsConColores
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            scales: {
                x: { stacked: true, grid: { display: false }},
                y: { stacked: true, border: { dash: [4, 4] } },
            },
            plugins: {
                legend: {
                    position: 'top',
                    align: 'end',
                    labels: { usePointStyle: true, boxWidth: 10 }
                }
            }
        }
    });
    window.chartReferencia = chartReferencia;
}

let chartRankingComuna = null;
async function dibujarGraficoRankingComunas(data) {
    if (!data) return;
    const canvas = document.getElementById('graficoComunas');
    if (!canvas) return;
    if(chartRankingComuna) chartRankingComuna.destroy();
    const etiquetas = data.map(d => d.comuna);
    const valores = data.map(d => d.porcentaje);
    const netos = data.map(d => d.contactados ?? 0);
    const ejeTexto = window.filtroComunaAdmin
        ? (window.filtroAgruparRankingAdmin === 'basica' ? 'Básica' : 'Circuito')
        : 'Comuna';

    // Tomamos el color directamente de tu archivo CSS
    const colorCeleste = getComputedStyle(document.documentElement).getPropertyValue('--celeste-light').trim() || '#5BC4F5';

    const pluginNetosRanking = {
        id: 'netosRanking',
        afterDatasetsDraw(chart) {
            const { ctx } = chart;
            const meta = chart.getDatasetMeta(0);
            if (!meta || !meta.data) return;
            ctx.save();
            ctx.font = '500 10.5px sans-serif';
            ctx.fillStyle = 'rgba(100, 116, 139, 0.72)';
            ctx.textAlign = 'left';
            ctx.textBaseline = 'middle';
            meta.data.forEach((barra, index) => {
                const neto = netos[index];
                if (neto !== undefined && neto !== null) {
                    const texto = Number(neto).toLocaleString('es-AR');
                    ctx.fillText(texto, barra.x + 6, barra.y);
                }
            });
            ctx.restore();
        }
    };

    const ctx = canvas.getContext('2d');
    chartRankingComuna = new Chart(ctx, {
        type: 'bar',
        data: {
            labels: etiquetas,
            datasets: [{
                label: '% Contactados',
                data: valores,
                backgroundColor: colorCeleste,
                barThickness: 12, // Grosor sutil como en tu imagen
                borderRadius: 2
            }]
        },
        plugins: [pluginNetosRanking],
        options: {
            indexAxis: 'y', // Barra horizontal
            responsive: true,
            maintainAspectRatio: false,
            layout: { padding: { right: 28 } },
            plugins: {
                legend: { display: false }, // Oculta la leyenda superior
                tooltip: {
                    callbacks: {
                        label: (context) => {
                            const neto = netos[context.dataIndex];
                            const netoStr = neto !== undefined ? ` (${Number(neto).toLocaleString('es-AR')} contactados)` : '';
                            return `${context.parsed.x}%${netoStr}`;
                        }
                    }
                }
            },
            scales: {
                x: {
                    min: 0,
                    max: 100,
                    ticks: {
                        stepSize: 25,
                        callback: (value) => `${value}%`
                    },
                    grid: { borderDash: [4, 4] } // Líneas punteadas verticales
                },
                y: {
                    title: {
                        display: true,
                        text: ejeTexto
                    },
                    ticks: {
                        autoSkip: false
                    },
                    grid: { display: false } // Oculta líneas horizontales
                }
            }
        }
    });
    window.chartRankingComuna = chartRankingComuna;
}

let chartAfiliadosComuna = null;
async function dibujarGraficoAfiliadosComuna(data) {
    if (!data) return;
    const canvas = document.getElementById('graficoAfiliadosComuna');
    if (!canvas) return;
    if(chartAfiliadosComuna) chartAfiliadosComuna.destroy();
    const etiquetas = data.map(d => d.comuna);
    const mujeres = data.map(d => d.mujeres ?? 0);
    const varones = data.map(d => d.varones ?? 0);
    const ejeTexto = window.filtroComunaAdmin ? 'Circuito' : 'Comuna';

    const ctx = canvas.getContext('2d');
    chartAfiliadosComuna = new Chart(ctx, {
        type: 'bar',
        data: {
            labels: etiquetas,
            datasets: [
                {
                    label: 'Mujeres',
                    data: mujeres,
                    backgroundColor: '#388e3c',
                    barThickness: 24,
                    borderRadius: 2
                },
                {
                    label: 'Varones',
                    data: varones,
                    backgroundColor: '#7e57c2',
                    barThickness: 24,
                    borderRadius: 2
                }
            ]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: {
                    display: true,
                    position: 'top',
                    align: 'end'
                }
            },
            scales: {
                x: {
                    stacked: true,
                    title: {
                        display: true,
                        text: ejeTexto // Etiqueta inferior
                    },
                    grid: { display: false } // Eje X limpio sin líneas verticales
                },
                y: {
                    stacked: true,
                    beginAtZero: true,
                    grid: { borderDash: [4, 4] } // Líneas horizontales punteadas
                }
            }
        }
    });
    window.chartAfiliadosComuna = chartAfiliadosComuna;
}

let chartEstadoContactoPorComuna = null;
function dibujarGraficoEstadoPorComuna(data) {
    if (!data) return;
    const canvas = document.getElementById('graficoEstadoContactoPorComuna');
    if (!canvas) return;
    if (chartEstadoContactoPorComuna) chartEstadoContactoPorComuna.destroy();
    
    const total = data.reduce((acc, obj) => acc + (obj.contactado || 0) + (obj.no_respondio || 0) + (obj.no_vive_mas_ahi || 0), 0);
    const subEl = document.getElementById('sub-estado-contacto-por-comuna');
    if (subEl) subEl.innerText = `Sobre ${total.toLocaleString('es-AR')} intentos de contacto`;
    // Mapeamos los datos asumiendo que el JSON trae estas propiedades
    const etiquetas = data.map(d => d.comuna);
    const dataContactado = data.map(d => d.contactado || 0);
    const dataNoRespondio = data.map(d => d.no_respondio || 0);
    const dataNoViveMasAhi = data.map(d => d.no_vive_mas_ahi || 0);
    const ejeTexto = window.filtroComunaAdmin ? 'Circuito' : 'Comuna';

    const ctx = canvas.getContext('2d');
    
    chartEstadoContactoPorComuna = new Chart(ctx, {
        type: 'bar',
        data: {
            labels: etiquetas,
            datasets: [
                {
                    label: 'Contactado',
                    data: dataContactado,
                    backgroundColor: '#56A8D6', // Azul
                    maxBarThickness: 50
                },
                {
                    label: 'No respondió',
                    data: dataNoRespondio,
                    backgroundColor: '#C88D33', // Ocre/Naranja
                    maxBarThickness: 50
                },
                {
                    label: 'No vive más ahí',
                    data: dataNoViveMasAhi,
                    backgroundColor: '#863935', // Bordó/Marrón
                    maxBarThickness: 50
                }
            ]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false, // Permite que ocupe todo el alto del contenedor
            plugins: {
                legend: {
                    display: true,
                    position: 'top',
                    align: 'end', // Empuja la leyenda hacia la derecha
                    labels: {
                        usePointStyle: true, // Usa cuadrados pequeños en lugar de rectángulos largos
                        boxWidth: 12
                    }
                }
            },
            scales: {
                x: {
                    stacked: true, // Fundamental para apilar las barras
                    title: {
                        display: true,
                        text: ejeTexto
                    },
                    grid: { display: false } // Oculta líneas verticales
                },
                y: {
                    stacked: true, // Fundamental para apilar las barras
                    beginAtZero: true,
                    grid: { borderDash: [4, 4] } // Líneas horizontales punteadas
                }
            }
        }
    });
    window.chartEstadoContactoPorComuna = chartEstadoContactoPorComuna;
}

function dibujarTablaRankingAfines(data) {
    if (!data) return;
    const tbody = document.querySelector('#tablaRankingAfines tbody');
    if (!tbody) return;
    tbody.innerHTML = ''; // Limpiamos el contenido previo
    
    data.forEach(fila => {
        const tr = document.createElement('tr');
        
        // Formateamos los números enteros (ej: 17264 -> 17.264)
        const afiliadosFmt = (fila.afiliados || 0).toLocaleString('es-AR');
        const contactadosFmt = (fila.contactados || 0).toLocaleString('es-AR');
        
        tr.innerHTML = `
            <td>${fila.comuna}</td>
            <td style="text-align: right; color: var(--gray-600);">${afiliadosFmt}</td>
            <td style="text-align: right; color: var(--gray-600);">${contactadosFmt}</td>
            <td style="text-align: right; color: var(--gray-700);">${fila.pct_contactados}%</td>
            <td style="text-align: right; font-weight: bold; color: var(--gray-900);">${fila.pct_afines}%</td>
        `;
        
        tbody.appendChild(tr);
    });
}