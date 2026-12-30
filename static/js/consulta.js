// Variable global para guardar los datos de la búsqueda actual
let dataMilitanteActual = null;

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
            statusBadge.innerHTML = `${inactivaBadge}<span style="background-color: #dcfce7; color: #166534; padding: 5px 10px; border-radius: 4px; font-weight: 600; font-size: 0.85rem;">✅ Militante en ${data.basica.nombre}</span>`;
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

function abrirModalMilitante() {
    if (!dataMilitanteActual) return;
    
    const a = dataMilitanteActual.afiliado;
    
    // Llenar inputs con datos existentes
    if (dataMilitanteActual.es_militante) {
        document.getElementById('milBasicaNombre').value = dataMilitanteActual.basica.nombre;
        document.getElementById('milBasicaComuna').value = dataMilitanteActual.basica.comuna;
    } else {
        document.getElementById('milBasicaNombre').value = '';
        document.getElementById('milBasicaComuna').value = '';
    }
    
    document.getElementById('milTelefono').value = a.telefono || '';
    document.getElementById('milTelefonoAlt').value = a.telefono_alternativo || a.telefono_alt || '';
    document.getElementById('milMail').value = a.mail || '';
    
    document.getElementById('milSaveError').style.display = 'none';
    
    // Abrir modal
    document.getElementById('modalMilitanteOverlay').classList.add('open');
}

function cerrarModalMilitante() {
    document.getElementById('modalMilitanteOverlay').classList.remove('open');
}

async function guardarMilitante() {
    if (!dataMilitanteActual) return;

    const basicaNombre = document.getElementById('milBasicaNombre').value.trim();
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
        basica_nombre: basicaNombre,
        basica_comuna: parseInt(basicaComuna),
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