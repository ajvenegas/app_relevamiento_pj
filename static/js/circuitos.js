let basicasGlobal = [];

async function renderAsignarCircuito() {
    try {
        console.log("[DEBUG] Se ejecuta renderAsignarCircuito().");
        const res = await fetch('/basicas_circuitos');
        basicasGlobal = await res.json();
        
        let html = '';
        basicasGlobal.forEach(b => {
            // Ordenamos matemáticamente convirtiendo a enteros primero
            const circuitosOrdenados = [...b.circuitos].sort((a, b) => parseInt(a) - parseInt(b));

            const badges = circuitosOrdenados.length > 0 
                ? circuitosOrdenados.map(c => `<span class="badge badge-blue">${c}</span>`).join(' ')
                : '<span class="badge badge-gray">Sin asignar</span>';
                
            html += `
                <tr>
                    <td><strong>${b.nombre}</strong></td>
                    <td>Comuna ${b.comuna}</td>
                    <td>${b.barrio}</td>
                    <td id="circuitos-render-${b.usuario_id}">${badges}</td>
                    <td>
                        <button class="btn btn-sm" onclick="abrirModalAsignacion(${b.usuario_id})">
                            ✏️ Editar
                        </button>
                    </td>
                </tr>
            `;
        });
        
        document.getElementById('tablaBasicasBody').innerHTML = html;
    } catch (error) {
        console.error("Error cargando básicas:", error);
    }
}


function abrirModalAsignacion(usuarioId) {
    const basica = basicasGlobal.find(b => b.usuario_id === usuarioId);
    if (!basica) return;

    document.getElementById('modalBasicaNombre').textContent = `Asignar a: ${basica.nombre}`;
    document.getElementById('modalUsuarioId').value = usuarioId;
    document.getElementById('modalError').style.display = 'none'; // Ocultar errores previos
    
    // Limpiamos el contenedor
    const container = document.getElementById('dropdownsContainer');
    container.innerHTML = ''; 
    
    const circuitosActuales = basica.circuitos || [];
    
    // 1. Cargar los que ya tiene asignados
    circuitosActuales.forEach(circuito => {
        agregarDropdown(circuito);
    });
    
    // 2. Agregar siempre uno vacío al final para sumar nuevos
    agregarDropdown("");
    
    document.getElementById('modalAsignar').classList.add('open');
}

// Función que inyecta un nuevo select en el HTML
function agregarDropdown(valorPredeterminado){
    const container = document.getElementById('dropdownsContainer');
    const row = document.createElement('div');
    row.style.display = 'flex';
    row.style.gap = '8px';
    row.style.alignItems = 'center';
    
    let selectHtml = `<select class="select-circuito" onchange="manejarCambioDropdown(this)" style="flex: 1; padding: 8px; border: 1px solid var(--gray-200); border-radius: var(--radius-sm); font-size: 0.95rem;">`;
    selectHtml += `<option value="">-- Seleccionar Circuito --</option>`;
    
    const valorSeguro = String(valorPredeterminado);
    for(let i = 1; i <= 167; i++) {
        const circuitoStr = i.toString();
        // Ahora la comparación exacta (===) funcionará siempre
        const selected = (circuitoStr === valorSeguro) ? 'selected' : '';
        selectHtml += `<option value="${circuitoStr}" ${selected}>Circuito ${circuitoStr}</option>`;
    }    selectHtml += `</select>`;
    
    const btnEliminar = `<button class="btn-icon" onclick="eliminarDropdown(this)" style="color: #ef4444; background: none; border: none; font-size: 1.4rem; cursor: pointer; padding: 0 5px;" title="Quitar circuito">×</button>`;
    
    row.innerHTML = selectHtml + btnEliminar;
    container.appendChild(row);
}

// Función que detecta cuando elegís un circuito
function manejarCambioDropdown(selectElement){
    const container = document.getElementById('dropdownsContainer');
    const selects = container.querySelectorAll('.select-circuito');
    const ultimoSelect = selects[selects.length - 1];
    
    // Si modificaste el ÚLTIMO select y le pusiste un valor válido, agregamos otro vacío abajo
    if (selectElement === ultimoSelect && selectElement.value !== "") {
        agregarDropdown("");
    }
}

// Función para el botón de eliminar (×)
function eliminarDropdown(btnElement){
    const row = btnElement.parentElement;
    const container = document.getElementById('dropdownsContainer');
    
    row.remove();
    
    // Si borramos todos, o si borramos el último que estaba vacío, nos aseguramos de reponer un select vacío
    const selects = container.querySelectorAll('.select-circuito');
    if (selects.length === 0 || selects[selects.length - 1].value !== "") {
        agregarDropdown("");
    }
}

function cerrarModalAsignacion() {
    // CERRAMOS EL MODAL quitando tu clase de CSS
    document.getElementById('modalAsignar').classList.remove('open');
}


async function guardarAsignacion() {
    const usuarioId = document.getElementById('modalUsuarioId').value;
    const selects = document.querySelectorAll('.select-circuito');
    
    // 1. Extraer valores, filtrar vacíos y ordenarlos de menor a mayor
    const seleccionados = Array.from(selects)
                               .map(s => s.value)
                               .filter(val => val !== "")
                               .sort((a, b) => parseInt(a) - parseInt(b));                               
    // 2. Validar repetidos
    const circuitosUnicos = new Set(seleccionados);
    const errorDiv = document.getElementById('modalError');
    
    if (circuitosUnicos.size !== seleccionados.length) {
        errorDiv.textContent = '❌ Hay circuitos repetidos. Por favor, revisá la lista antes de guardar.';
        errorDiv.style.color = '#dc2626'; // Rojo
        errorDiv.style.display = 'block';
        return;
    }
    
    // Ocultar error previo
    errorDiv.style.display = 'none';

    // 3. Feedback visual: cambiar el botón mientras carga
    const btnGuardar = document.querySelector('#modalAsignar .btn-primary');
    const textoOriginal = btnGuardar.textContent;
    btnGuardar.textContent = '⏳ Guardando...';
    btnGuardar.disabled = true;
    
    try {
        const response = await fetch('/basicas_circuitos', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                usuario_id: parseInt(usuarioId),
                circuitos: seleccionados
            })
        });
        
        if (response.ok) {
            // 4. Mostrar mensaje de éxito en el modal
            errorDiv.textContent = '✅ ¡Asignación guardada con éxito!';
            errorDiv.style.color = '#16a34a'; // Verde
            errorDiv.style.display = 'block';

            // 5. Refrescar la tabla en el fondo
            // (Asegurate de que esta función esté disponible globalmente como window.renderAsignarCircuito)
            if (typeof renderAsignarCircuito === 'function') {
                await renderAsignarCircuito(); 
            }

            // 6. Cerrar el modal después de 1 segundo para que el usuario llegue a leer el mensaje
            setTimeout(() => {
                cerrarModal();
                // Restauramos el color original del cartel de error por si lo abren de nuevo
                errorDiv.style.display = 'none';
                errorDiv.style.color = '#dc2626'; 
            }, 1000);
            
        } else {
            throw new Error("El servidor devolvió error");
        }
    } catch (error) {
        console.error("Error guardando:", error);
        errorDiv.textContent = '❌ Hubo un error de conexión. Intentá de nuevo.';
        errorDiv.style.color = '#dc2626'; // Rojo
        errorDiv.style.display = 'block';
    } finally {
        // Restaurar botón
        btnGuardar.textContent = textoOriginal;
        btnGuardar.disabled = false;
    }
}