function showPage(name) {
    // 1. Limpiamos clases activas
    document.querySelectorAll('.app-page').forEach(p => p.classList.remove('active'));
    document.querySelectorAll('.nav-tab').forEach(t => t.classList.remove('active'));
    
    
    // 2. Activamos el contenedor
    const targetPage = document.getElementById('page-' + name);
    if (targetPage) targetPage.classList.add('active');
    
    // 3. Activamos la pestaña
    const tabs = document.querySelectorAll('.nav-tab');
    tabs.forEach(t => { 
        if (t.textContent.toLowerCase().includes(name.slice(0, 4))) {
            t.classList.add('active'); 
        }
    });
    
    // 4. Ejecución segura (Sin depender de la URL)
    if (name === 'inicio') {
        renderInicio(); 
        // Si la tabla del padrón fue movida al Inicio (vista básica), la renderizamos
        const tablaEnInicio = document.getElementById('page-inicio')?.querySelector('#padronBodyInicio');
        if (tablaEnInicio) {
            renderPadron();
        }
    }
    
    if (name === 'asignar-circuitos') renderAsignarCircuito();
    if (name === 'padron') renderPadron(); 
    if (name === 'recorrido') initRecorrido();
    if (name === 'mapa') renderMapa();
    
    // 5. Menú móvil
    const navTabsContainer = document.getElementById('navTabs');
    if (navTabsContainer) {
        navTabsContainer.classList.remove('open');
    }
    updateBottomNav(name);
}

function updateBottomNav(name) {
    document.querySelectorAll('.bottomnav-btn').forEach(b => b.classList.remove('active'));
    const idMap = {
        'asignar-circuitos': 'bnAsignarCircuito',
        'asignar-circuito': 'bnAsignarCircuito',
    };
    const btnId = idMap[name] || ('bn' + name.charAt(0).toUpperCase() + name.slice(1));
    const btn = document.getElementById(btnId);
    if (btn) btn.classList.add('active');
}

function toggleMobileNav() {
    document.getElementById('navTabs').classList.toggle('open');
}

function initApp() {
    initPadronFilters();
    filteredPadron = [...PADRON];
    renderInicio();

    // Close dropdown on click outside
    document.addEventListener('click', (e) => {
        if (!e.target.closest('#cargaSearch') && !e.target.closest('#cargaDropdown')) {
            const dropdown = document.getElementById('cargaDropdown');
            // Solo lo ocultamos si realmente existe en la pantalla
            if (dropdown) {
                dropdown.style.display = 'none';
            }
        }
    });

    // Tab key navigation
    document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') closeModal();
    });
}

async function handleLogin() {
    event.preventDefault()
    const user = document.getElementById('userInput').value;
    const password = document.getElementById('passInput').value;
    try {
        const res = await fetch('/login', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({user, password})
        })
        if(res.ok){
            window.location.href = '/';
        } else {
            const errorMsg = document.getElementById('incorrectCredentialsErrorMsg');
            errorMsg.style.display = 'block';
            document.getElementById('passInput').value = '';
            document.getElementById('passInput').focus();        
        }
    } catch {
        const errorMsg = document.getElementById('processingErrorMsg');
        errorMsg.style.display = 'block';
    }
}


// Extra: Permite que el usuario pueda dar "Enter" en el teclado para ingresar
document.addEventListener('DOMContentLoaded', () => {
    const input = document.getElementById('passInput');
    if(input) {
        input.addEventListener('keypress', function(e) {
            if (e.key === 'Enter') {
                handleLogin();
            }
        });
    }
});

// Formatea una fecha como DD/MM/AAAA
function fmtDate(d) {
    const dd = String(d.getDate()).padStart(2, '0');
    const mm = String(d.getMonth() + 1).padStart(2, '0');
    const yy = d.getFullYear();
    return dd + '/' + mm + '/' + yy;
}


async function cargarDatos() {
    if (!document.getElementById('loadingOverlay')) {
    const ol = document.createElement('div');
    ol.id = 'loadingOverlay';
    ol.style.cssText = 'position:fixed;top:0;left:0;width:100%;height:100%;background:rgba(0,119,182,0.85);z-index:9999;display:flex;flex-direction:column;align-items:center;justify-content:center;color:white;font-family:Barlow,sans-serif;';
    ol.innerHTML = '<div style="font-size:1.2rem;font-weight:600;">Cargando padrón</div><div id="loadingMsg" style="font-size:0.85rem;margin-top:8px;opacity:0.8;">Espere por favor</div>';
    document.body.prepend(ol);
    }

    try {
        const res = await fetch('/afiliados', {
            method: 'GET',
            credentials: 'same-origin', // Obligatorio para adjuntar la cookie
            cache: 'no-store'
        })
        
        if (res.status === 401) {
            window.location.href = '/login';
            return;
        }
        if(!res.ok){
            throw new Error('Error de red o sesión expirada.')
        }
    
        const data = await res.json();
        PADRON = data.map((afiliado, index) => {
            const listaSeguimientos = afiliado.seguimientos || [];
            const ultimoSeguimiento = listaSeguimientos.length > 0 ? listaSeguimientos[listaSeguimientos.length - 1] : null; 

            // Buscar el último seguimiento que haya informado explícitamente organización o referencia gremial
            let segOrg = '';
            let segGremio = '';
            for (let i = listaSeguimientos.length - 1; i >= 0; i--) {
                const s = listaSeguimientos[i];
                if (!segOrg && s.organizacion && s.organizacion.trim() !== '') {
                    segOrg = s.organizacion.trim();
                }
                if (!segGremio && s.referencia_gremial && s.referencia_gremial.trim() !== '') {
                    segGremio = s.referencia_gremial.trim();
                }
                if (segOrg && segGremio) break;
            }

            const orgPadron = (afiliado.organizacion || '').trim();
            const gremioPadron = (afiliado.referencia_gremial || '').trim();
            const grupoPadron = (afiliado.grupo || '').trim();
            
            return {
                id:             afiliado.id || index + 1,
                apellido:       afiliado.apellido || '—',
                nombre:         afiliado.nombre || '—',
                dni:            afiliado.dni || '—',
                barrio:         afiliado.barrio || '—',
                circuito:       afiliado.circuito || '—',
                comuna:         afiliado.comuna || '—',
                domicilio:      afiliado.domicilio || '—',
                telefono:       afiliado.telefono || '—',
                telalt:         afiliado.telefono_alternativo || afiliado.telalt || '—',
                mail:           afiliado.mail || '—',
                nacimiento:     afiliado.fecha_nacimiento || afiliado.nacimiento || '—',
                genero:         afiliado.genero || '—',
                profesion:      afiliado.profesion || '—',
                afiliacion:     afiliado.fecha_afiliacion || '—',
                novedad:        afiliado.novedad || '',
                activo:         afiliado.activo !== false,
                
                organizacionPadron:      orgPadron,
                referenciaGremialPadron: gremioPadron,
                grupo:                   grupoPadron,
                alianza:                 (afiliado.alianza || '').trim(),
                organizacion:            segOrg || orgPadron || '',
                referenciaGremial:       segGremio || gremioPadron || '',
                basicaMilitante:         afiliado.basica_militante || null,
                observaciones:  ultimoSeguimiento?.observaciones || '—',
                quiereCarnet:   ultimoSeguimiento?.estado_carnet || ultimoSeguimiento?.quiere_carnet_actualizado || '—',
                operador:       ultimoSeguimiento?.quien_cargo || ultimoSeguimiento?.operador || '—',
                fechaCarga:     ultimoSeguimiento?.fecha || '—',
                tipoContacto:   ultimoSeguimiento?.resultado_contacto || ultimoSeguimiento?.tipo_contacto || '—',
                
                pisoDpto:       afiliado.piso_dpto || '—',
                cp:             afiliado.cp || '—',
                
                ultimoContacto: ultimoSeguimiento?.fecha || null,
                ultimoTipo:     ultimoSeguimiento?.resultado_contacto || ultimoSeguimiento?.tipo_contacto || null,
                ultimoOperador: ultimoSeguimiento?.quien_cargo || ultimoSeguimiento?.operador || null,
                
                seguimientos:   listaSeguimientos.map(s => ({
                    fecha:                      s.fecha || '',
                    operador:                   s.quien_cargo || '',
                    quien_cargo:                s.quien_cargo || '',
                    tipo:                       s.resultado_contacto || '',
                    resultado_contacto:         s.resultado_contacto || '',
                    carnet:                     s.estado_carnet || '',
                    estado_carnet:              s.estado_carnet || '',
                    organizacion:               s.organizacion || '',
                    vinculo:                    s.vinculo || '',
                    referencia_gremial:         s.referencia_gremial || '',
                    quien_atendio:              s.quien_atendio || '',
                    certificador_afiliacion:    s.certificador_afiliacion || '',
                    requiere_seguimiento:       s.requiere_seguimiento || '',
                    telefono:                   s.telefono || '',
                    telefono_alt:               s.telefono_alt || '',
                    mail:                       s.mail || '',
                    observaciones:              s.observaciones || ''
                }))
            };
        });

        const ol = document.getElementById('loadingOverlay');
        if (ol) ol.remove();
        initApp();

    } catch(error) {
        console.error('Error cargando la base de datos:', error);
        const ol = document.getElementById('loadingOverlay');
        if (ol) {
            ol.innerHTML = '<div style="text-align:center;padding:32px;">' +
            '<div style="font-size:1.1rem;font-weight:600;margin-bottom:8px;">Error al cargar la base de datos</div>' +
            '<div style="font-size:0.85rem;margin-bottom:20px;">' + error.message + '</div>' +
            '<button onclick="location.reload()" style="background:white;color:#0077B6;border:none;padding:10px 24px;border-radius:8px;font-weight:600;cursor:pointer;">Reintentar</button>' +
            '</div>';
        }
    }


    try {
        const resUser = await fetch('/me', {
            method: 'GET',
            credentials: 'same-origin',
            cache: 'no-store'
        });
        if(resUser.ok){
            const userData = await resUser.json();
            let texto_en_pantalla;
            if (userData.comuna == 0){
                texto_en_pantalla = window.filtroComunaAdmin
                    ? `Partido Justicialista · CABA · Comuna ${window.filtroComunaAdmin}`
                    : 'Partido Justicialista · CABA';
            } else if(userData.comuna != 0 && !userData.es_basica){
                texto_en_pantalla = window.filtroBasicaComuna
                    ? `Partido Justicialista · Comuna ${userData.comuna} · ${window.filtroBasicaComuna.nombre}`
                    : 'Partido Justicialista · Comuna ' + userData.comuna;
            } else {
                texto_en_pantalla = 'Partido Justicialista · ' + userData.nombre;
            }
    
            const elemTitulo = document.getElementById('titulo');
            if(elemTitulo){
                elemTitulo.textContent = texto_en_pantalla;
            }
        }
    } catch (error) {
        console.error('Error cargando la base de datos:', error);
        const ol = document.getElementById('loadingOverlay');
        if (ol) {
            ol.innerHTML = '<div style="text-align:center;padding:32px;">' +
            '<div style="font-size:1.1rem;font-weight:600;margin-bottom:8px;">Error al cargar la base de datos</div>' +
            '<div style="font-size:0.85rem;margin-bottom:20px;">' + error.message + '</div>' +
            '<button onclick="location.reload()" style="background:white;color:#0077B6;border:none;padding:10px 24px;border-radius:8px;font-weight:600;cursor:pointer;">Reintentar</button>' +
            '</div>';
        }
    }
}

async function cerrarSesion(){
    try {
        const res = await fetch ('/logout', {
            method: 'POST'
        });

        if(res.ok){
            if (typeof PADRON != 'undefined'){
                PADRON = [];
            }
            window.location.href = '/login';
        } else {
            console.error("Hubo un error al cerrar sesión. Intente nuevamente.")
        }
    } catch (error) {
        console.error("Error de red al salir: " , error);
    }
}


function iniciarAppCorrectamente() {
    // Si la URL es la de login, detenemos la ejecución de cargarDatos
    if (window.location.pathname.includes('login')) {
        return; 
    }
    cargarDatos();
}

if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', iniciarAppCorrectamente);
} else {
    iniciarAppCorrectamente();
}
