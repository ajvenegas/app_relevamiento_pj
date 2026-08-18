// Chart instances to allow destroy/recreate on re-render
let _charts = {};

function destroyChart(id) {
    if (_charts[id]) { _charts[id].destroy(); delete _charts[id]; }
}

function renderInicio() {
    const s = getStats();
    const cobertura = Math.round(s.contactados / s.total * 100);
    const campora = PADRON.filter(a => a.organizacion && a.organizacion.toLowerCase().includes('campora')).length;
    const carnetsEntregados = PADRON.filter(a => a.seguimientos.some(seg => seg.tipo === 'ENTREGAMOS CARNET')).length;

    document.getElementById('heroStats').innerHTML = `
<div class="stat-card"><div class="num">${s.total.toLocaleString('es-AR')}</div><div class="lbl">Afiliados en padrón</div></div>
<div class="stat-card"><div class="num">${cobertura}%</div><div class="lbl">Cobertura</div></div>
<div class="stat-card"><div class="num">${carnetsEntregados.toLocaleString('es-AR')}</div><div class="lbl">Carnets entregados</div></div>
<div class="stat-card"><div class="num">${s.contactados.toLocaleString('es-AR')}</div><div class="lbl">Contactados</div></div>
`;

    // Keep hidden divs populated for legacy compatibility
    const tipoBadge = {
    'NO RESPONDIÓ PERO DEJAMOS LA CARTA': 'badge-yellow',
    'PUDIMOS CONTACTAR (MALA RECEPCIÓN)': 'badge-red',
    'PUDIMOS CONTACTAR (BUENA RECEPCIÓN)': 'badge-green',
    'NO VIVE MÁS ACÁ': 'badge-gray',
    'ENTREGAMOS CARNET': 'badge-blue'
    };
    const tipoLabel = {
    'NO RESPONDIÓ PERO DEJAMOS LA CARTA': 'No respondió / Carta',
    'PUDIMOS CONTACTAR (MALA RECEPCIÓN)': 'Mala recepción',
    'PUDIMOS CONTACTAR (BUENA RECEPCIÓN)': 'Buena recepción',
    'NO VIVE MÁS ACÁ': 'No vive más acá',
    'ENTREGAMOS CARNET': 'Entregamos carnet'
    };

    // ---- GRAFICO 1: Torta contactados vs sin contacto ----
    destroyChart('chartContactosTorta');
    const ctxTorta1 = document.getElementById('chartContactosTorta').getContext('2d');
    const sinContacto = s.total - s.contactados;
    _charts['chartContactosTorta'] = new Chart(ctxTorta1, {
    type: 'doughnut',
    data: {
        labels: ['Contactados', 'Sin contacto'],
        datasets: [{
        data: [s.contactados, sinContacto],
        backgroundColor: ['#009BDF', '#E2E8F0'],
        borderColor: ['#0077B6', '#CBD5E1'],
        borderWidth: 2,
        hoverOffset: 8
        }]
    },
    options: {
        responsive: true,
        maintainAspectRatio: false,
        cutout: '65%',
        plugins: {
        legend: { position: 'bottom', labels: { font: { family: 'Barlow', size: 12 }, padding: 16 } },
        tooltip: {
            callbacks: {
            label: function (ctx) {
                const pct = Math.round(ctx.parsed / s.total * 100);
                return ` ${ctx.label}: ${ctx.parsed.toLocaleString('es-AR')} (${pct}%)`;
            }
            }
        }
        }
    }
    });

    // ---- GRAFICO 2: Barras apiladas por organización ----
    destroyChart('chartOrgBarras');
    const ctxOrg = document.getElementById('chartOrgBarras').getContext('2d');

    // Subcategorías con sus colores dentro de cada grupo
    const SUBCATS_CAMPORA = [
    { nombre: 'La Cámpora',            color: '#0077B6' },
    { nombre: 'La Cámpora - Adherente', color: '#009BDF' },
    { nombre: 'Aliados',               color: '#A8DAFC' },
    ];
    const SUBCATS_NEP = [
    { nombre: 'NEP',             color: '#059669' },
    ];

    // Contar por subcategoría y por "otros"
    const cntSubCampora = {};
    const cntSubNEP     = {};
    const cntOtros      = {};

    SUBCATS_CAMPORA.forEach(s => cntSubCampora[s.nombre] = 0);
    SUBCATS_NEP.forEach(s => cntSubNEP[s.nombre] = 0);

    PADRON.forEach(a => {
    const org = (a.organizacion || '').trim();
    if (!org) return;
    if (org in cntSubCampora)     cntSubCampora[org]++;
    else if (org in cntSubNEP)    cntSubNEP[org]++;
    else                          cntOtros[org] = (cntOtros[org] || 0) + 1;
    });

    // Etiquetas del eje X: grupos primero, luego otros ordenados por cantidad
    const otrosEntries = Object.entries(cntOtros).sort((a, b) => b[1] - a[1]);
    const barLabels = ['La Cámpora + Aliados', 'NEP', ...otrosEntries.map(([k]) => k)];
    const nBars     = barLabels.length;
    const fallbackColors = ['#F59E0B', '#EF4444', '#8B5CF6', '#EC4899', '#64748B', '#EC4899'];

    // Construir datasets: cada subcategoría es un dataset
    // Para las barras "otros" cada dataset solo tiene valor en su columna
    const datasets = [];

    // Subcategorías de La Cámpora (columna 0)
    SUBCATS_CAMPORA.forEach(sub => {
    const data = new Array(nBars).fill(null);
    data[0] = cntSubCampora[sub.nombre] || 0;
    datasets.push({
        label:           sub.nombre,
        data,
        backgroundColor: sub.color + 'CC',
        borderColor:     sub.color,
        borderWidth:     2,
        borderSkipped:   false,
    });
    });

    // Subcategorías de NEP (columna 1)
    SUBCATS_NEP.forEach(sub => {
    const data = new Array(nBars).fill(null);
    data[1] = cntSubNEP[sub.nombre] || 0;
    datasets.push({
        label:           sub.nombre,
        data,
        backgroundColor: sub.color + 'CC',
        borderColor:     sub.color,
        borderWidth:     2,
        borderSkipped:   false,
    });
    });

    // Barras individuales para "otros" (columnas 2+)
    otrosEntries.forEach(([org, cnt], i) => {
    const data = new Array(nBars).fill(null);
    data[i + 2] = cnt;
    const color = fallbackColors[i % fallbackColors.length];
    datasets.push({
        label:           org,
        data,
        backgroundColor: color + 'CC',
        borderColor:     color,
        borderWidth:     2,
        borderRadius:    6,
        borderSkipped:   false,
    });
    });

    const orgTotal = PADRON.filter(a => a.organizacion).length;

    _charts['chartOrgBarras'] = new Chart(ctxOrg, {
    type: 'bar',
    data: { labels: barLabels, datasets },
    options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
        legend: {
            display: true,
            position: 'bottom',
            labels: { font: { family: 'Barlow', size: 10 }, padding: 8, boxWidth: 12 }
        },
        tooltip: {
            callbacks: {
            label: ctx => {
                if (!ctx.parsed.y) return null;
                const pct = orgTotal > 0 ? Math.round(ctx.parsed.y / orgTotal * 100) : 0;
                return ` ${ctx.dataset.label}: ${ctx.parsed.y.toLocaleString('es-AR')} (${pct}%)`;
            }
            }
        }
        },
        scales: {
        x: { stacked: true, grid: { display: false }, ticks: { font: { family: 'Barlow', size: 11, weight: '600' }, maxRotation: 30 } },
        y: { stacked: true, beginAtZero: true, ticks: { font: { family: 'Barlow', size: 11 } }, grid: { color: '#F0F4F8' } }
        }
    }
    });

    // ---- GRAFICO 3: Torta tipo de contacto (solo los que tienen tipo de contacto registrado) ----
    destroyChart('chartTipoContactoTorta');
    const ctxTorta2 = document.getElementById('chartTipoContactoTorta').getContext('2d');
    const tipoEntries = Object.entries(s.byTipo).sort((a, b) => b[1] - a[1]);
    const tipoColors = {
    'PUDIMOS CONTACTAR (BUENA RECEPCIÓN)': '#10B981',
    'PUDIMOS CONTACTAR (MALA RECEPCIÓN)': '#EF4444',
    'NO RESPONDIÓ PERO DEJAMOS LA CARTA': '#F59E0B',
    'NO VIVE MÁS ACÁ': '#94A3B8',
    'ENTREGAMOS CARNET': '#009BDF',
    'VISITAMOS PERO NO HABIA NADIE': '#8B5CF6'
    };
    const tipoLabelShort = {
    'NO RESPONDIÓ PERO DEJAMOS LA CARTA': 'No respondió',
    'PUDIMOS CONTACTAR (MALA RECEPCIÓN)': 'Mala recepción',
    'PUDIMOS CONTACTAR (BUENA RECEPCIÓN)': 'Buena recepción',
    'NO VIVE MÁS ACÁ': 'No vive acá',
    'ENTREGAMOS CARNET': 'Carnet entregado',
    'VISITAMOS PERO NO HABIA NADIE': 'No había nadie'
    };
    const tipoTotal = tipoEntries.reduce((acc, [, v]) => acc + v, 0);
    _charts['chartTipoContactoTorta'] = new Chart(ctxTorta2, {
    type: 'doughnut',
    data: {
        labels: tipoEntries.map(([k]) => tipoLabelShort[k] || k),
        datasets: [{
        data: tipoEntries.map(([, v]) => v),
        backgroundColor: tipoEntries.map(([k]) => (tipoColors[k] || '#009BDF') + 'CC'),
        borderColor: tipoEntries.map(([k]) => tipoColors[k] || '#009BDF'),
        borderWidth: 2,
        hoverOffset: 8
        }]
    },
    options: {
        responsive: true,
        maintainAspectRatio: false,
        cutout: '60%',
        plugins: {
        legend: { position: 'bottom', labels: { font: { family: 'Barlow', size: 11 }, padding: 10, boxWidth: 14 } },
        tooltip: {
            callbacks: {
            label: function (ctx) {
                const pct = tipoTotal > 0 ? Math.round(ctx.parsed / tipoTotal * 100) : 0;
                return ` ${ctx.label}: ${ctx.parsed.toLocaleString('es-AR')} (${pct}%)`;
            }
            }
        }
        }
    }
    });

    // ---- GRAFICO 4: Barras cobertura por circuito ----
    destroyChart('chartCircuitoCobertura');
    const ctxCirc = document.getElementById('chartCircuitoCobertura').getContext('2d');
    const byCirc = {};
    PADRON.forEach(a => {
    const circ = a.circuito || 'S/D';
    if (!byCirc[circ]) byCirc[circ] = { total: 0, contactados: 0 };
    byCirc[circ].total++;
    if (a.seguimientos.length > 0) byCirc[circ].contactados++;
    });
    const circEntries = Object.entries(byCirc).sort((a, b) => {
    const numA = parseFloat(a[0]) || 0; const numB = parseFloat(b[0]) || 0;
    return numA - numB;
    });
    const circPcts = circEntries.map(([, d]) => d.total > 0 ? Math.round(d.contactados / d.total * 100) : 0);
    const circBgColors = circPcts.map(pct => pct >= 70 ? '#10B98199' : pct >= 40 ? '#009BDF99' : '#F59E0B99');
    const circBorderColors = circPcts.map(pct => pct >= 70 ? '#10B981' : pct >= 40 ? '#009BDF' : '#F59E0B');

    _charts['chartCircuitoCobertura'] = new Chart(ctxCirc, {
    type: 'bar',
    data: {
        labels: circEntries.map(([k]) => 'Circ. ' + k),
        datasets: [{
        label: 'Cobertura %',
        data: circPcts,
        backgroundColor: circBgColors,
        borderColor: circBorderColors,
        borderWidth: 2,
        borderRadius: 6,
        borderSkipped: false
        }]
    },
    options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
        legend: { display: false },
        tooltip: {
            callbacks: {
            label: ctx => {
                const [, d] = circEntries[ctx.dataIndex];
                return ` ${ctx.parsed.y}% (${d.contactados}/${d.total} afiliados)`;
            }
            }
        }
        },
        scales: {
        y: {
            beginAtZero: true, max: 100,
            ticks: {
            font: { family: 'Barlow', size: 11 },
            callback: v => v + '%'
            },
            grid: { color: '#F0F4F8' }
        },
        x: { ticks: { font: { family: 'Barlow', size: 11 } }, grid: { display: false } }
        }
    }
    });
}

function renderPanel() {
    // Coverage
    const byCirc = {};
    PADRON.forEach(a => {
    if (!byCirc[a.circuito]) byCirc[a.circuito] = { total: 0, contactados: 0, buena: 0 };
    byCirc[a.circuito].total++;
    if (a.seguimientos.length > 0) byCirc[a.circuito].contactados++;
    if (a.seguimientos.some(s => s.tipo === 'PUDIMOS CONTACTAR (BUENA RECEPCIÓN)')) byCirc[a.circuito].buena++;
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

    PADRON.forEach(a => {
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
    PADRON.forEach(a => {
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
    PADRON.forEach(a => {
    const key = `${a.comuna}|${a.barrio}|${a.circuito}`;
    if (!byComBarCirc[key]) byComBarCirc[key] = { comuna: a.comuna, barrio: a.barrio, circuito: a.circuito, total: 0, contactados: 0, buena: 0 };
    byComBarCirc[key].total++;
    if (a.seguimientos.length > 0) byComBarCirc[key].contactados++;
    if (a.seguimientos.some(s => s.tipo === 'PUDIMOS CONTACTAR (BUENA RECEPCIÓN)')) byComBarCirc[key].buena++;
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
    const total = PADRON.length;
    const contactados = PADRON.filter(a => a.seguimientos.length > 0).length;
    const carnets = PADRON.filter(a => a.seguimientos.some(s => s.tipo === 'ENTREGAMOS CARNET')).length;
    const conOrg = PADRON.filter(a => a.organizacion).length;
    const buena = PADRON.filter(a => a.seguimientos.some(s => s.tipo === 'PUDIMOS CONTACTAR (BUENA RECEPCIÓN)')).length;

    // Por tipo
    const byTipo = {};
    PADRON.forEach(a => {
    if (a.seguimientos.length > 0) {
        const last = a.seguimientos[a.seguimientos.length - 1].tipo;
        byTipo[last] = (byTipo[last] || 0) + 1;
    }
    });

    // Por org
    const byOrg = {};
    PADRON.forEach(a => {
    if (a.organizacion) byOrg[a.organizacion] = (byOrg[a.organizacion] || 0) + 1;
    });

    return { total, contactados, carnets, conOrg, buena, byTipo, byOrg };
}