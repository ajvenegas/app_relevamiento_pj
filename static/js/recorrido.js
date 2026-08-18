let recorridoOrdenAsc = true;
let recorridoCalleActual = '';

function initRecorrido() {
    // Limpiar al entrar
    document.getElementById('recorridoInput').value = '';
    document.getElementById('recorridoDropdown').style.display = 'none';
    document.getElementById('recorridoControles').style.display = 'none';
    document.getElementById('recorridoLista').innerHTML = '';
    document.getElementById('recorridoContador').textContent = '';
    recorridoCalleActual = '';

    // NUEVO: Inicializar los filtros de recorrido
    const circuitoSelect = document.getElementById('filtCircuitoRecorrido');
    if (circuitoSelect && typeof PADRON !== 'undefined') {
    // Limpiamos las opciones anteriores dejando solo la de "Todos los circuitos"
    circuitoSelect.innerHTML = '<option value="">Todos los circuitos</option>';

    // Extraemos los circuitos únicos del padrón cargado
    const circuitosUnicos = [...new Set(PADRON.map(a => a.circuito || a.Circuito || ''))]
        .map(c => c.toString().trim())
        .filter(c => c !== '')
        .sort((a, b) => a.localeCompare(b, undefined, {numeric: true, sensitivity: 'base'}));

    // Agregamos cada circuito como opción
    circuitosUnicos.forEach(circuito => {
        const option = document.createElement('option');
        option.value = circuito;
        option.textContent = `Circuito ${circuito}`;
        circuitoSelect.appendChild(option);
    });
    
    circuitoSelect.value = '';
    }

    // NUEVO: Resetear el filtro de acera (pares/impares)
    const aceraSelect = document.getElementById('filterAceraRecorrido');
    if (aceraSelect) {
    aceraSelect.value = 'todos';
    }
}

// NUEVO: Función para redibujar cuando cambian los desplegables de filtros
function actualizarFiltrosRecorrido() {
    renderRecorrido();
}

function extraerCalle(domicilio) {
    // Extrae el nombre de la calle quitando el número y lo que sigue
    // "ESTADOS UNIDOS 3820 PISO 2" → "ESTADOS UNIDOS"
    return domicilio.replace(/\s+\d+.*$/, '').trim().toUpperCase();
}

function extraerNumero(domicilio) {
    // Extrae el primer número que aparece después de la calle
    const match = domicilio.match(/\d+/);
    return match ? parseInt(match[0]) : 0;
}

function buscarCalleRecorrido() {
    const q = document.getElementById('recorridoInput').value.trim().toUpperCase();
    const dropdown = document.getElementById('recorridoDropdown');

    if (q.length < 2) { dropdown.style.display = 'none'; return; }

    // NUEVO: Capturar el circuito seleccionado para sugerir solo calles que existan en ese circuito
    const filterCircuito = document.getElementById('filtCircuitoRecorrido').value;

    // Obtener calles únicas del padrón aplicando el filtro de circuito si corresponde
    const calles = [...new Set(
    PADRON
        .filter(a => {
        if (!filterCircuito) return true;
        const cA = (a.circuito || a.Circuito || '').toString().trim();
        return cA === filterCircuito;
        })
        .map(a => extraerCalle(a.domicilio))
        .filter(c => c && c.includes(q))
    )].sort();

    if (!calles.length) { dropdown.style.display = 'none'; return; }

    dropdown.innerHTML = calles.map(c =>
    `<div onclick="seleccionarCalle('${c.replace(/'/g, "\\'")}')"
        style="padding:10px 14px;cursor:pointer;font-size:0.9rem;border-bottom:1px solid var(--gray-100);"
        onmouseover="this.style.background='var(--celeste-xpale)'"
        onmouseout="this.style.background='white'">${c}</div>`
    ).join('');
    dropdown.style.display = 'block';
}

function seleccionarCalle(calle) {
    recorridoCalleActual = calle;
    recorridoOrdenAsc = true;
    document.getElementById('recorridoInput').value = calle;
    document.getElementById('recorridoDropdown').style.display = 'none';
    renderRecorrido();
}

function toggleOrdenRecorrido() {
    recorridoOrdenAsc = !recorridoOrdenAsc;
    document.getElementById('recorridoOrdenIcon').textContent = recorridoOrdenAsc ? '↑' : '↓';
    renderRecorrido();
}

function renderRecorrido() {
    if (!recorridoCalleActual) return;

    // 1. Capturar valores de los selectores de filtros
    const filterCircuito = document.getElementById('filtCircuitoRecorrido').value;
    const filterAcera = document.getElementById('filterAceraRecorrido').value;

    // 2. Filtrar: misma calle + sin tipo de contacto + aplicar nuevos filtros de circuito y aceras
    const afiliados = PADRON.filter(a => {
    const calleA = extraerCalle(a.domicilio);
    const sinContacto = !a.tipoContacto || a.tipoContacto.trim() === '';
    
    // Comprobación de calle y contacto
    if (calleA !== recorridoCalleActual || !sinContacto) return false;

    // FILTRO: Circuito
    if (filterCircuito) {
        const cA = (a.circuito || a.Circuito || '').toString().trim();
        if (cA !== filterCircuito) return false;
    }

    // FILTRO: Altura (Par / Impar)
    if (filterAcera !== 'todos') {
        const num = extraerNumero(a.domicilio);
        if (filterAcera === 'pares' && num % 2 !== 0) return false;
        if (filterAcera === 'impares' && num % 2 === 0) return false;
    }

    return true;
    });

    // 3. Mostrar controles y contador
    const controles = document.getElementById('recorridoControles');
    controles.style.display = 'flex';
    document.getElementById('recorridoTitulo').textContent = recorridoCalleActual;
    document.getElementById('recorridoContador').textContent =
    afiliados.length
        ? `${afiliados.length} afiliado${afiliados.length !== 1 ? 's' : ''} sin contacto registrado`
        : 'No hay afiliados sin contacto en esta calle con los filtros seleccionados.';

    if (!afiliados.length) {
    document.getElementById('recorridoLista').innerHTML =
        '<div style="text-align:center;padding:32px;color:var(--gray-400);">✅ Todos los afiliados que cumplen con los filtros ya fueron contactados.</div>';
    return;
    }

    // 4. Agrupar por número de puerta para mostrar edificios juntos
    const porNumero = {};
    afiliados.forEach(a => {
    const n = extraerNumero(a.domicilio);
    if (!porNumero[n]) porNumero[n] = [];
    porNumero[n].push(a);
    });

    // 5. Convertir el objeto agrupado a un Array y ORDENAR los grupos según 'recorridoOrdenAsc'
    const gruposOrdenados = Object.entries(porNumero);
    gruposOrdenados.sort((a, b) => {
    const numA = parseInt(a[0], 10);
    const numB = parseInt(b[0], 10);
    return recorridoOrdenAsc ? numA - numB : numB - numA;
    });

    // 6. Generar el HTML final respetando el orden correcto
    const html = gruposOrdenados.map(([num, lista]) => `
    <div style="margin-bottom:8px;">
        <div style="font-size:0.75rem;font-weight:700;color:var(--gray-400);text-transform:uppercase;
                    letter-spacing:0.05em;padding:4px 0;border-bottom:1px solid var(--gray-100);margin-bottom:4px;">
        N° ${num}
        </div>
        ${lista.map(a => `
        <div onclick="openModal(${a.id})"
            style="display:flex;align-items:center;gap:12px;padding:10px 12px;
                    background:white;border:1px solid var(--gray-200);border-radius:var(--radius-sm);
                    margin-bottom:4px;cursor:pointer;transition:all 0.15s;"
            onmouseover="this.style.background='var(--celeste-xpale)';this.style.borderColor='var(--celeste)'"
            onmouseout="this.style.background='white';this.style.borderColor='var(--gray-200)'">
            <div style="width:36px;height:36px;background:var(--celeste-pale);border-radius:50%;
                        display:flex;align-items:center;justify-content:center;
                        font-weight:700;color:var(--celeste-dark);font-size:0.85rem;flex-shrink:0;">
            ${a.apellido.charAt(0)}
            </div>
            <div style="flex:1;min-width:0;">
            <div style="font-weight:600;font-size:0.9rem;color:var(--gray-800);">
                ${a.apellido}, ${a.nombre}
            </div>
            <div style="font-size:0.78rem;color:var(--gray-500);">
                DNI ${a.dni} · ${a.domicilio}
            </div>
            </div>
            <div style="color:var(--gray-300);font-size:1rem;">›</div>
        </div>
        `).join('')}
    </div>
    `).join('');

    document.getElementById('recorridoLista').innerHTML = html;
}